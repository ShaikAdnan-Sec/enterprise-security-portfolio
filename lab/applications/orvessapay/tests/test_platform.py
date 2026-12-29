import hashlib
import hmac
import json
import os
import queue
import threading
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx

from helpers import API, KYC, MERCHANT, headers, inbox, wait_for_code, wait_until_named


def test_login_issues_tokens_only_after_the_sms_code(credentials):
    customer = credentials[0]
    seen = len(inbox(customer.sim))
    started = httpx.post(f"{API}/v1/auth/login", json={"username": customer.username, "password": customer.password}, headers=headers())
    assert started.status_code == 200
    assert "access_token" not in started.json()
    code = wait_for_code(customer.sim, seen)
    wrong = "000000" if code != "000000" else "111111"
    assert httpx.post(f"{API}/v1/auth/login/verify", json={"challenge_id": started.json()["challenge_id"], "code": wrong}).status_code == 400
    verified = httpx.post(f"{API}/v1/auth/login/verify", json={"challenge_id": started.json()["challenge_id"], "code": code})
    assert verified.status_code == 200
    me = httpx.get(f"{API}/v1/me", headers={"Authorization": f"Bearer {verified.json()['access_token']}"})
    assert me.json()["customer_id"] == customer.customer_id


def test_wrong_password_and_missing_token_are_refused(credentials):
    customer = credentials[1]
    assert httpx.post(f"{API}/v1/auth/login", json={"username": customer.username, "password": customer.password + "x"}).status_code == 401
    assert httpx.get(f"{API}/v1/me").status_code == 401
    assert httpx.get(f"{API}/v1/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_loaded_history_and_balance_are_served(pool):
    session = pool()
    history = session.get("/v1/transactions", params={"limit": 5}).json()["transactions"]
    wallet = session.get("/v1/wallet").json()
    assert wallet["wallet_id"] == session.me()["wallet_id"]
    assert Decimal(wallet["balance"]) >= 0
    for tx in history:
        assert session.me()["wallet_id"] in (tx["debit_wallet"], tx["credit_wallet"])


def test_transfer_moves_money_between_customers(pool):
    sender, recipient = pool(), pool()
    sender.top_up("50.00")
    before = Decimal(recipient.balance())
    response = sender.post("/v1/transfers", json={"to_phone": recipient.customer.username, "amount": "12.30", "note": "e2e"})
    assert response.status_code == 201
    assert response.json()["status"] == "SUCCESS"
    assert Decimal(recipient.balance()) == before + Decimal("12.30")


def test_a_recipient_is_shown_by_name_and_initial_after_the_operator_confirms_the_line(pool):
    sender, recipient = pool(), pool()
    profile = recipient.me()
    found = sender.get("/v1/recipients", params={"phone": recipient.customer.username})
    assert found.status_code == 200, found.text
    assert found.json()["mobile"] is True
    shown = found.json()["name"]
    assert shown.split()[0] in profile["full_name"].split() and len(shown) <= len(profile["full_name"])
    assert sender.get("/v1/recipients", params={"phone": sender.customer.username}).status_code == 404


def test_cashback_is_credited_once_per_month(pool):
    for _ in range(30):
        session = pool()
        first = session.top_up("40.00")
        claimed = session.post("/v1/promotions/TOPUP5/claims", json={"topup_tx_id": first["tx_id"]})
        if claimed.status_code != 409:
            break
    assert claimed.status_code == 201, claimed.text
    assert claimed.json()["amount"] == "2.00"
    second = session.top_up("40.00")
    assert session.post("/v1/promotions/TOPUP5/claims", json={"topup_tx_id": second["tx_id"]}).status_code == 409


class Receiver(BaseHTTPRequestHandler):
    deliveries = queue.Queue()

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        Receiver.deliveries.put((self.headers["OrvessaPay-Signature"], body))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


def test_merchant_payment_signed_webhook_and_refund(pool, merchant_keys):
    server = HTTPServer(("0.0.0.0", 9000), Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        wait_until_named("tests")
        key, created = None, None
        for row in merchant_keys:
            attempt = httpx.post(f"{MERCHANT}/v1/payment-requests", json={"amount": "18.40", "reference": "E2E-1"},
                                 headers={"Authorization": f"Bearer {row['api_key']}"})
            if attempt.status_code == 201 and attempt.json()["currency"] == "MYR":
                key, created = row["api_key"], attempt.json()
                break
        assert created, "no Malaysian merchant could create a payment request"
        auth = {"Authorization": f"Bearer {key}"}
        hook = httpx.put(f"{MERCHANT}/v1/webhook", json={"url": "http://tests:9000/hook"}, headers=auth)
        assert hook.status_code == 200, hook.text
        session = pool()
        session.top_up("30.00")
        paid = session.post("/v1/payments", json={"payment_request_id": created["payment_request_id"]})
        assert paid.status_code == 201 and paid.json()["status"] == "SUCCESS", paid.text
        assert httpx.get(f"{MERCHANT}/v1/payment-requests/{created['payment_request_id']}", headers=auth).json()["status"] == "PAID"
        signature, body = Receiver.deliveries.get(timeout=20)
        stamp, digest = (part.split("=", 1)[1] for part in signature.split(","))
        expected = hmac.new(hook.json()["secret"].encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
        assert hmac.compare_digest(digest, expected)
        assert json.loads(body)["type"] == "payment_request.paid"
        assert session.post("/v1/payments", json={"payment_request_id": created["payment_request_id"]}).status_code == 409
        refund = httpx.post(f"{MERCHANT}/v1/payment-requests/{created['payment_request_id']}/refunds", json={"amount": "5.00"}, headers=auth)
        assert refund.status_code == 201 and refund.json()["status"] == "PARTIALLY_REFUNDED"
    finally:
        server.shutdown()


def test_kyc_documents_are_served_to_their_owner(pool):
    session = pool()
    documents = session.get("/v1/kyc/documents").json()["documents"]
    assert documents, "loaded customer has no KYC document"
    content = session.get(f"/v1/kyc/documents/{documents[0]['document_id']}/content")
    assert content.content.startswith(b"%PDF-")
    uploaded = session.post("/v1/kyc/documents", files={"file": ("selfie.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "image/png")},
                            data={"document_type": "Selfie"})
    assert uploaded.status_code == 201
    other = pool()
    assert other.get(f"/v1/kyc/documents/{documents[0]['document_id']}/content").status_code == 404


def test_compliance_export_runs_with_the_staff_token():
    response = httpx.post(f"{KYC}/internal/exports", headers={"Authorization": f"Bearer {os.environ['KYC_TOKEN_COMPLIANCE']}"}, timeout=120)
    assert response.status_code == 201
    assert response.json()["documents"] > 0


def test_internal_routes_are_not_published_through_the_gateway():
    assert httpx.get(f"{MERCHANT}/internal/payment-requests/PR0").status_code == 404
    assert httpx.get(f"{API}/internal/exports").status_code == 404
    assert httpx.get(f"{API}/healthz").status_code == 200
