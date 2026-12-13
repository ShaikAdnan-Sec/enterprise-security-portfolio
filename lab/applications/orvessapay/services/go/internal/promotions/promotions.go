package promotions

import (
	"crypto/rand"
	"embed"
	"encoding/hex"
	"errors"
	"io/fs"
	"log/slog"
	"net/http"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"

	"orvessapay/internal/platform"
)

//go:embed migrations/*.sql
var migrationFiles embed.FS

func Migrations() fs.FS {
	sub, err := fs.Sub(migrationFiles, "migrations")
	if err != nil {
		panic(err)
	}
	return sub
}

type Campaign struct {
	Code                string    `json:"code"`
	Name                string    `json:"name"`
	Currency            string    `json:"currency"`
	MinTopUp            string    `json:"min_topup"`
	RatePercent         float64   `json:"rate_percent"`
	Cap                 string    `json:"cap"`
	PerCustomerPerMonth int       `json:"per_customer_per_month"`
	EndsAt              time.Time `json:"ends_at"`
	minTopUpMinor       int64
	rateBP              int64
	capMinor            int64
	budgetMinor         int64
	spentMinor          int64
}

type ledgerTransaction struct {
	TxID         string    `json:"tx_id"`
	Type         string    `json:"type"`
	Status       string    `json:"status"`
	Amount       string    `json:"amount"`
	Currency     string    `json:"currency"`
	CreditWallet string    `json:"credit_wallet"`
	CreatedAt    time.Time `json:"created_at"`
}

type API struct {
	Pool   *pgxpool.Pool
	Ledger *platform.ServiceClient
	Logger *slog.Logger
	Now    func() time.Time
}

func (a *API) Routes(tokens map[string]string) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		platform.WriteJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	api := http.NewServeMux()
	api.HandleFunc("GET /v1/campaigns", a.listCampaigns)
	api.HandleFunc("POST /v1/claims", a.claim)
	mux.Handle("/v1/", platform.ServiceAuth(tokens, api))
	return mux
}

func (a *API) now() time.Time {
	if a.Now != nil {
		return a.Now()
	}
	return time.Now()
}

const campaignColumns = "code, name, currency, min_topup_minor, rate_bp, cap_minor, per_customer_per_month, budget_minor, spent_minor, ends_at"

func scanCampaign(row pgx.Row) (Campaign, error) {
	var c Campaign
	err := row.Scan(&c.Code, &c.Name, &c.Currency, &c.minTopUpMinor, &c.rateBP, &c.capMinor, &c.PerCustomerPerMonth, &c.budgetMinor, &c.spentMinor, &c.EndsAt)
	c.MinTopUp = platform.FormatMinor(c.minTopUpMinor)
	c.Cap = platform.FormatMinor(c.capMinor)
	c.RatePercent = float64(c.rateBP) / 100
	return c, err
}

func (a *API) listCampaigns(w http.ResponseWriter, r *http.Request) {
	rows, err := a.Pool.Query(r.Context(), "SELECT "+campaignColumns+" FROM campaigns WHERE currency = $1 AND now() BETWEEN starts_at AND ends_at AND spent_minor < budget_minor ORDER BY code",
		r.URL.Query().Get("currency"))
	if err != nil {
		a.fail(w, err)
		return
	}
	defer rows.Close()
	campaigns := []Campaign{}
	for rows.Next() {
		c, err := scanCampaign(rows)
		if err != nil {
			a.fail(w, err)
			return
		}
		campaigns = append(campaigns, c)
	}
	platform.WriteJSON(w, http.StatusOK, map[string]any{"campaigns": campaigns})
}

func monthStart(t time.Time) time.Time {
	local := t.In(time.FixedZone("MYT", 8*3600))
	return time.Date(local.Year(), local.Month(), 1, 0, 0, 0, 0, local.Location())
}

func reference() string {
	raw := make([]byte, 12)
	_, _ = rand.Read(raw)
	return hex.EncodeToString(raw)
}

func (a *API) claim(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	if platform.Caller(r) != "wallet-api" {
		platform.WriteError(w, http.StatusForbidden, "FORBIDDEN")
		return
	}
	var body struct {
		CampaignCode string `json:"campaign_code"`
		CustomerID   string `json:"customer_id"`
		WalletID     string `json:"wallet_id"`
		TopUpTxID    string `json:"topup_tx_id"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	campaign, err := scanCampaign(a.Pool.QueryRow(ctx, "SELECT "+campaignColumns+" FROM campaigns WHERE code = $1 AND now() BETWEEN starts_at AND ends_at", body.CampaignCode))
	if errors.Is(err, pgx.ErrNoRows) {
		platform.WriteError(w, http.StatusNotFound, "CAMPAIGN_NOT_FOUND")
		return
	}
	if err != nil {
		a.fail(w, err)
		return
	}

	var topUp ledgerTransaction
	status, err := a.Ledger.Do(ctx, http.MethodGet, "/v1/transactions/"+body.TopUpTxID, nil, &topUp)
	if err != nil {
		a.fail(w, err)
		return
	}
	amount, _ := platform.ParseAmount(topUp.Amount)
	if status != http.StatusOK || topUp.Type != "TOPUP" || topUp.Status != "SUCCESS" || topUp.CreditWallet != body.WalletID ||
		topUp.Currency != campaign.Currency || amount < campaign.minTopUpMinor || a.now().Sub(topUp.CreatedAt) > 7*24*time.Hour {
		platform.WriteError(w, http.StatusUnprocessableEntity, "TOPUP_NOT_ELIGIBLE")
		return
	}

	var claimedThisMonth int
	var topUpClaimed bool
	err = a.Pool.QueryRow(ctx, `SELECT
		(SELECT count(*) FROM claims WHERE customer_id = $1 AND campaign_code = $2 AND created_at >= $3),
		EXISTS (SELECT 1 FROM claims WHERE topup_tx_id = $4)`,
		body.CustomerID, campaign.Code, monthStart(a.now()), body.TopUpTxID).Scan(&claimedThisMonth, &topUpClaimed)
	if err != nil {
		a.fail(w, err)
		return
	}
	if claimedThisMonth >= campaign.PerCustomerPerMonth || topUpClaimed {
		platform.WriteError(w, http.StatusConflict, "ALREADY_CLAIMED")
		return
	}

	cashback := amount * campaign.rateBP / 10000
	if cashback > campaign.capMinor {
		cashback = campaign.capMinor
	}
	if campaign.spentMinor+cashback > campaign.budgetMinor {
		platform.WriteError(w, http.StatusConflict, "BUDGET_EXHAUSTED")
		return
	}

	var credited ledgerTransaction
	status, err = a.Ledger.Do(ctx, http.MethodPost, "/v1/transactions", map[string]any{
		"type": "PROMO_CASHBACK", "debit_wallet": "SYS-PROMO-" + campaign.Currency, "credit_wallet": body.WalletID,
		"amount": platform.FormatMinor(cashback), "currency": campaign.Currency, "method": "SYSTEM", "reference": campaign.Code,
		"idempotency_key": "promo:" + reference(),
		"context":         map[string]any{"customer_id": body.CustomerID, "campaign": campaign.Code, "topup_tx_id": body.TopUpTxID},
	}, &credited)
	if err != nil {
		a.fail(w, err)
		return
	}
	if status != http.StatusCreated || credited.Status != "SUCCESS" {
		platform.WriteError(w, http.StatusConflict, "CREDIT_FAILED")
		return
	}

	var claimID string
	err = a.Pool.QueryRow(ctx, `INSERT INTO claims (campaign_code, customer_id, wallet_id, topup_tx_id, amount_minor, ledger_tx_id)
		VALUES ($1, $2, $3, $4, $5, $6) RETURNING claim_id`,
		campaign.Code, body.CustomerID, body.WalletID, body.TopUpTxID, cashback, credited.TxID).Scan(&claimID)
	if err != nil {
		a.fail(w, err)
		return
	}
	if _, err := a.Pool.Exec(ctx, "UPDATE campaigns SET spent_minor = spent_minor + $2 WHERE code = $1", campaign.Code, cashback); err != nil {
		a.fail(w, err)
		return
	}
	a.Logger.Info("promotion_claimed", "claim_id", claimID, "campaign", campaign.Code, "customer_id", body.CustomerID,
		"topup_tx_id", body.TopUpTxID, "amount", platform.FormatMinor(cashback), "ledger_tx_id", credited.TxID)
	platform.WriteJSON(w, http.StatusCreated, map[string]any{
		"claim_id": claimID, "campaign_code": campaign.Code, "amount": platform.FormatMinor(cashback), "currency": campaign.Currency,
		"ledger_tx_id": credited.TxID, "status": "CREDITED",
	})
}

func (a *API) fail(w http.ResponseWriter, err error) {
	a.Logger.Error("request failed", "error", err.Error())
	platform.WriteError(w, http.StatusInternalServerError, "INTERNAL_ERROR")
}
