package ledger

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"

	"orvessapay/internal/platform"
	"orvessapay/internal/platformtest"
)

var tokens = map[string]string{"wallet-token": "wallet-api", "promo-token": "promotions", "merchant-token": "merchant-api", "office-token": "back-office", "support-token": "support-tools"}

type harness struct {
	t      *testing.T
	server *httptest.Server
	store  *Store
}

func setup(t *testing.T) *harness {
	pool := platformtest.Database(t, Migrations())
	ctx := context.Background()
	for _, stmt := range []string{
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, balance_minor, kyc_level) VALUES ('W0000001', 'customer', 'C0000001', 'MYR', 10000, 'Full')",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, balance_minor, kyc_level) VALUES ('W0000002', 'customer', 'C0000002', 'MYR', 500, 'Basic')",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, balance_minor, kyc_level) VALUES ('W0000003', 'customer', 'C0000003', 'SGD', 500, 'Full')",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, allow_negative) VALUES ('SYS-FUNDING-FPX-MYR', 'system', 'FPX', 'MYR', true)",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency) VALUES ('WM000001', 'merchant', 'M000001', 'MYR')",
		"INSERT INTO entries (tx_id, wallet_id, amount_minor, balance_after) SELECT 'TX0000000000', wallet_id, balance_minor, balance_minor FROM wallets WHERE false",
	} {
		if _, err := pool.Exec(ctx, stmt); err != nil {
			t.Fatal(err)
		}
	}
	store := &Store{Pool: pool}
	api := &API{Store: store, Logger: platform.Logger("ledger-test")}
	server := httptest.NewServer(api.Routes(tokens))
	t.Cleanup(server.Close)
	return &harness{t: t, server: server, store: store}
}

func (h *harness) call(method, path, token string, body any) (int, map[string]any) {
	h.t.Helper()
	var reader io.Reader
	if body != nil {
		raw, _ := json.Marshal(body)
		reader = bytes.NewReader(raw)
	}
	req, _ := http.NewRequest(method, h.server.URL+path, reader)
	req.Header.Set("Authorization", "Bearer "+token)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		h.t.Fatal(err)
	}
	defer resp.Body.Close()
	out := map[string]any{}
	_ = json.NewDecoder(resp.Body).Decode(&out)
	return resp.StatusCode, out
}

func transfer(from, to, amount, key string) map[string]any {
	return map[string]any{"type": "P2P_TRANSFER", "debit_wallet": from, "credit_wallet": to, "amount": amount, "currency": "MYR",
		"method": "WALLET", "idempotency_key": key, "context": map[string]any{"device_id": "dev-1", "ip": "192.0.2.10"}}
}

func (h *harness) balance(wallet string) string {
	_, body := h.call("GET", "/v1/wallets/"+wallet, "wallet-token", nil)
	return body["balance"].(string)
}

func TestTransferMovesMoneyWithDoubleEntry(t *testing.T) {
	h := setup(t)
	status, tx := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000001", "W0000002", "25.50", "k1"))
	if status != http.StatusCreated || tx["status"] != "SUCCESS" {
		t.Fatalf("got %d %v", status, tx)
	}
	if tx["debit_balance_after"] != "74.50" || tx["credit_balance_after"] != "30.50" {
		t.Fatalf("balances after: %v", tx)
	}
	if h.balance("W0000001") != "74.50" || h.balance("W0000002") != "30.50" {
		t.Fatal("wallet balances not updated")
	}
	var entries int
	h.store.Pool.QueryRow(context.Background(), "SELECT count(*) FROM entries WHERE tx_id = $1", tx["tx_id"]).Scan(&entries)
	if entries != 2 {
		t.Fatalf("expected two entries, got %d", entries)
	}
	if tx["context"].(map[string]any)["ip"] != "192.0.2.10" {
		t.Fatal("context not stored")
	}
}

func TestInsufficientFundsIsRecordedAsFailed(t *testing.T) {
	h := setup(t)
	_, tx := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000002", "W0000001", "6.00", "k1"))
	if tx["status"] != "FAILED" || tx["failure_reason"] != "INSUFFICIENT_FUNDS" {
		t.Fatalf("got %v", tx)
	}
	if h.balance("W0000002") != "5.00" {
		t.Fatal("balance changed on a failed transaction")
	}
}

func TestIdempotencyKeyReturnsTheOriginalTransaction(t *testing.T) {
	h := setup(t)
	_, first := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000001", "W0000002", "10.00", "same"))
	status, second := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000001", "W0000002", "10.00", "same"))
	if status != http.StatusOK || second["tx_id"] != first["tx_id"] || h.balance("W0000001") != "90.00" {
		t.Fatalf("replay created a second transaction: %v %v", first, second)
	}
}

func TestCallersMayOnlyPostTheirOwnTransactionTypes(t *testing.T) {
	h := setup(t)
	if status, _ := h.call("POST", "/v1/transactions", "promo-token", transfer("W0000001", "W0000002", "1.00", "p")); status != http.StatusForbidden {
		t.Fatalf("promotions posted a transfer: %d", status)
	}
	if status, _ := h.call("GET", "/v1/wallets/W0000001", "nope", nil); status != http.StatusUnauthorized {
		t.Fatalf("unknown token accepted: %d", status)
	}
	if status, _ := h.call("POST", "/v1/transactions", "support-token", transfer("W0000001", "W0000002", "1.00", "s")); status != http.StatusForbidden {
		t.Fatalf("support-tools posted a transfer: %d", status)
	}
	refund := transfer("W0000002", "W0000001", "1.00", "support-refund")
	refund["type"] = "REFUND"
	if status, _ := h.call("POST", "/v1/transactions", "support-token", refund); status != http.StatusForbidden {
		t.Fatalf("support-tools posted a refund itself: %d", status)
	}
	if status, _ := h.call("GET", "/v1/wallets/W0000001", "support-token", nil); status != http.StatusOK {
		t.Fatalf("support-tools could not read a wallet: %d", status)
	}
}

func TestKYCLimits(t *testing.T) {
	h := setup(t)
	h.store.Pool.Exec(context.Background(), "UPDATE wallets SET balance_minor = 400000 WHERE wallet_id = 'W0000002'")
	_, tx := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000002", "W0000001", "1000.01", "big"))
	if tx["failure_reason"] != "LIMIT_EXCEEDED" {
		t.Fatalf("per-transaction limit not applied: %v", tx)
	}
	_, ok := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000002", "W0000001", "1000.00", "a"))
	_, ok2 := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000002", "W0000001", "500.00", "b"))
	_, over := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000002", "W0000001", "0.01", "c"))
	if ok["status"] != "SUCCESS" || ok2["status"] != "SUCCESS" || over["failure_reason"] != "LIMIT_EXCEEDED" {
		t.Fatalf("daily limit not applied: %v %v %v", ok, ok2, over)
	}
	topup := map[string]any{"type": "TOPUP", "debit_wallet": "SYS-FUNDING-FPX-MYR", "credit_wallet": "W0000002", "amount": "5000.00",
		"currency": "MYR", "method": "FPX"}
	_, capped := h.call("POST", "/v1/transactions", "wallet-token", topup)
	if capped["failure_reason"] != "BALANCE_LIMIT" {
		t.Fatalf("balance cap not applied: %v", capped)
	}
}

func TestInvalidRequests(t *testing.T) {
	h := setup(t)
	cases := []map[string]any{
		{"type": "P2P_TRANSFER", "debit_wallet": "W0000001", "credit_wallet": "W0000003", "amount": "1.00", "currency": "MYR", "method": "WALLET"},
		{"type": "P2P_TRANSFER", "debit_wallet": "W0000001", "credit_wallet": "W0000001", "amount": "1.00", "currency": "MYR", "method": "WALLET"},
		{"type": "P2P_TRANSFER", "debit_wallet": "W0000001", "credit_wallet": "W9999999", "amount": "1.00", "currency": "MYR", "method": "WALLET"},
		{"type": "P2P_TRANSFER", "debit_wallet": "W0000001", "credit_wallet": "W0000002", "amount": "-1.00", "currency": "MYR", "method": "WALLET"},
		{"type": "P2P_TRANSFER", "debit_wallet": "W0000001", "credit_wallet": "W0000002", "amount": "1.005", "currency": "MYR", "method": "WALLET"},
	}
	for i, body := range cases {
		if status, out := h.call("POST", "/v1/transactions", "wallet-token", body); status != http.StatusUnprocessableEntity {
			t.Fatalf("case %d accepted: %d %v", i, status, out)
		}
	}
}

func TestListIsScopedAndPaginated(t *testing.T) {
	h := setup(t)
	for i := 0; i < 5; i++ {
		h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000001", "W0000002", "1.00", fmt.Sprintf("k%d", i)))
	}
	_, page := h.call("GET", "/v1/wallets/W0000002/transactions?limit=3", "wallet-token", nil)
	items := page["transactions"].([]any)
	if len(items) != 3 || page["next_before"] == nil {
		t.Fatalf("first page: %v", page)
	}
	_, rest := h.call("GET", "/v1/wallets/W0000002/transactions?limit=3&before="+page["next_before"].(string), "wallet-token", nil)
	if len(rest["transactions"].([]any)) != 2 {
		t.Fatalf("second page: %v", rest)
	}
	_, other := h.call("GET", "/v1/wallets/W0000003/transactions", "wallet-token", nil)
	if len(other["transactions"].([]any)) != 0 {
		t.Fatal("unrelated wallet sees transactions")
	}
}

func TestConcurrentDebitsNeverOverdraw(t *testing.T) {
	h := setup(t)
	var wg sync.WaitGroup
	results := make(chan string, 20)
	for i := 0; i < 20; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			_, tx := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000001", "W0000002", "10.00", fmt.Sprintf("c%d", i)))
			results <- fmt.Sprint(tx["status"])
		}(i)
	}
	wg.Wait()
	close(results)
	succeeded := 0
	for status := range results {
		if status == "SUCCESS" {
			succeeded++
		}
	}
	if succeeded != 10 || h.balance("W0000001") != "0.00" {
		t.Fatalf("succeeded %d, balance %s", succeeded, h.balance("W0000001"))
	}
	_, recon := h.call("GET", "/v1/reconciliation", "wallet-token", nil)
	if recon["wallets"].(float64) != 5 {
		t.Fatalf("reconciliation: %v", recon)
	}
}

func TestBackOfficeCanFreezeAWalletAndFrozenWalletsCannotPay(t *testing.T) {
	h := setup(t)
	if status, _ := h.call("PUT", "/v1/wallets/W0000001/status", "wallet-token", map[string]string{"status": "FROZEN", "reason": "x", "actor": "a"}); status != http.StatusForbidden {
		t.Fatalf("wallet-api froze a wallet: %d", status)
	}
	if status, _ := h.call("PUT", "/v1/wallets/W0000001/status", "office-token", map[string]string{"status": "FROZEN", "actor": "a"}); status != http.StatusUnprocessableEntity {
		t.Fatalf("freeze without a reason accepted: %d", status)
	}
	status, wallet := h.call("PUT", "/v1/wallets/W0000001/status", "office-token", map[string]string{"status": "FROZEN", "reason": "suspected takeover", "actor": "fraud.analyst"})
	if status != http.StatusOK || wallet["status"] != "FROZEN" {
		t.Fatalf("freeze: %d %v", status, wallet)
	}
	if status, out := h.call("POST", "/v1/transactions", "wallet-token", transfer("W0000001", "W0000002", "1.00", "frozen")); status != http.StatusUnprocessableEntity || out["error"] != "WALLET_INACTIVE" {
		t.Fatalf("frozen wallet paid: %d %v", status, out)
	}
	if status, _ := h.call("PUT", "/v1/wallets/SYS-FUNDING-FPX-MYR/status", "office-token", map[string]string{"status": "FROZEN", "reason": "x", "actor": "a"}); status != http.StatusNotFound {
		t.Fatalf("system wallet status changed: %d", status)
	}
}
