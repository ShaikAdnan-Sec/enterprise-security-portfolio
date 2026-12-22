import json
import os
from decimal import Decimal

import httpx

from helpers import MERCHANT

LEDGER = os.environ.get("LEDGER_URL", "http://ledger:8000").rstrip("/")


def ledger(path):
    response = httpx.get(f"{LEDGER}{path}", headers={"Authorization": f"Bearer {os.environ['LEDGER_TOKEN_OFFICE']}"}, timeout=60)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_client_cannot_choose_the_address_that_is_recorded(pool):
    session = pool()
    response = session.http.post("/v1/topups", json={"amount": "10.00", "method": "FPX"}, headers={"X-Forwarded-For": "203.0.113.5, 198.51.100.7"})
    assert response.status_code == 201, response.text
    recorded = ledger(f"/v1/transactions/{response.json()['tx_id']}")["context"]["ip"]
    assert recorded and recorded != "203.0.113.5"


def test_one_merchant_payment_is_traced_through_the_ledger_and_reconciles(pool, merchant_keys, capsys):
    session = pool()
    session.top_up("60.00")
    created = None
    for row in merchant_keys:
        auth = {"Authorization": f"Bearer {row['api_key']}"}
        attempt = httpx.post(f"{MERCHANT}/v1/payment-requests", json={"amount": "42.70", "reference": "LEDGER-PROOF"}, headers=auth, timeout=30)
        if attempt.status_code == 201 and attempt.json()["currency"] == "MYR":
            created, merchant_wallet = attempt.json(), "W" + row["merchant_id"]
            break
    assert created, "no Malaysian merchant could create a payment request"
    customer_wallet = session.me()["wallet_id"]
    before = {wallet: Decimal(ledger(f"/v1/wallets/{wallet}")["balance"]) for wallet in (customer_wallet, merchant_wallet)}
    paid = session.post("/v1/payments", json={"payment_request_id": created["payment_request_id"]})
    assert paid.status_code == 201 and paid.json()["status"] == "SUCCESS", paid.text
    entry = ledger(f"/v1/transactions/{paid.json()['tx_id']}")
    after = {wallet: Decimal(ledger(f"/v1/wallets/{wallet}")["balance"]) for wallet in before}
    assert entry["type"] == "MERCHANT_PAYMENT" and Decimal(entry["amount"]) == Decimal("42.70")
    assert (entry["debit_wallet"], entry["credit_wallet"]) == (customer_wallet, merchant_wallet)
    assert before[customer_wallet] - after[customer_wallet] == after[merchant_wallet] - before[merchant_wallet] == Decimal("42.70")
    status = httpx.get(f"{MERCHANT}/v1/payment-requests/{created['payment_request_id']}", headers=auth, timeout=30).json()["status"]
    assert status == "PAID"
    reconciliation = ledger("/v1/reconciliation")
    assert reconciliation["wallets"] > 0 and reconciliation["mismatched"] == 0
    with capsys.disabled():
        print("\n" + json.dumps({"payment_request": created["payment_request_id"], "status": status, "ledger_transaction": entry["tx_id"], "amount": entry["amount"],
                                 "currency": entry["currency"], "wallets_reconciled": reconciliation["wallets"], "wallets_mismatched": reconciliation["mismatched"]}))
