package merchant

import (
	"context"
	"errors"
	"net/http"
	"regexp"
	"time"

	"github.com/jackc/pgx/v5"

	"orvessapay/internal/platform"
)

var accountPattern = regexp.MustCompile(`^[0-9]{10,16}$`)

type payoutAccount struct {
	Bank      *string    `json:"bank"`
	Account   *string    `json:"account"`
	Holder    *string    `json:"holder"`
	UpdatedAt *time.Time `json:"updated_at"`
}

func last4(account string) string {
	if len(account) < 4 {
		return account
	}
	return account[len(account)-4:]
}

func (a *API) dashboardRoutes(internal *http.ServeMux) {
	base := "/internal/dashboard/merchants/{merchant}"
	internal.HandleFunc("GET "+base, a.dashboard(a.profile))
	internal.HandleFunc("GET "+base+"/payment-requests", a.dashboard(a.listPaymentRequests))
	internal.HandleFunc("POST "+base+"/payment-requests", a.dashboard(a.createPaymentRequest))
	internal.HandleFunc("GET "+base+"/payment-requests/{id}", a.dashboard(a.getPaymentRequest))
	internal.HandleFunc("POST "+base+"/payment-requests/{id}/refunds", a.dashboard(a.refund))
	internal.HandleFunc("PUT "+base+"/payout-account", a.dashboard(a.setPayoutAccount))
	internal.HandleFunc("GET "+base+"/payouts", a.dashboard(a.listPayouts))
	internal.HandleFunc("POST "+base+"/payouts", a.dashboard(a.requestPayout))
}

func (a *API) dashboard(next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		if platform.Caller(r) != "merchant-dashboard" {
			platform.WriteError(w, http.StatusForbidden, "FORBIDDEN")
			return
		}
		m, err := a.loadMerchant(r.Context(), r.PathValue("merchant"))
		if errors.Is(err, pgx.ErrNoRows) {
			platform.WriteError(w, http.StatusNotFound, "NOT_FOUND")
			return
		}
		if err != nil {
			a.fail(w, err)
			return
		}
		if m.Status != "ACTIVE" {
			platform.WriteError(w, http.StatusForbidden, "MERCHANT_SUSPENDED")
			return
		}
		next(w, r.WithContext(context.WithValue(r.Context(), merchantKey, m)))
	}
}

func (a *API) profile(w http.ResponseWriter, r *http.Request) {
	m := current(r)
	var mccDescription, city string
	var payout payoutAccount
	var account *string
	err := a.Pool.QueryRow(r.Context(), "SELECT mcc_description, coalesce(city, ''), payout_bank, payout_account, payout_holder, payout_updated_at FROM merchants WHERE merchant_id = $1",
		m.MerchantID).Scan(&mccDescription, &city, &payout.Bank, &account, &payout.Holder, &payout.UpdatedAt)
	if err != nil {
		a.fail(w, err)
		return
	}
	if account != nil {
		masked := "****" + last4(*account)
		payout.Account = &masked
	}
	var wallet struct {
		Balance string `json:"balance"`
	}
	if _, err := a.Ledger.Do(r.Context(), http.MethodGet, "/v1/wallets/"+m.WalletID, nil, &wallet); err != nil {
		a.fail(w, err)
		return
	}
	platform.WriteJSON(w, http.StatusOK, map[string]any{"merchant_id": m.MerchantID, "name": m.Name, "mcc": m.MCC, "mcc_description": mccDescription,
		"city": city, "currency": m.Currency, "balance": wallet.Balance, "payout_account": payout, "webhook_url": m.WebhookURL})
}

func (a *API) setPayoutAccount(w http.ResponseWriter, r *http.Request) {
	m := current(r)
	var body struct {
		Bank    string `json:"bank"`
		Account string `json:"account"`
		Holder  string `json:"holder"`
		Actor   string `json:"actor"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	if body.Bank == "" || len(body.Bank) > 64 || !accountPattern.MatchString(body.Account) || body.Holder == "" || len(body.Holder) > 120 || body.Actor == "" {
		platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_PAYOUT_ACCOUNT")
		return
	}
	tx, err := a.Pool.Begin(r.Context())
	if err != nil {
		a.fail(w, err)
		return
	}
	defer tx.Rollback(r.Context())
	if _, err := tx.Exec(r.Context(), `UPDATE merchants SET payout_bank = $2, payout_account = $3, payout_holder = $4, payout_updated_at = now(), payout_updated_by = $5
		WHERE merchant_id = $1`, m.MerchantID, body.Bank, body.Account, body.Holder, body.Actor); err != nil {
		a.fail(w, err)
		return
	}
	if _, err := tx.Exec(r.Context(), "INSERT INTO payout_account_history (merchant_id, bank, account_last4, holder, changed_by) VALUES ($1, $2, $3, $4, $5)",
		m.MerchantID, body.Bank, last4(body.Account), body.Holder, body.Actor); err != nil {
		a.fail(w, err)
		return
	}
	if err := tx.Commit(r.Context()); err != nil {
		a.fail(w, err)
		return
	}
	a.Logger.Info("payout_account_changed", "merchant_id", m.MerchantID, "bank", body.Bank, "account_last4", last4(body.Account), "actor", body.Actor)
	platform.WriteJSON(w, http.StatusOK, map[string]string{"bank": body.Bank, "account": "****" + last4(body.Account), "holder": body.Holder})
}

func (a *API) requestPayout(w http.ResponseWriter, r *http.Request) {
	m := current(r)
	var body struct {
		Amount string `json:"amount"`
		Actor  string `json:"actor"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	amount, err := platform.ParseAmount(body.Amount)
	if err != nil || amount <= 0 || body.Actor == "" {
		platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_AMOUNT")
		return
	}
	var bank, account *string
	if err := a.Pool.QueryRow(r.Context(), "SELECT payout_bank, payout_account FROM merchants WHERE merchant_id = $1", m.MerchantID).Scan(&bank, &account); err != nil {
		a.fail(w, err)
		return
	}
	if bank == nil || account == nil {
		platform.WriteError(w, http.StatusConflict, "NO_PAYOUT_ACCOUNT")
		return
	}
	var moved struct {
		TxID          string  `json:"tx_id"`
		Status        string  `json:"status"`
		FailureReason *string `json:"failure_reason"`
	}
	status, err := a.Ledger.Do(r.Context(), http.MethodPost, "/v1/transactions", map[string]any{
		"type": "MERCHANT_PAYOUT", "debit_wallet": m.WalletID, "credit_wallet": "SYS-BANK-" + m.Currency, "amount": platform.FormatMinor(amount),
		"currency": m.Currency, "method": "BANK_TRANSFER", "reference": *bank + "-" + last4(*account), "idempotency_key": "payout:" + randomHex(12),
		"context": map[string]any{"merchant_id": m.MerchantID, "actor": body.Actor, "bank": *bank, "account_last4": last4(*account)},
	}, &moved)
	if err != nil {
		a.fail(w, err)
		return
	}
	if status != http.StatusCreated || moved.Status != "SUCCESS" {
		reason := "PAYOUT_FAILED"
		if moved.FailureReason != nil {
			reason = *moved.FailureReason
		}
		platform.WriteError(w, http.StatusConflict, reason)
		return
	}
	var payoutID string
	if err := a.Pool.QueryRow(r.Context(), `INSERT INTO payouts (merchant_id, amount_minor, currency, bank, account_last4, ledger_tx_id, requested_by)
		VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING payout_id`, m.MerchantID, amount, m.Currency, *bank, last4(*account), moved.TxID, body.Actor).Scan(&payoutID); err != nil {
		a.fail(w, err)
		return
	}
	a.Logger.Info("payout", "payout_id", payoutID, "merchant_id", m.MerchantID, "amount", platform.FormatMinor(amount), "bank", *bank,
		"account_last4", last4(*account), "actor", body.Actor, "ledger_tx_id", moved.TxID)
	platform.WriteJSON(w, http.StatusCreated, map[string]string{"payout_id": payoutID, "amount": platform.FormatMinor(amount), "currency": m.Currency,
		"bank": *bank, "account": "****" + last4(*account), "ledger_tx_id": moved.TxID})
}

func (a *API) listPayouts(w http.ResponseWriter, r *http.Request) {
	rows, err := a.Pool.Query(r.Context(), "SELECT payout_id, amount_minor, currency, bank, account_last4, requested_by, created_at FROM payouts WHERE merchant_id = $1 ORDER BY created_at DESC LIMIT 50",
		current(r).MerchantID)
	if err != nil {
		a.fail(w, err)
		return
	}
	defer rows.Close()
	items := []map[string]any{}
	for rows.Next() {
		var id, currency, bank, account, by string
		var amount int64
		var at time.Time
		if err := rows.Scan(&id, &amount, &currency, &bank, &account, &by, &at); err != nil {
			a.fail(w, err)
			return
		}
		items = append(items, map[string]any{"payout_id": id, "amount": platform.FormatMinor(amount), "currency": currency, "bank": bank,
			"account": "****" + account, "requested_by": by, "created_at": at})
	}
	platform.WriteJSON(w, http.StatusOK, map[string]any{"payouts": items})
}
