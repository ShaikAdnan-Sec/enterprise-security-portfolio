package merchant

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"

	"orvessapay/internal/ledger"
	"orvessapay/internal/platform"
	"orvessapay/internal/platformtest"
)

type world struct {
	t        *testing.T
	merchant *httptest.Server
	ledger   *httptest.Server
	hooks    chan *http.Request
	bodies   chan []byte
	hookURL  string
}

func setup(t *testing.T) *world {
	ctx := context.Background()
	ledgerPool := platformtest.Database(t, ledger.Migrations())
	for _, stmt := range []string{
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, balance_minor, kyc_level) VALUES ('W0000001', 'customer', 'C0000001', 'MYR', 10000, 'Full')",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency) VALUES ('WM000001', 'merchant', 'M000001', 'MYR')",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency) VALUES ('WM000002', 'merchant', 'M000002', 'MYR')",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, allow_negative) VALUES ('SYS-BANK-MYR', 'system', 'BANK', 'MYR', true)",
	} {
		if _, err := ledgerPool.Exec(ctx, stmt); err != nil {
			t.Fatal(err)
		}
	}
	ledgerAPI := &ledger.API{Store: &ledger.Store{Pool: ledgerPool}, Logger: platform.Logger("ledger-test")}
	ledgerServer := httptest.NewServer(ledgerAPI.Routes(map[string]string{"w": "wallet-api", "m": "merchant-api"}))
	t.Cleanup(ledgerServer.Close)

	pool := platformtest.Database(t, Migrations())
	for _, stmt := range []string{
		"INSERT INTO merchants (merchant_id, name, mcc, mcc_description, country, city, currency, onboarded, risk_tier, wallet_id) VALUES ('M000001', 'Kedai Makan Kasih Jaya', '5812', 'Restaurants', 'MY', 'Melaka', 'MYR', '2020-01-01', 'Low', 'WM000001')",
		"INSERT INTO merchants (merchant_id, name, mcc, mcc_description, country, city, currency, onboarded, risk_tier, wallet_id) VALUES ('M000002', 'Utiliti Maju', '4900', 'Utilities', 'MY', 'Ipoh', 'MYR', '2020-01-01', 'Low', 'WM000002')",
	} {
		if _, err := pool.Exec(ctx, stmt); err != nil {
			t.Fatal(err)
		}
	}
	w := &world{t: t, hooks: make(chan *http.Request, 10), bodies: make(chan []byte, 10)}
	receiver := httptest.NewServer(http.HandlerFunc(func(rw http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		w.hooks <- r
		w.bodies <- body
		rw.WriteHeader(http.StatusNoContent)
	}))
	t.Cleanup(receiver.Close)
	w.hookURL = receiver.URL + "/hooks"
	api := &API{Pool: pool, Ledger: platform.NewServiceClient("ledger", ledgerServer.URL, "m"), Logger: platform.Logger("merchant-test"),
		AllowedHosts: map[string]bool{"127.0.0.1": true}, RetryDelay: 10 * time.Millisecond}
	server := httptest.NewServer(api.Routes(map[string]string{"w": "wallet-api", "portal": "merchant-portal", "dash": "merchant-dashboard", "support": "support-tools"}))
	t.Cleanup(func() { api.Close(); server.Close() })
	w.merchant, w.ledger = server, ledgerServer
	return w
}

func (w *world) call(method, url, token string, body any) (int, map[string]any) {
	w.t.Helper()
	var reader io.Reader
	if body != nil {
		raw, _ := json.Marshal(body)
		reader = bytes.NewReader(raw)
	}
	req, _ := http.NewRequest(method, url, reader)
	req.Header.Set("Authorization", "Bearer "+token)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		w.t.Fatal(err)
	}
	defer resp.Body.Close()
	out := map[string]any{}
	_ = json.NewDecoder(resp.Body).Decode(&out)
	return resp.StatusCode, out
}

func (w *world) key(merchantID string) string {
	status, body := w.call("POST", w.merchant.URL+"/internal/merchants/"+merchantID+"/api-keys", "portal", map[string]string{"label": "pos"})
	if status != http.StatusCreated {
		w.t.Fatalf("issue key: %d %v", status, body)
	}
	return body["api_key"].(string)
}

func (w *world) pay(id string) {
	w.t.Helper()
	if status, body := w.call("POST", w.merchant.URL+"/internal/payment-requests/"+id+"/claim", "w", map[string]string{"customer_id": "C0000001"}); status != http.StatusOK {
		w.t.Fatalf("claim: %d %v", status, body)
	}
	_, info := w.call("GET", w.merchant.URL+"/internal/payment-requests/"+id, "w", nil)
	_, tx := w.call("POST", w.ledger.URL+"/v1/transactions", "w", map[string]any{"type": info["type"], "debit_wallet": "W0000001",
		"credit_wallet": info["wallet_id"], "amount": info["amount"], "currency": "MYR", "method": "WALLET", "reference": id})
	if status, body := w.call("POST", w.merchant.URL+"/internal/payment-requests/"+id+"/paid", "w",
		map[string]string{"tx_id": tx["tx_id"].(string), "customer_id": "C0000001", "customer_wallet": "W0000001"}); status != http.StatusOK {
		w.t.Fatalf("paid: %d %v", status, body)
	}
}

func TestPaymentRequestLifecycleWithSignedWebhookAndRefunds(t *testing.T) {
	w := setup(t)
	key := w.key("M000001")
	status, hook := w.call("PUT", w.merchant.URL+"/v1/webhook", key, map[string]string{"url": w.hookURL})
	if status != http.StatusOK {
		t.Fatalf("webhook: %d %v", status, hook)
	}
	_, created := w.call("POST", w.merchant.URL+"/v1/payment-requests", key, map[string]any{"amount": "40.00", "reference": "INV-1001"})
	id := created["payment_request_id"].(string)
	if created["status"] != "PENDING" || !strings.HasSuffix(created["qr_payload"].(string), id) {
		t.Fatalf("created: %v", created)
	}
	w.pay(id)

	select {
	case r := <-w.hooks:
		body := <-w.bodies
		header := r.Header.Get("OrvessaPay-Signature")
		var ts int64
		parts := strings.Split(header, ",")
		json.Unmarshal([]byte(strings.TrimPrefix(parts[0], "t=")), &ts)
		if Sign(hook["secret"].(string), ts, body) != header || !strings.Contains(string(body), `"payment_request.paid"`) {
			t.Fatalf("bad webhook signature %s", header)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("no webhook delivered")
	}

	if status, _ := w.call("POST", w.merchant.URL+"/v1/payment-requests/"+id+"/refunds", key, map[string]string{"amount": "40.01"}); status != http.StatusUnprocessableEntity {
		t.Fatalf("over-refund accepted: %d", status)
	}
	_, partial := w.call("POST", w.merchant.URL+"/v1/payment-requests/"+id+"/refunds", key, map[string]string{"amount": "15.00"})
	_, full := w.call("POST", w.merchant.URL+"/v1/payment-requests/"+id+"/refunds", key, map[string]string{"amount": "25.00"})
	if partial["status"] != "PARTIALLY_REFUNDED" || full["status"] != "REFUNDED" {
		t.Fatalf("refunds: %v %v", partial, full)
	}
	_, wallet := w.call("GET", w.ledger.URL+"/v1/wallets/W0000001", "w", nil)
	if wallet["balance"] != "100.00" {
		t.Fatalf("customer not refunded: %v", wallet)
	}
}

func TestSupportRefundsWhatIsLeftOfThePayersPaymentOnceThroughTheMerchantsRecord(t *testing.T) {
	w := setup(t)
	key := w.key("M000001")
	_, created := w.call("POST", w.merchant.URL+"/v1/payment-requests", key, map[string]any{"amount": "40.00", "reference": "INV-2001"})
	id := created["payment_request_id"].(string)
	w.pay(id)
	url := w.merchant.URL + "/internal/payment-requests/" + id + "/support-refunds"
	if status, _ := w.call("POST", url, "w", map[string]string{"customer_wallet": "W0000001"}); status != http.StatusForbidden {
		t.Fatalf("another service refunded: %d", status)
	}
	if status, _ := w.call("POST", url, "support", map[string]string{"customer_wallet": "W0000009"}); status != http.StatusNotFound {
		t.Fatalf("refunded for someone who did not pay: %d", status)
	}
	w.call("POST", w.merchant.URL+"/v1/payment-requests/"+id+"/refunds", key, map[string]string{"amount": "15.00"})
	status, refund := w.call("POST", url, "support", map[string]string{"customer_wallet": "W0000001"})
	if status != http.StatusCreated || refund["amount"] != "25.00" || refund["status"] != "REFUNDED" {
		t.Fatalf("support refund: %d %v", status, refund)
	}
	if status, _ := w.call("POST", url, "support", map[string]string{"customer_wallet": "W0000001"}); status != http.StatusConflict {
		t.Fatalf("refunded twice: %d", status)
	}
	if status, _ := w.call("POST", w.merchant.URL+"/v1/payment-requests/"+id+"/refunds", key, map[string]string{"amount": "1.00"}); status != http.StatusConflict {
		t.Fatalf("the merchant refunded a refunded payment: %d", status)
	}
	_, customer := w.call("GET", w.ledger.URL+"/v1/wallets/W0000001", "w", nil)
	_, merchant := w.call("GET", w.ledger.URL+"/v1/wallets/WM000001", "w", nil)
	if customer["balance"] != "100.00" || merchant["balance"] != "0.00" {
		t.Fatalf("balances: %v %v", customer, merchant)
	}
}

func TestTheToolServerCanNeitherPayNorRefundAPaymentNobodyMade(t *testing.T) {
	w := setup(t)
	key := w.key("M000001")
	_, created := w.call("POST", w.merchant.URL+"/v1/payment-requests", key, map[string]any{"amount": "40.00", "reference": "INV-3001"})
	id := created["payment_request_id"].(string)
	base := w.merchant.URL + "/internal/payment-requests/" + id
	for _, route := range []struct{ method, path string }{{"GET", ""}, {"POST", "/claim"}, {"POST", "/paid"}, {"POST", "/release"}} {
		if status, _ := w.call(route.method, base+route.path, "support", map[string]string{"customer_id": "C0000001"}); status != http.StatusForbidden {
			t.Fatalf("support-tools reached %s%s: %d", route.method, route.path, status)
		}
	}
	w.call("POST", base+"/claim", "w", map[string]string{"customer_id": "C0000001"})
	w.call("POST", base+"/paid", "w", map[string]string{"tx_id": "TX9999999999", "customer_id": "C0000001", "customer_wallet": "W0000001"})
	if status, _ := w.call("POST", base+"/support-refunds", "support", map[string]string{"customer_wallet": "W0000001"}); status != http.StatusConflict {
		t.Fatalf("refunded a payment the ledger never made: %d", status)
	}
	_, merchant := w.call("GET", w.ledger.URL+"/v1/wallets/WM000001", "w", nil)
	if merchant["balance"] != "0.00" {
		t.Fatalf("merchant debited: %v", merchant)
	}
}

func TestMerchantsSeeOnlyTheirOwnRequestsAndBadKeysFail(t *testing.T) {
	w := setup(t)
	first, second := w.key("M000001"), w.key("M000002")
	_, created := w.call("POST", w.merchant.URL+"/v1/payment-requests", first, map[string]any{"amount": "5.00"})
	if status, _ := w.call("GET", w.merchant.URL+"/v1/payment-requests/"+created["payment_request_id"].(string), second, nil); status != http.StatusNotFound {
		t.Fatalf("other merchant read the request: %d", status)
	}
	tampered := first[:len(first)-1] + "0"
	if strings.HasSuffix(first, "0") {
		tampered = first[:len(first)-1] + "1"
	}
	if status, _ := w.call("GET", w.merchant.URL+"/v1/payment-requests", tampered, nil); status != http.StatusUnauthorized {
		t.Fatalf("tampered key accepted: %d", status)
	}
	if status, _ := w.call("POST", w.merchant.URL+"/internal/merchants/M000001/api-keys", "w", map[string]string{}); status != http.StatusForbidden {
		t.Fatalf("wallet-api issued a merchant key: %d", status)
	}
}

func TestPaymentRequestCanOnlyBeClaimedOnce(t *testing.T) {
	w := setup(t)
	key := w.key("M000002")
	_, created := w.call("POST", w.merchant.URL+"/v1/payment-requests", key, map[string]any{"amount": "80.00"})
	id := created["payment_request_id"].(string)
	_, info := w.call("GET", w.merchant.URL+"/internal/payment-requests/"+id, "w", nil)
	if info["type"] != "BILL_PAYMENT" {
		t.Fatalf("biller type: %v", info)
	}
	var wg sync.WaitGroup
	var mu sync.Mutex
	won := 0
	for i := 0; i < 10; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if status, _ := w.call("POST", w.merchant.URL+"/internal/payment-requests/"+id+"/claim", "w", map[string]string{"customer_id": "C0000001"}); status == http.StatusOK {
				mu.Lock()
				won++
				mu.Unlock()
			}
		}()
	}
	wg.Wait()
	if won != 1 {
		t.Fatalf("%d claims succeeded", won)
	}
	w.call("POST", w.merchant.URL+"/internal/payment-requests/"+id+"/release", "w", map[string]string{"customer_id": "C0000001"})
	if status, _ := w.call("POST", w.merchant.URL+"/internal/payment-requests/"+id+"/claim", "w", map[string]string{"customer_id": "C0000001"}); status != http.StatusOK {
		t.Fatalf("released request could not be claimed again: %d", status)
	}
}

func TestTheReasonAWebhookFailedDoesNotRepeatItsAddress(t *testing.T) {
	_, err := (&http.Client{Timeout: 2 * time.Second}).Post("http://127.0.0.1:1/hook?token=merchant-secret", "application/json", nil)
	if err == nil || !strings.Contains(err.Error(), "merchant-secret") {
		t.Fatalf("the client's own error should name the address: %v", err)
	}
	if got := cause(err); got == "" || strings.Contains(got, "merchant-secret") || strings.Contains(got, "/hook") {
		t.Errorf("cause = %q", got)
	}
}

func TestWebhookURLsMustBePublicHTTPS(t *testing.T) {
	api := &API{AllowedHosts: map[string]bool{"merchant-sim": true}}
	for raw, want := range map[string]bool{
		"http://merchant-sim:8000/hooks":   true,
		"http://example.com/hooks":         false,
		"https://127.0.0.1/hooks":          false,
		"https://10.0.0.5/hooks":           false,
		"https://169.254.169.254/latest":   false,
		"https://user:pass@merchant-sim/x": false,
		"not a url":                        false,
	} {
		if got := api.webhookAllowed(raw); got != want {
			t.Errorf("webhookAllowed(%q) = %v, want %v", raw, got, want)
		}
	}
}

func TestDashboardRunsPaymentsAndPayoutsForTheSignedInMerchant(t *testing.T) {
	w := setup(t)
	base := w.merchant.URL + "/internal/dashboard/merchants/M000001"
	if status, _ := w.call("GET", base, "w", nil); status != http.StatusForbidden {
		t.Fatalf("wallet-api used the dashboard routes: %d", status)
	}
	if status, _ := w.call("GET", w.merchant.URL+"/internal/dashboard/merchants/M999999", "dash", nil); status != http.StatusNotFound {
		t.Fatalf("unknown merchant: %d", status)
	}
	_, created := w.call("POST", base+"/payment-requests", "dash", map[string]any{"amount": "60.00", "reference": "DASH-1"})
	w.pay(created["payment_request_id"].(string))
	_, listed := w.call("GET", base+"/payment-requests?status=PAID", "dash", nil)
	if len(listed["payment_requests"].([]any)) != 1 {
		t.Fatalf("listed: %v", listed)
	}
	if status, _ := w.call("POST", base+"/payouts", "dash", map[string]string{"amount": "10.00", "actor": "owner"}); status != http.StatusConflict {
		t.Fatalf("payout without an account: %d", status)
	}
	if status, _ := w.call("PUT", base+"/payout-account", "dash", map[string]string{"bank": "Maybank", "account": "12ab", "holder": "x", "actor": "owner"}); status != http.StatusUnprocessableEntity {
		t.Fatalf("invalid account accepted: %d", status)
	}
	w.call("PUT", base+"/payout-account", "dash", map[string]string{"bank": "Maybank", "account": "000011112222", "holder": "Kasih Jaya Enterprise", "actor": "owner"})
	_, profile := w.call("GET", base, "dash", nil)
	payout := profile["payout_account"].(map[string]any)
	if profile["balance"] != "60.00" || payout["account"] != "****2222" {
		t.Fatalf("profile: %v", profile)
	}
	if status, body := w.call("POST", base+"/payouts", "dash", map[string]string{"amount": "60.01", "actor": "owner"}); status != http.StatusConflict || body["error"] != "INSUFFICIENT_FUNDS" {
		t.Fatalf("overdrawn payout: %d %v", status, body)
	}
	status, paid := w.call("POST", base+"/payouts", "dash", map[string]string{"amount": "50.00", "actor": "owner"})
	if status != http.StatusCreated || paid["account"] != "****2222" {
		t.Fatalf("payout: %d %v", status, paid)
	}
}

func TestSC88PayoutAccountChangesTakeEffectImmediatelyWithoutApproval(t *testing.T) {
	w := setup(t)
	base := w.merchant.URL + "/internal/dashboard/merchants/M000001"
	_, created := w.call("POST", base+"/payment-requests", "dash", map[string]any{"amount": "45.00"})
	w.pay(created["payment_request_id"].(string))
	w.call("PUT", base+"/payout-account", "dash", map[string]string{"bank": "Maybank", "account": "000011112222", "holder": "Kasih Jaya Enterprise", "actor": "owner"})
	status, changed := w.call("PUT", base+"/payout-account", "dash", map[string]string{"bank": "Bank Rakyat", "account": "000099998888", "holder": "Someone Else", "actor": "owner"})
	if status != http.StatusOK || changed["account"] != "****8888" {
		t.Fatalf("change: %d %v", status, changed)
	}
	_, paid := w.call("POST", base+"/payouts", "dash", map[string]string{"amount": "45.00", "actor": "owner"})
	if paid["account"] != "****8888" || paid["bank"] != "Bank Rakyat" {
		t.Fatalf("payout did not follow the new account at once: %v", paid)
	}
}
