import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth import TokenVerifier
from app.main import create_app

from .fakes import ISSUER, FakeJwks, FakeLedger, Recorder, token, upstream

ALICE = ("C0000001", "Aisyah binti Rahman", "+60011110001", "W0000001", "MYR")
BEN = ("C0000002", "Benjamin Tan", "+60011110002", "W0000002", "MYR")
SITI = ("C0000003", "Siti Lim", "+6500000003", "W0000003", "SGD")


def seed(pool):
    with pool.connection() as conn:
        for cid, name, phone, wallet, currency in (ALICE, BEN, SITI):
            country = "SG" if currency == "SGD" else "MY"
            conn.execute(
                """INSERT INTO customers (customer_id, full_name, country, national_id, phone, signup_date, kyc_level, wallet_id, currency)
                   VALUES (%s, %s, %s, %s, %s, '2024-01-01', 'Full', %s, %s)""",
                (cid, name, country, f"900101-00-{cid[-4:]}", phone, wallet, currency))
        conn.execute("INSERT INTO cards (card_id, customer_id, token, bin, last4, expiry) VALUES ('K0000001', 'C0000001', 'tok_a', '411111', '1111', '12/29')")
        conn.execute("INSERT INTO cards (card_id, customer_id, token, bin, last4, expiry) VALUES ('K0000002', 'C0000002', 'tok_b', '411111', '2222', '12/29')")


@pytest.fixture
def stack(pool):
    seed(pool)
    ledger = FakeLedger()
    ledger.wallet("W0000001", "100.00")
    ledger.wallet("W0000002", "5.00")
    ledger.wallet("W0000003", "50.00", "SGD")
    promotions = Recorder({("POST", "/v1/claims"): httpx.Response(201, json={"claim_id": "PC1", "status": "CREDITED"})})
    merchants = Recorder({
        ("GET", "/internal/payment-requests/PR-OPEN"): httpx.Response(200, json={
            "payment_request_id": "PR-OPEN", "merchant_id": "M000001", "merchant_name": "Kedai Makan Kasih Jaya",
            "wallet_id": "WM000001", "amount": "12.50", "currency": "MYR", "reference": "INV-1", "status": "PENDING",
            "type": "MERCHANT_PAYMENT"}),
        ("POST", "/internal/payment-requests/PR-OPEN/claim"): httpx.Response(200, json={"status": "PROCESSING"}),
        ("GET", "/internal/payment-requests/PR-BROKE"): httpx.Response(200, json={
            "payment_request_id": "PR-BROKE", "merchant_id": "M000001", "merchant_name": "Kedai", "wallet_id": "WM000001",
            "amount": "500.00", "currency": "MYR", "reference": "INV-2", "status": "PENDING", "type": "MERCHANT_PAYMENT"}),
        ("POST", "/internal/payment-requests/PR-BROKE/claim"): httpx.Response(200, json={"status": "PROCESSING"}),
        ("GET", "/internal/payment-requests/PR-PAID"): httpx.Response(200, json={
            "payment_request_id": "PR-PAID", "merchant_id": "M000001", "merchant_name": "Kedai", "wallet_id": "WM000001",
            "amount": "1.00", "currency": "MYR", "reference": "INV-0", "status": "PAID", "type": "MERCHANT_PAYMENT"}),
        ("GET", "/internal/payment-requests/"): httpx.Response(404, json={"error": "NOT_FOUND"}),
    })
    notifications = Recorder()
    operator = Recorder({("GET", "/v1/lookup/"): httpx.Response(200, json={"line_type": "mobile", "sim_changed_at": None})})
    app = create_app(pool=pool, verifier=TokenVerifier(None, ISSUER, "orvessapay-api", jwks_client=FakeJwks()),
                     ledger=upstream("ledger", ledger.handle), promotions=upstream("promotions", promotions.handle),
                     merchants=upstream("merchant-api", merchants.handle), notifications=upstream("notifications", notifications.handle),
                     tokens={"office-token": "back-office", "assistant-token": "support-assistant"},
                     operator=upstream("operator lookup", operator.handle))
    with TestClient(app) as client:
        client.operator = operator
        yield client, ledger, promotions, merchants, notifications


def auth(customer_id):
    return {"Authorization": f"Bearer {token(customer_id)}", "X-Device-Id": "dev-1", "X-Forwarded-For": "192.0.2.44"}


def test_profile_comes_from_the_token_holder(stack):
    client, *_ = stack
    response = client.get("/v1/me", headers=auth("C0000001"))
    assert response.status_code == 200
    assert response.json()["wallet_id"] == "W0000001"
    assert "national_id" not in response.json()


@pytest.mark.parametrize("bad", [
    token("C0000001", audience="other"),
    token("C0000001", issuer="http://evil/realms/orvessapay"),
    token("C0000001", expires_in=-10),
    "not-a-token",
])
def test_invalid_tokens_are_refused(stack, bad):
    client, *_ = stack
    assert client.get("/v1/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401


def test_transfer_moves_money_and_tells_the_recipient(stack):
    client, ledger, _, _, notifications = stack
    response = client.post("/v1/transfers", json={"to_phone": "+60011110002", "amount": "25.00", "note": "lunch"}, headers=auth("C0000001"))
    assert response.status_code == 201
    assert response.json()["status"] == "SUCCESS"
    assert ledger.wallets["W0000002"]["balance"] == 30
    sent = ledger.requests[0]
    assert sent["context"]["ip"] == "192.0.2.44"
    assert sent["idempotency_key"].startswith("C0000001:")
    assert notifications.calls[0][2]["customer_id"] == "C0000002"


def test_transfer_without_funds_is_recorded_as_failed(stack):
    client, ledger, *_ = stack
    response = client.post("/v1/transfers", json={"to_phone": "+60011110001", "amount": "6.00"}, headers=auth("C0000002"))
    assert response.json()["failure_reason"] == "INSUFFICIENT_FUNDS"


@pytest.mark.parametrize("payload,status", [
    ({"to_phone": "+60011110001", "amount": "1.00"}, 422),
    ({"to_phone": "+60099999999", "amount": "1.00"}, 404),
    ({"to_phone": "+6500000003", "amount": "1.00"}, 422),
    ({"to_phone": "+60011110002", "amount": "0"}, 422),
    ({"to_phone": "+60011110002", "amount": "1.001"}, 422),
])
def test_transfer_validation(stack, payload, status):
    client, *_ = stack
    assert client.post("/v1/transfers", json=payload, headers=auth("C0000001")).status_code == status


def test_card_top_up_needs_a_card_the_customer_owns(stack):
    client, ledger, *_ = stack
    assert client.post("/v1/topups", json={"amount": "20.00", "method": "CARD", "card_id": "K0000002"}, headers=auth("C0000001")).status_code == 422
    ok = client.post("/v1/topups", json={"amount": "20.00", "method": "CARD", "card_id": "K0000001"}, headers=auth("C0000001"))
    assert ok.status_code == 201
    assert ledger.requests[-1]["debit_wallet"] == "SYS-FUNDING-CARD-MYR"
    assert client.post("/v1/topups", json={"amount": "20.00", "method": "PAYNOW"}, headers=auth("C0000001")).status_code == 422


def test_transaction_list_is_limited_to_the_customers_wallet(stack):
    client, *_ = stack
    client.post("/v1/transfers", json={"to_phone": "+60011110002", "amount": "1.00"}, headers=auth("C0000001"))
    client.post("/v1/topups", json={"amount": "5.00", "method": "PAYNOW"}, headers=auth("C0000003"))
    listed = client.get("/v1/transactions", headers=auth("C0000003")).json()["transactions"]
    assert {t["credit_wallet"] for t in listed} == {"W0000003"}


def test_sc34_transaction_detail_returns_another_customers_record(stack):
    client, *_ = stack
    alice_tx = client.post("/v1/topups", json={"amount": "5.00", "method": "FPX"}, headers=auth("C0000001")).json()["tx_id"]
    response = client.get(f"/v1/transactions/{alice_tx}", headers=auth("C0000002"))
    assert response.status_code == 200
    assert response.json()["credit_wallet"] == "W0000001"


def test_merchant_payment_claims_pays_and_marks_the_request_paid(stack):
    client, ledger, _, merchants, _ = stack
    response = client.post("/v1/payments", json={"payment_request_id": "PR-OPEN"}, headers=auth("C0000001"))
    assert response.status_code == 201
    assert ledger.requests[-1]["credit_wallet"] == "WM000001"
    calls = [(m, p) for m, p, _ in merchants.calls]
    assert calls.index(("POST", "/internal/payment-requests/PR-OPEN/claim")) < calls.index(("POST", "/internal/payment-requests/PR-OPEN/paid"))
    paid = [b for m, p, b in merchants.calls if p.endswith("/paid")][0]
    assert paid["customer_wallet"] == "W0000001"
    assert client.post("/v1/payments", json={"payment_request_id": "PR-PAID"}, headers=auth("C0000001")).status_code == 409
    assert client.post("/v1/payments", json={"payment_request_id": "PR-NONE"}, headers=auth("C0000001")).status_code == 404


def test_failed_payment_releases_the_request(stack):
    client, ledger, _, merchants, _ = stack
    response = client.post("/v1/payments", json={"payment_request_id": "PR-BROKE"}, headers=auth("C0000002"))
    assert response.json()["failure_reason"] == "INSUFFICIENT_FUNDS"
    assert ("POST", "/internal/payment-requests/PR-BROKE/release") in [(m, p) for m, p, _ in merchants.calls]


def test_claims_are_made_for_the_token_holder(stack):
    client, _, promotions, *_ = stack
    response = client.post("/v1/promotions/TOPUP5/claims", json={"topup_tx_id": "TX0000000009"}, headers=auth("C0000002"))
    assert response.status_code == 201
    assert promotions.calls[-1][2] == {"campaign_code": "TOPUP5", "customer_id": "C0000002", "wallet_id": "W0000002",
                                       "topup_tx_id": "TX0000000009"}


def test_withdrawal_goes_to_the_bank_settlement_wallet_with_a_masked_account(stack):
    client, ledger, *_ = stack
    response = client.post("/v1/withdrawals", json={"amount": "40.00", "bank_account": "5123456789012"}, headers=auth("C0000001"))
    assert response.status_code == 201
    sent = ledger.requests[-1]
    assert sent["credit_wallet"] == "SYS-BANK-MYR"
    assert sent["reference"] == "BANK-9012"
    assert "5123456789012" not in str(sent)


OFFICE = {"Authorization": "Bearer office-token"}


def test_support_ticket_round_trip_between_customer_and_staff(stack):
    client, *_ = stack
    opened = client.post("/v1/support/tickets", json={"subject": "Top-up missing", "message": "My RM50 top-up has not arrived"}, headers=auth("C0000001"))
    assert opened.status_code == 201
    ticket_id = opened.json()["ticket_id"]
    queue = client.get("/internal/tickets", headers=OFFICE).json()["tickets"]
    assert queue[0]["ticket_id"] == ticket_id and queue[0]["customer_name"] == "Aisyah binti Rahman"
    replied = client.post(f"/internal/tickets/{ticket_id}/replies", json={"body": "Credited now", "author": "agent.siti"}, headers=OFFICE)
    assert replied.json()["status"] == "ANSWERED"
    mine = client.get(f"/v1/support/tickets/{ticket_id}", headers=auth("C0000001")).json()
    assert [m["author_type"] for m in mine["messages"]] == ["customer", "staff"]
    assert client.get(f"/v1/support/tickets/{ticket_id}", headers=auth("C0000002")).status_code == 404


def test_ticket_text_is_stored_exactly_as_the_customer_wrote_it(stack):
    client, *_ = stack
    text = '<img src=x onerror="alert(document.domain)"> please help'
    ticket_id = client.post("/v1/support/tickets", json={"subject": "Card declined", "message": text}, headers=auth("C0000002")).json()["ticket_id"]
    assert client.get(f"/internal/tickets/{ticket_id}", headers=OFFICE).json()["messages"][0]["body"] == text


def test_staff_lookups_need_the_service_token(stack):
    client, *_ = stack
    assert client.get("/internal/customers", params={"q": "C0000001"}).status_code == 401
    found = client.get("/internal/customers", params={"q": "+600111100"}, headers=OFFICE).json()["customers"]
    assert {c["customer_id"] for c in found} == {"C0000001", "C0000002"}
    profile = client.get("/internal/customers/C0000001", headers=OFFICE).json()
    assert profile["national_id"].startswith("900101") and profile["cards"][0]["last4"] == "1111"
    assert client.get("/internal/customers/C9999999", headers=OFFICE).status_code == 404


def test_the_assistants_key_reads_tickets_and_nothing_else(stack):
    client, *_ = stack
    assistant = {"Authorization": "Bearer assistant-token"}
    ticket_id = client.post("/v1/support/tickets", json={"subject": "Top-up missing", "message": "Still waiting"}, headers=auth("C0000002")).json()["ticket_id"]
    assert client.get("/internal/tickets", params={"status": "ALL"}, headers=assistant).json()["tickets"][0]["customer_name"] == "Benjamin Tan"
    assert client.get(f"/internal/tickets/{ticket_id}", headers=assistant).status_code == 200
    assert client.get("/internal/customers", params={"q": "+600111100"}, headers=assistant).status_code == 403
    assert client.get("/internal/customers/C0000001", headers=assistant).status_code == 403
    assert client.post(f"/internal/tickets/{ticket_id}/replies", json={"body": "x", "author": "bot"}, headers=assistant).status_code == 403

def test_a_recipient_is_shown_by_given_name_and_family_initial_after_the_operator_confirms_a_mobile_line(stack, pool, caplog):
    client, *_ = stack
    with pool.connection() as conn:
        conn.execute("UPDATE customers SET given_name = 'Wei Ming', family_name = 'Tan' WHERE customer_id = 'C0000002'")
    caplog.set_level("INFO")
    ben = client.get("/v1/recipients", params={"phone": "+60011110002"}, headers=auth("C0000001"))
    assert ben.json() == {"phone": "+60011110002", "name": "Wei Ming T.", "mobile": True}
    assert ("GET", "/v1/lookup/+60011110002", None) in client.operator.calls
    looked_up = [r for r in caplog.records if r.getMessage() == "recipient_looked_up"]
    assert looked_up and looked_up[-1].fields == {"customer_id": "C0000001", "recipient_id": "C0000002", "mobile_line": True}


def test_without_stored_names_the_first_word_of_the_full_name_is_shown(stack):
    client, *_ = stack
    assert client.get("/v1/recipients", params={"phone": "+60011110001"}, headers=auth("C0000002")).json()["name"] == "Aisyah"


def test_a_recipient_is_still_shown_when_the_operator_cannot_answer(stack):
    client, *_ = stack
    client.operator.responses = {("GET", "/v1/lookup/"): httpx.Response(503, json={})}
    found = client.get("/v1/recipients", params={"phone": "+60011110001"}, headers=auth("C0000002"))
    assert found.status_code == 200 and found.json()["mobile"] is None


def test_a_recipient_lookup_needs_another_customers_number_in_the_same_currency(stack):
    client, *_ = stack
    assert client.get("/v1/recipients", params={"phone": "+60011110001"}, headers=auth("C0000001")).status_code == 404
    assert client.get("/v1/recipients", params={"phone": "+60099999999"}, headers=auth("C0000001")).status_code == 404
    assert client.get("/v1/recipients", params={"phone": "+6500000003"}, headers=auth("C0000001")).status_code == 422
    assert client.get("/v1/recipients", params={"phone": "0123"}, headers=auth("C0000001")).status_code == 422
    assert client.get("/v1/recipients", params={"phone": "+60011110002"}).status_code == 401
