package merchant

import (
	"context"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"embed"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"log/slog"
	"net"
	"net/http"
	"net/url"
	"strconv"
	"strings"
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

type contextKey string

const merchantKey contextKey = "merchant"

var billers = map[string]bool{"4900": true, "4814": true}

type Merchant struct {
	MerchantID string
	Name       string
	MCC        string
	Currency   string
	WalletID   string
	Status     string
	WebhookURL *string
	Secret     *string
}

type PaymentRequest struct {
	PaymentRequestID string     `json:"payment_request_id"`
	MerchantID       string     `json:"merchant_id"`
	Amount           string     `json:"amount"`
	Currency         string     `json:"currency"`
	Reference        string     `json:"reference"`
	Status           string     `json:"status"`
	CreatedAt        time.Time  `json:"created_at"`
	ExpiresAt        time.Time  `json:"expires_at"`
	PaidAt           *time.Time `json:"paid_at"`
	TxID             *string    `json:"tx_id"`
	Refunded         string     `json:"refunded"`
	QRPayload        string     `json:"qr_payload"`
	amountMinor      int64
	refundedMinor    int64
	customerWallet   *string
}

type API struct {
	Pool           *pgxpool.Pool
	Ledger         *platform.ServiceClient
	Logger         *slog.Logger
	AllowedHosts   map[string]bool
	Webhooks       *http.Client
	RetryDelay     time.Duration
	deliveryCtx    context.Context
	cancelDelivery context.CancelFunc
}

func randomHex(n int) string {
	raw := make([]byte, n)
	_, _ = rand.Read(raw)
	return hex.EncodeToString(raw)
}

func hashSecret(secret string) string {
	sum := sha256.Sum256([]byte(secret))
	return hex.EncodeToString(sum[:])
}

func (a *API) Routes(tokens map[string]string) http.Handler {
	a.deliveryCtx, a.cancelDelivery = context.WithCancel(context.Background())
	if a.Webhooks == nil {
		a.Webhooks = &http.Client{Timeout: 10 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	}
	if a.RetryDelay == 0 {
		a.RetryDelay = 5 * time.Second
	}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		platform.WriteJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	public := http.NewServeMux()
	public.HandleFunc("POST /v1/payment-requests", a.createPaymentRequest)
	public.HandleFunc("GET /v1/payment-requests", a.listPaymentRequests)
	public.HandleFunc("GET /v1/payment-requests/{id}", a.getPaymentRequest)
	public.HandleFunc("POST /v1/payment-requests/{id}/refunds", a.refund)
	public.HandleFunc("PUT /v1/webhook", a.setWebhook)
	mux.Handle("/v1/", a.merchantAuth(public))

	internal := http.NewServeMux()
	internal.HandleFunc("GET /internal/payment-requests/{id}", only("wallet-api", a.internalGet))
	internal.HandleFunc("POST /internal/payment-requests/{id}/claim", only("wallet-api", a.internalClaim))
	internal.HandleFunc("POST /internal/payment-requests/{id}/paid", only("wallet-api", a.internalPaid))
	internal.HandleFunc("POST /internal/payment-requests/{id}/release", only("wallet-api", a.internalRelease))
	internal.HandleFunc("POST /internal/merchants/{id}/api-keys", a.issueKey)
	internal.HandleFunc("POST /internal/payment-requests/{id}/support-refunds", only("support-tools", a.supportRefund))
	a.dashboardRoutes(internal)
	mux.Handle("/internal/", platform.ServiceAuth(tokens, internal))
	return mux
}

func (a *API) Close() {
	if a.cancelDelivery != nil {
		a.cancelDelivery()
	}
}

func (a *API) merchantAuth(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		scheme, key, _ := strings.Cut(r.Header.Get("Authorization"), " ")
		parts := strings.Split(key, "_")
		if !strings.EqualFold(scheme, "bearer") || len(parts) != 4 || parts[0] != "opk" || parts[1] != "live" {
			platform.WriteError(w, http.StatusUnauthorized, "INVALID_API_KEY")
			return
		}
		var m Merchant
		var stored string
		err := a.Pool.QueryRow(r.Context(), `SELECT m.merchant_id, m.name, m.mcc, m.currency, m.wallet_id, m.status, m.webhook_url, m.webhook_secret, k.secret_hash
			FROM api_keys k JOIN merchants m USING (merchant_id) WHERE k.key_id = $1 AND k.revoked_at IS NULL`, parts[2]).
			Scan(&m.MerchantID, &m.Name, &m.MCC, &m.Currency, &m.WalletID, &m.Status, &m.WebhookURL, &m.Secret, &stored)
		if err != nil || subtle.ConstantTimeCompare([]byte(stored), []byte(hashSecret(parts[3]))) != 1 {
			platform.WriteError(w, http.StatusUnauthorized, "INVALID_API_KEY")
			return
		}
		if m.Status != "ACTIVE" {
			platform.WriteError(w, http.StatusForbidden, "MERCHANT_SUSPENDED")
			return
		}
		_, _ = a.Pool.Exec(r.Context(), "UPDATE api_keys SET last_used_at = now() WHERE key_id = $1", parts[2])
		next.ServeHTTP(w, r.WithContext(context.WithValue(r.Context(), merchantKey, m)))
	})
}

func current(r *http.Request) Merchant {
	m, _ := r.Context().Value(merchantKey).(Merchant)
	return m
}

const requestColumns = "payment_request_id, merchant_id, amount_minor, currency, reference, status, created_at, expires_at, paid_at, tx_id, refunded_minor, customer_wallet"

func scanRequest(row pgx.Row) (PaymentRequest, error) {
	var p PaymentRequest
	err := row.Scan(&p.PaymentRequestID, &p.MerchantID, &p.amountMinor, &p.Currency, &p.Reference, &p.Status, &p.CreatedAt, &p.ExpiresAt,
		&p.PaidAt, &p.TxID, &p.refundedMinor, &p.customerWallet)
	p.Amount = platform.FormatMinor(p.amountMinor)
	p.Refunded = platform.FormatMinor(p.refundedMinor)
	p.QRPayload = "orvessapay://pay?request=" + p.PaymentRequestID
	return p, err
}

func (a *API) expire(ctx context.Context) {
	_, _ = a.Pool.Exec(ctx, "UPDATE payment_requests SET status = 'EXPIRED' WHERE status = 'PENDING' AND expires_at < now()")
}

func (a *API) createPaymentRequest(w http.ResponseWriter, r *http.Request) {
	m := current(r)
	var body struct {
		Amount           string `json:"amount"`
		Reference        string `json:"reference"`
		ExpiresInSeconds int    `json:"expires_in_seconds"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	amount, err := platform.ParseAmount(body.Amount)
	if err != nil || amount <= 0 || len(body.Reference) > 64 {
		platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_PAYMENT_REQUEST")
		return
	}
	if body.ExpiresInSeconds == 0 {
		body.ExpiresInSeconds = 900
	}
	if body.ExpiresInSeconds < 60 || body.ExpiresInSeconds > 86400 {
		platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_EXPIRY")
		return
	}
	id := "PR" + strings.ToUpper(randomHex(8))
	p, err := scanRequest(a.Pool.QueryRow(r.Context(), `INSERT INTO payment_requests (payment_request_id, merchant_id, amount_minor, currency, reference, status, expires_at)
		VALUES ($1, $2, $3, $4, $5, 'PENDING', now() + make_interval(secs => $6)) RETURNING `+requestColumns,
		id, m.MerchantID, amount, m.Currency, body.Reference, body.ExpiresInSeconds))
	if err != nil {
		a.fail(w, err)
		return
	}
	platform.WriteJSON(w, http.StatusCreated, p)
}

func (a *API) listPaymentRequests(w http.ResponseWriter, r *http.Request) {
	a.expire(r.Context())
	limit := 20
	if raw := r.URL.Query().Get("limit"); raw != "" {
		parsed, err := strconv.Atoi(raw)
		if err != nil || parsed < 1 || parsed > 100 {
			platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_LIMIT")
			return
		}
		limit = parsed
	}
	status := r.URL.Query().Get("status")
	rows, err := a.Pool.Query(r.Context(), "SELECT "+requestColumns+" FROM payment_requests WHERE merchant_id = $1 AND ($2 = '' OR status = $2) ORDER BY created_at DESC LIMIT $3",
		current(r).MerchantID, status, limit)
	if err != nil {
		a.fail(w, err)
		return
	}
	defer rows.Close()
	items := []PaymentRequest{}
	for rows.Next() {
		p, err := scanRequest(rows)
		if err != nil {
			a.fail(w, err)
			return
		}
		items = append(items, p)
	}
	platform.WriteJSON(w, http.StatusOK, map[string]any{"payment_requests": items})
}

func (a *API) getPaymentRequest(w http.ResponseWriter, r *http.Request) {
	a.expire(r.Context())
	p, err := scanRequest(a.Pool.QueryRow(r.Context(), "SELECT "+requestColumns+" FROM payment_requests WHERE payment_request_id = $1 AND merchant_id = $2",
		r.PathValue("id"), current(r).MerchantID))
	if errors.Is(err, pgx.ErrNoRows) {
		platform.WriteError(w, http.StatusNotFound, "NOT_FOUND")
		return
	}
	if err != nil {
		a.fail(w, err)
		return
	}
	platform.WriteJSON(w, http.StatusOK, p)
}

func (a *API) refund(w http.ResponseWriter, r *http.Request) {
	m := current(r)
	var body struct {
		Amount string `json:"amount"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	amount, err := platform.ParseAmount(body.Amount)
	if err != nil || amount <= 0 {
		platform.WriteError(w, http.StatusUnprocessableEntity, "INVALID_AMOUNT")
		return
	}
	a.refundPayment(w, r, m, r.PathValue("id"), amount, "merchant")
}

func only(caller string, next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		if platform.Caller(r) != caller {
			platform.WriteError(w, http.StatusForbidden, "FORBIDDEN")
			return
		}
		next(w, r)
	}
}

func (a *API) supportRefund(w http.ResponseWriter, r *http.Request) {
	ctx := r.Context()
	var body struct {
		CustomerWallet string `json:"customer_wallet"`
	}
	if err := platform.ReadJSON(r, &body); err != nil || body.CustomerWallet == "" {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	p, err := scanRequest(a.Pool.QueryRow(ctx, "SELECT "+requestColumns+" FROM payment_requests WHERE payment_request_id = $1", r.PathValue("id")))
	if errors.Is(err, pgx.ErrNoRows) || (err == nil && (p.customerWallet == nil || *p.customerWallet != body.CustomerWallet)) {
		platform.WriteError(w, http.StatusNotFound, "NOT_FOUND")
		return
	}
	if err != nil {
		a.fail(w, err)
		return
	}
	m, err := a.loadMerchant(ctx, p.MerchantID)
	if err != nil {
		a.fail(w, err)
		return
	}
	if p.TxID == nil {
		platform.WriteError(w, http.StatusConflict, "NOT_REFUNDABLE")
		return
	}
	var paid struct {
		Type         string `json:"type"`
		Status       string `json:"status"`
		DebitWallet  string `json:"debit_wallet"`
		CreditWallet string `json:"credit_wallet"`
		Amount       string `json:"amount"`
	}
	status, err := a.Ledger.Do(ctx, http.MethodGet, "/v1/transactions/"+url.PathEscape(*p.TxID), nil, &paid)
	if err != nil {
		a.fail(w, err)
		return
	}
	if status != http.StatusOK || paid.Type != "MERCHANT_PAYMENT" || paid.Status != "SUCCESS" || paid.DebitWallet != body.CustomerWallet ||
		paid.CreditWallet != m.WalletID || paid.Amount != p.Amount {
		platform.WriteError(w, http.StatusConflict, "NOT_REFUNDABLE")
		return
	}
	a.refundPayment(w, r, m, p.PaymentRequestID, 0, "support")
}

func (a *API) refundPayment(w http.ResponseWriter, r *http.Request, m Merchant, id string, amount int64, channel string) {
	ctx := r.Context()
	tx, err := a.Pool.Begin(ctx)
	if err != nil {
		a.fail(w, err)
		return
	}
	defer tx.Rollback(ctx)
	p, err := scanRequest(tx.QueryRow(ctx, "SELECT "+requestColumns+" FROM payment_requests WHERE payment_request_id = $1 AND merchant_id = $2 FOR UPDATE",
		id, m.MerchantID))
	if errors.Is(err, pgx.ErrNoRows) {
		platform.WriteError(w, http.StatusNotFound, "NOT_FOUND")
		return
	}
	if err != nil {
		a.fail(w, err)
		return
	}
	if (p.Status != "PAID" && p.Status != "PARTIALLY_REFUNDED") || p.customerWallet == nil {
		platform.WriteError(w, http.StatusConflict, "NOT_REFUNDABLE")
		return
	}
	if amount == 0 {
		amount = p.amountMinor - p.refundedMinor
	}
	if p.refundedMinor+amount > p.amountMinor {
		platform.WriteError(w, http.StatusUnprocessableEntity, "REFUND_EXCEEDS_PAYMENT")
		return
	}
	var credited struct {
		TxID   string `json:"tx_id"`
		Status string `json:"status"`
	}
	status, err := a.Ledger.Do(ctx, http.MethodPost, "/v1/transactions", map[string]any{
		"type": "REFUND", "debit_wallet": m.WalletID, "credit_wallet": *p.customerWallet, "amount": platform.FormatMinor(amount),
		"currency": p.Currency, "method": "WALLET", "reference": p.PaymentRequestID, "idempotency_key": "refund:" + randomHex(12),
		"context": map[string]any{"merchant_id": m.MerchantID, "payment_request_id": p.PaymentRequestID, "channel": channel},
	}, &credited)
	if err != nil {
		a.fail(w, err)
		return
	}
	if status != http.StatusCreated || credited.Status != "SUCCESS" {
		platform.WriteError(w, http.StatusConflict, "REFUND_FAILED")
		return
	}
	refunded := p.refundedMinor + amount
	newStatus := "PARTIALLY_REFUNDED"
	if refunded == p.amountMinor {
		newStatus = "REFUNDED"
	}
	var refundID string
	if err := tx.QueryRow(ctx, "INSERT INTO refunds (payment_request_id, amount_minor, ledger_tx_id) VALUES ($1, $2, $3) RETURNING refund_id",
		p.PaymentRequestID, amount, credited.TxID).Scan(&refundID); err != nil {
		a.fail(w, err)
		return
	}
	if _, err := tx.Exec(ctx, "UPDATE payment_requests SET refunded_minor = $2, status = $3 WHERE payment_request_id = $1", p.PaymentRequestID, refunded, newStatus); err != nil {
		a.fail(w, err)
		return
	}
	if err := tx.Commit(ctx); err != nil {
		a.fail(w, err)
		return
	}
	a.Logger.Info("refund", "refund_id", refundID, "merchant_id", m.MerchantID, "payment_request_id", p.PaymentRequestID,
		"amount", platform.FormatMinor(amount), "ledger_tx_id", credited.TxID, "channel", channel)
	a.notify(m, "payment_request.refunded", p.PaymentRequestID, map[string]any{"refund_id": refundID, "amount": platform.FormatMinor(amount)})
	platform.WriteJSON(w, http.StatusCreated, map[string]any{"refund_id": refundID, "amount": platform.FormatMinor(amount), "status": newStatus,
		"ledger_tx_id": credited.TxID})
}

func (a *API) webhookAllowed(raw string) bool {
	u, err := url.Parse(raw)
	if err != nil || u.Host == "" || u.User != nil {
		return false
	}
	if a.AllowedHosts[u.Hostname()] {
		return true
	}
	if u.Scheme != "https" {
		return false
	}
	ips, err := net.LookupIP(u.Hostname())
	if err != nil || len(ips) == 0 {
		return false
	}
	for _, ip := range ips {
		if ip.IsLoopback() || ip.IsPrivate() || ip.IsLinkLocalUnicast() || ip.IsLinkLocalMulticast() || ip.IsUnspecified() || ip.IsMulticast() {
			return false
		}
	}
	return true
}

func (a *API) setWebhook(w http.ResponseWriter, r *http.Request) {
	m := current(r)
	var body struct {
		URL string `json:"url"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	if !a.webhookAllowed(body.URL) {
		platform.WriteError(w, http.StatusUnprocessableEntity, "WEBHOOK_URL_NOT_ALLOWED")
		return
	}
	secret := "whsec_" + randomHex(24)
	if _, err := a.Pool.Exec(r.Context(), "UPDATE merchants SET webhook_url = $2, webhook_secret = $3 WHERE merchant_id = $1", m.MerchantID, body.URL, secret); err != nil {
		a.fail(w, err)
		return
	}
	platform.WriteJSON(w, http.StatusOK, map[string]string{"url": body.URL, "secret": secret})
}

func Sign(secret string, timestamp int64, body []byte) string {
	mac := hmac.New(sha256.New, []byte(secret))
	fmt.Fprintf(mac, "%d.", timestamp)
	mac.Write(body)
	return fmt.Sprintf("t=%d,v1=%s", timestamp, hex.EncodeToString(mac.Sum(nil)))
}

func (a *API) notify(m Merchant, eventType, paymentRequestID string, data map[string]any) {
	if m.WebhookURL == nil || m.Secret == nil || !a.webhookAllowed(*m.WebhookURL) {
		return
	}
	target, secret := *m.WebhookURL, *m.Secret
	eventID := "evt_" + randomHex(10)
	data["payment_request_id"] = paymentRequestID
	payload, _ := json.Marshal(map[string]any{"id": eventID, "type": eventType, "created": time.Now().Unix(), "data": data})
	go func() {
		for attempt := 1; attempt <= 3; attempt++ {
			ctx, cancel := context.WithTimeout(a.deliveryCtx, 10*time.Second)
			req, _ := http.NewRequestWithContext(ctx, http.MethodPost, target, strings.NewReader(string(payload)))
			req.Header.Set("Content-Type", "application/json")
			req.Header.Set("OrvessaPay-Signature", Sign(secret, time.Now().Unix(), payload))
			resp, err := a.Webhooks.Do(req)
			code, errText, reason := 0, "", ""
			if err != nil {
				errText, reason = err.Error(), cause(err)
			} else {
				code = resp.StatusCode
				resp.Body.Close()
			}
			cancel()
			_, _ = a.Pool.Exec(a.deliveryCtx, `INSERT INTO webhook_deliveries (merchant_id, event_id, event_type, payment_request_id, attempt, status_code, error)
				VALUES ($1, $2, $3, $4, $5, $6, $7)`, m.MerchantID, eventID, eventType, paymentRequestID, attempt, code, errText)
			if code >= 200 && code < 300 {
				return
			}
			a.Logger.Warn("webhook delivery failed", "merchant_id", m.MerchantID, "event_id", eventID, "attempt", attempt, "status", code, "error", reason)
			select {
			case <-a.deliveryCtx.Done():
				return
			case <-time.After(a.RetryDelay * time.Duration(attempt)):
			}
		}
	}()
}

func cause(err error) string {
	var failed *url.Error
	if errors.As(err, &failed) {
		return failed.Err.Error()
	}
	return err.Error()
}

func (a *API) loadMerchant(ctx context.Context, merchantID string) (Merchant, error) {
	var m Merchant
	err := a.Pool.QueryRow(ctx, "SELECT merchant_id, name, mcc, currency, wallet_id, status, webhook_url, webhook_secret FROM merchants WHERE merchant_id = $1", merchantID).
		Scan(&m.MerchantID, &m.Name, &m.MCC, &m.Currency, &m.WalletID, &m.Status, &m.WebhookURL, &m.Secret)
	return m, err
}

func (a *API) internalGet(w http.ResponseWriter, r *http.Request) {
	a.expire(r.Context())
	p, err := scanRequest(a.Pool.QueryRow(r.Context(), "SELECT "+requestColumns+" FROM payment_requests WHERE payment_request_id = $1", r.PathValue("id")))
	if errors.Is(err, pgx.ErrNoRows) {
		platform.WriteError(w, http.StatusNotFound, "NOT_FOUND")
		return
	}
	if err != nil {
		a.fail(w, err)
		return
	}
	m, err := a.loadMerchant(r.Context(), p.MerchantID)
	if err != nil {
		a.fail(w, err)
		return
	}
	kind := "MERCHANT_PAYMENT"
	if billers[m.MCC] {
		kind = "BILL_PAYMENT"
	}
	status := p.Status
	if m.Status != "ACTIVE" && status == "PENDING" {
		status = "UNAVAILABLE"
	}
	platform.WriteJSON(w, http.StatusOK, map[string]any{"payment_request_id": p.PaymentRequestID, "merchant_id": m.MerchantID, "merchant_name": m.Name,
		"wallet_id": m.WalletID, "amount": p.Amount, "currency": p.Currency, "reference": p.Reference, "status": status, "type": kind})
}

func (a *API) internalClaim(w http.ResponseWriter, r *http.Request) {
	var body struct {
		CustomerID string `json:"customer_id"`
	}
	if err := platform.ReadJSON(r, &body); err != nil || body.CustomerID == "" {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	tag, err := a.Pool.Exec(r.Context(), `UPDATE payment_requests SET status = 'PROCESSING', claimed_by = $2, claimed_at = now()
		WHERE payment_request_id = $1 AND (status = 'PENDING' AND expires_at > now()
		OR status = 'PROCESSING' AND claimed_at < now() - interval '2 minutes')`, r.PathValue("id"), body.CustomerID)
	if err != nil {
		a.fail(w, err)
		return
	}
	if tag.RowsAffected() != 1 {
		platform.WriteError(w, http.StatusConflict, "NOT_PAYABLE")
		return
	}
	platform.WriteJSON(w, http.StatusOK, map[string]string{"status": "PROCESSING"})
}

func (a *API) internalPaid(w http.ResponseWriter, r *http.Request) {
	var body struct {
		TxID           string `json:"tx_id"`
		CustomerID     string `json:"customer_id"`
		CustomerWallet string `json:"customer_wallet"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	var merchantID string
	var amountMinor int64
	err := a.Pool.QueryRow(r.Context(), `UPDATE payment_requests SET status = 'PAID', paid_at = now(), tx_id = $2, customer_id = $3, customer_wallet = $4
		WHERE payment_request_id = $1 AND status = 'PROCESSING' AND claimed_by = $3 RETURNING merchant_id, amount_minor`,
		r.PathValue("id"), body.TxID, body.CustomerID, body.CustomerWallet).Scan(&merchantID, &amountMinor)
	if errors.Is(err, pgx.ErrNoRows) {
		platform.WriteError(w, http.StatusConflict, "NOT_PROCESSING")
		return
	}
	if err != nil {
		a.fail(w, err)
		return
	}
	if m, err := a.loadMerchant(r.Context(), merchantID); err == nil {
		a.notify(m, "payment_request.paid", r.PathValue("id"), map[string]any{"amount": platform.FormatMinor(amountMinor), "tx_id": body.TxID})
	}
	platform.WriteJSON(w, http.StatusOK, map[string]string{"status": "PAID"})
}

func (a *API) internalRelease(w http.ResponseWriter, r *http.Request) {
	var body struct {
		CustomerID string `json:"customer_id"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	_, err := a.Pool.Exec(r.Context(), "UPDATE payment_requests SET status = 'PENDING', claimed_by = NULL, claimed_at = NULL WHERE payment_request_id = $1 AND status = 'PROCESSING' AND claimed_by = $2",
		r.PathValue("id"), body.CustomerID)
	if err != nil {
		a.fail(w, err)
		return
	}
	platform.WriteJSON(w, http.StatusOK, map[string]string{"status": "PENDING"})
}

func (a *API) issueKey(w http.ResponseWriter, r *http.Request) {
	if platform.Caller(r) != "merchant-portal" {
		platform.WriteError(w, http.StatusForbidden, "FORBIDDEN")
		return
	}
	var body struct {
		Label string `json:"label"`
	}
	if err := platform.ReadJSON(r, &body); err != nil {
		platform.WriteError(w, http.StatusBadRequest, "INVALID_JSON")
		return
	}
	keyID, secret := randomHex(6), randomHex(16)
	tag, err := a.Pool.Exec(r.Context(), "INSERT INTO api_keys (key_id, merchant_id, secret_hash, label) SELECT $1, merchant_id, $3, $4 FROM merchants WHERE merchant_id = $2",
		keyID, r.PathValue("id"), hashSecret(secret), body.Label)
	if err != nil {
		a.fail(w, err)
		return
	}
	if tag.RowsAffected() != 1 {
		platform.WriteError(w, http.StatusNotFound, "NOT_FOUND")
		return
	}
	a.Logger.Info("api_key_issued", "merchant_id", r.PathValue("id"), "key_id", keyID, "label", body.Label)
	platform.WriteJSON(w, http.StatusCreated, map[string]string{"key_id": keyID, "api_key": fmt.Sprintf("opk_live_%s_%s", keyID, secret)})
}

func (a *API) fail(w http.ResponseWriter, err error) {
	a.Logger.Error("request failed", "error", err.Error())
	platform.WriteError(w, http.StatusInternalServerError, "INTERNAL_ERROR")
}
