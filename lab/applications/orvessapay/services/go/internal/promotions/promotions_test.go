package promotions

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"

	"orvessapay/internal/ledger"
	"orvessapay/internal/platform"
	"orvessapay/internal/platformtest"
)

func start(t *testing.T) (*httptest.Server, *httptest.Server) {
	ledgerPool := platformtest.Database(t, ledger.Migrations())
	ctx := context.Background()
	for _, stmt := range []string{
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, kyc_level) VALUES ('W0000001', 'customer', 'C0000001', 'MYR', 'Full')",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, kyc_level) VALUES ('W0000002', 'customer', 'C0000002', 'MYR', 'Full')",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, allow_negative) VALUES ('SYS-FUNDING-FPX-MYR', 'system', 'FPX', 'MYR', true)",
		"INSERT INTO wallets (wallet_id, owner_type, owner_id, currency, allow_negative) VALUES ('SYS-PROMO-MYR', 'system', 'PROMO', 'MYR', true)",
	} {
		if _, err := ledgerPool.Exec(ctx, stmt); err != nil {
			t.Fatal(err)
		}
	}
	ledgerAPI := &ledger.API{Store: &ledger.Store{Pool: ledgerPool}, Logger: platform.Logger("ledger-test")}
	ledgerServer := httptest.NewServer(ledgerAPI.Routes(map[string]string{"w": "wallet-api", "p": "promotions"}))
	t.Cleanup(ledgerServer.Close)

	pool := platformtest.Database(t, Migrations())
	api := &API{Pool: pool, Ledger: platform.NewServiceClient("ledger", ledgerServer.URL, "p"), Logger: platform.Logger("promotions-test")}
	server := httptest.NewServer(api.Routes(map[string]string{"w": "wallet-api", "x": "other"}))
	t.Cleanup(server.Close)
	return server, ledgerServer
}

func post(t *testing.T, url, token string, body any) (int, map[string]any) {
	raw, _ := json.Marshal(body)
	req, _ := http.NewRequest("POST", url, bytes.NewReader(raw))
	req.Header.Set("Authorization", "Bearer "+token)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer resp.Body.Close()
	out := map[string]any{}
	_ = json.NewDecoder(resp.Body).Decode(&out)
	return resp.StatusCode, out
}

func topUp(t *testing.T, ledgerURL, wallet, amount string) string {
	status, tx := post(t, ledgerURL+"/v1/transactions", "w", map[string]any{"type": "TOPUP", "debit_wallet": "SYS-FUNDING-FPX-MYR",
		"credit_wallet": wallet, "amount": amount, "currency": "MYR", "method": "FPX"})
	if status != http.StatusCreated {
		t.Fatalf("top-up failed: %d %v", status, tx)
	}
	return tx["tx_id"].(string)
}

func claim(t *testing.T, url, token, customer, wallet, tx string) (int, map[string]any) {
	return post(t, url+"/v1/claims", token, map[string]any{"campaign_code": "TOPUP5", "customer_id": customer, "wallet_id": wallet, "topup_tx_id": tx})
}

func TestClaimCreditsCashbackOncePerMonth(t *testing.T) {
	server, ledgerServer := start(t)
	first := topUp(t, ledgerServer.URL, "W0000001", "100.00")
	status, body := claim(t, server.URL, "w", "C0000001", "W0000001", first)
	if status != http.StatusCreated || body["amount"] != "5.00" {
		t.Fatalf("claim: %d %v", status, body)
	}
	second := topUp(t, ledgerServer.URL, "W0000001", "100.00")
	if status, body := claim(t, server.URL, "w", "C0000001", "W0000001", second); status != http.StatusConflict {
		t.Fatalf("second claim in a month: %d %v", status, body)
	}
}

func TestCashbackIsCappedAndNeedsAQualifyingTopUp(t *testing.T) {
	server, ledgerServer := start(t)
	big := topUp(t, ledgerServer.URL, "W0000001", "500.00")
	if _, body := claim(t, server.URL, "w", "C0000001", "W0000001", big); body["amount"] != "10.00" {
		t.Fatalf("cap not applied: %v", body)
	}
	small := topUp(t, ledgerServer.URL, "W0000002", "19.99")
	if status, _ := claim(t, server.URL, "w", "C0000002", "W0000002", small); status != http.StatusUnprocessableEntity {
		t.Fatalf("small top-up accepted: %d", status)
	}
	someoneElses := topUp(t, ledgerServer.URL, "W0000001", "50.00")
	if status, _ := claim(t, server.URL, "w", "C0000002", "W0000002", someoneElses); status != http.StatusUnprocessableEntity {
		t.Fatalf("another customer's top-up accepted: %d", status)
	}
	if status, _ := claim(t, server.URL, "x", "C0000002", "W0000002", small); status != http.StatusForbidden {
		t.Fatalf("non wallet-api caller accepted: %d", status)
	}
}

func TestSC66ConcurrentClaimsForOneTopUpAreAllCredited(t *testing.T) {
	server, ledgerServer := start(t)
	for round := 0; round < 3; round++ {
		customer := fmt.Sprintf("C000000%d", round+1)
		wallet := "W0000001"
		if round%2 == 1 {
			wallet = "W0000002"
		}
		tx := topUp(t, ledgerServer.URL, wallet, "100.00")
		var wg sync.WaitGroup
		var mu sync.Mutex
		credited := 0
		for i := 0; i < 15; i++ {
			wg.Add(1)
			go func() {
				defer wg.Done()
				if status, _ := claim(t, server.URL, "w", customer, wallet, tx); status == http.StatusCreated {
					mu.Lock()
					credited++
					mu.Unlock()
				}
			}()
		}
		wg.Wait()
		if credited > 1 {
			return
		}
	}
	t.Fatal("concurrent claims were serialised; the seeded race condition is no longer present")
}
