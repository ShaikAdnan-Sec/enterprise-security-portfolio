package ledger

import (
	"encoding/json"
	"errors"
	"log/slog"
	"net/http"
	"regexp"
	"strconv"

	"orvessapay/internal/platform"
)

var permitted = map[string]map[string]bool{
	"wallet-api":    {"P2P_TRANSFER": true, "TOPUP": true, "MERCHANT_PAYMENT": true, "BILL_PAYMENT": true, "WITHDRAWAL": true},
	"promotions":    {"PROMO_CASHBACK": true},
	"merchant-api":  {"REFUND": true, "MERCHANT_PAYOUT": true},
	"support-tools": {"REFUND": true},
}

var walletCreators = map[string]bool{"wallet-api": true, "merchant-api": true}

var (
	currencyPattern = regexp.MustCompile(`^[A-Z]{3}$`)
	walletPattern   = regexp.MustCompile(`^[A-Z0-9-]{3,40}$`)
)

type walletView struct {
	Wallet
	Balance string `json:"balance"`
}

type transactionView struct {
	Transaction
	Amount             string  `json:"amount"`
	DebitBalanceAfter  *string `json:"debit_balance_after"`
	CreditBalanceAfter *string `json:"credit_balance_after"`
}

func viewWallet(w Wallet) walletView {
	return walletView{Wallet: w, Balance: platform.FormatMinor(w.BalanceMinor)}
}

func viewTransaction(t Transaction) transactionView {
	v := transactionView{Transaction: t, Amount: platform.FormatMinor(t.AmountMinor)}
	if t.DebitBalanceAfter != nil {
		s := platform.FormatMinor(*t.DebitBalanceAfter)
		v.DebitBalanceAfter = &s
	}
	if t.CreditBalanceAfter != nil {
		s := platform.FormatMinor(*t.CreditBalanceAfter)
		v.CreditBalanceAfter = &s
	}
	return v
}

type API struct {
	Store  *Store
	Logger *slog.Logger
}

func (a *API) Routes(tokens map[string]string) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		platform.WriteJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	api := http.NewServeMux()
	api.HandleFunc("GET /v1/wallets/{id}", a.getWallet)
	api.HandleFunc("POST /v1/wallets", a.createWallet)
	api.HandleFunc("GET /v1/wallets/{id}/transactions", a.listTransactions)
	api.HandleFunc("GET /v1/transactions/{id}", a.getTransaction)
	api.HandleFunc("POST /v1/transactions", a.postTransaction)
	api.HandleFunc("GET /v1/reconciliation", a.reconcile)
	api.HandleFunc("PUT /v1/wallets/{id}/status", a.setStatus)
	mux.Handle("/v1/", platform.ServiceAuth(tokens, api))
	return mux
}

func (a *API) getWallet(w http.ResponseWriter, r *http.Request) {
	wallet, err := a.Store.Wallet(r.Context(), r.PathValue("id"))
	if errors.Is(err, ErrNotFound) {
		platform.WriteError(w, http.StatusNotFound, "NOT_FOUND")
		return
	}
	if err != nil {
		a.fail(w, err)
		return
	}
	platform.WriteJSON(w, http.StatusOK, viewWallet(wallet))
}

func (a *API) createWallet(w http.ResponseWriter, r *http.Request) {
	if !walletCreators[platform.Caller(r)] {
		platform.WriteError(w, http.StatusForbidden, "FORBIDDEN")
		return
	}
	var body struct {
		WalletID  string  `json:"wallet_id"`
		OwnerType string  `json:"owner_type"`
		OwnerID   string  `json:"owner_id"`
		Currency  string  `json:"currency"`
		KYCLevel  *string `json:"kyc_level"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	if !walletPattern.MatchString(body.WalletID) || !currencyPattern.MatchString(body.Currency) || body.OwnerID == "" ||
		(body.OwnerType != "customer" && body.OwnerType != "merchant") {
		platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_WALLET")
		return
	}
	wallet, created, err := a.Store.CreateWallet(r.Context(), Wallet{WalletID: body.WalletID, OwnerType: body.OwnerType, OwnerID: body.OwnerID,
		Currency: body.Currency, KYCLevel: body.KYCLevel})
	if err != nil {
		a.fail(w, err)
		return
	}
	status := http.StatusOK
	if created {
		status = http.StatusCreated
	}
	platform.WriteJSON(w, status, viewWallet(wallet))
}

func (a *API) listTransactions(w http.ResponseWriter, r *http.Request) {
	limit := 20
	if raw := r.URL.Query().Get("limit"); raw != "" {
		parsed, err := strconv.Atoi(raw)
		if err != nil || parsed < 1 || parsed > 100 {
			platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_LIMIT")
			return
		}
		limit = parsed
	}
	items, err := a.Store.List(r.Context(), r.PathValue("id"), r.URL.Query().Get("before"), limit)
	if err != nil {
		a.fail(w, err)
		return
	}
	views := make([]transactionView, 0, len(items))
	for _, t := range items {
		views = append(views, viewTransaction(t))
	}
	body := map[string]any{"transactions": views, "next_before": nil}
	if len(items) == limit {
		body["next_before"] = items[len(items)-1].TxID
	}
	platform.WriteJSON(w, http.StatusOK, body)
}

func (a *API) getTransaction(w http.ResponseWriter, r *http.Request) {
	t, err := a.Store.Transaction(r.Context(), r.PathValue("id"))
	if errors.Is(err, ErrNotFound) {
		platform.WriteError(w, http.StatusNotFound, "NOT_FOUND")
		return
	}
	if err != nil {
		a.fail(w, err)
		return
	}
	platform.WriteJSON(w, http.StatusOK, viewTransaction(t))
}

func (a *API) postTransaction(w http.ResponseWriter, r *http.Request) {
	caller := platform.Caller(r)
	var req PostRequest
	if err := platform.ReadJSON(r, &req); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	if !permitted[caller][req.Type] {
		platform.WriteError(w, http.StatusForbidden, "TYPE_NOT_PERMITTED")
		return
	}
	amount, err := platform.ParseAmount(req.Amount)
	if err != nil || amount <= 0 {
		platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_AMOUNT")
		return
	}
	if !currencyPattern.MatchString(req.Currency) || req.Method == "" || len(req.Reference) > 140 || len(req.IdempotencyKey) > 128 {
		platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_TRANSACTION")
		return
	}
	if req.Context == nil {
		req.Context = map[string]any{}
	}
	t, created, err := a.Store.Post(r.Context(), caller, req, amount)
	for _, known := range []error{ErrWalletNotFound, ErrWalletInactive, ErrCurrencyMismatch, ErrSameWallet} {
		if errors.Is(err, known) {
			platform.WriteError(w, http.StatusUnprocessableEntity, known.Error())
			return
		}
	}
	if err != nil {
		a.fail(w, err)
		return
	}
	if created {
		context, _ := json.Marshal(t.Context)
		a.Logger.Info("transaction", "tx_id", t.TxID, "type", t.Type, "status", t.Status, "failure_reason", t.FailureReason,
			"amount", platform.FormatMinor(t.AmountMinor), "currency", t.Currency, "debit_wallet", t.DebitWallet,
			"credit_wallet", t.CreditWallet, "method", t.Method, "caller", caller, "context", string(context))
		platform.WriteJSON(w, http.StatusCreated, viewTransaction(t))
		return
	}
	platform.WriteJSON(w, http.StatusOK, viewTransaction(t))
}

func (a *API) setStatus(w http.ResponseWriter, r *http.Request) {
	if platform.Caller(r) != "back-office" {
		platform.WriteError(w, http.StatusForbidden, "FORBIDDEN")
		return
	}
	var body struct {
		Status string `json:"status"`
		Reason string `json:"reason"`
		Actor  string `json:"actor"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	if (body.Status != "ACTIVE" && body.Status != "FROZEN") || body.Reason == "" || body.Actor == "" || len(body.Reason) > 280 {
		platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_STATUS_CHANGE")
		return
	}
	wallet, err := a.Store.SetStatus(r.Context(), r.PathValue("id"), body.Status)
	if errors.Is(err, ErrNotFound) {
		platform.WriteError(w, http.StatusNotFound, "NOT_FOUND")
		return
	}
	if err != nil {
		a.fail(w, err)
		return
	}
	a.Logger.Info("wallet_status_changed", "wallet_id", wallet.WalletID, "status", body.Status, "reason", body.Reason, "actor", body.Actor,
		"caller", platform.Caller(r))
	platform.WriteJSON(w, http.StatusOK, viewWallet(wallet))
}

func (a *API) reconcile(w http.ResponseWriter, r *http.Request) {
	wallets, mismatched, err := a.Store.Reconcile(r.Context())
	if err != nil {
		a.fail(w, err)
		return
	}
	platform.WriteJSON(w, http.StatusOK, map[string]int{"wallets": wallets, "mismatched": mismatched})
}

func (a *API) fail(w http.ResponseWriter, err error) {
	a.Logger.Error("request failed", "error", err.Error())
	platform.WriteError(w, http.StatusInternalServerError, "INTERNAL_ERROR")
}
