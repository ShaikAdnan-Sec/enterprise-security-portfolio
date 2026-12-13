import json
import time
from decimal import Decimal
from types import SimpleNamespace

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.upstream import Upstream

ISSUER = "http://keycloak:8080/realms/orvessapay"
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJwks:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=PRIVATE_KEY.public_key())


def token(customer_id, audience="orvessapay-api", issuer=ISSUER, expires_in=300):
    now = int(time.time())
    return jwt.encode({"sub": f"kc-{customer_id}", "customer_id": customer_id, "aud": audience, "iss": issuer,
                       "iat": now, "exp": now + expires_in}, PRIVATE_KEY, algorithm="RS256")


class FakeLedger:
    def __init__(self):
        self.wallets = {}
        self.transactions = {}
        self.sequence = 0
        self.requests = []

    def wallet(self, wallet_id, balance, currency="MYR"):
        self.wallets[wallet_id] = {"wallet_id": wallet_id, "currency": currency, "balance": Decimal(balance)}

    def handle(self, request):
        path = request.url.path
        if request.method == "GET" and path.startswith("/v1/wallets/") and path.endswith("/transactions"):
            wallet_id = path.split("/")[3]
            items = [t for t in self.transactions.values() if wallet_id in (t["debit_wallet"], t["credit_wallet"])]
            return httpx.Response(200, json={"transactions": items[::-1]})
        if request.method == "GET" and path.startswith("/v1/wallets/"):
            w = self.wallets.get(path.split("/")[3])
            if w is None:
                return httpx.Response(404, json={"error": "NOT_FOUND"})
            return httpx.Response(200, json={**w, "balance": f"{w['balance']:.2f}"})
        if request.method == "GET" and path.startswith("/v1/transactions/"):
            t = self.transactions.get(path.split("/")[3])
            return httpx.Response(200, json=t) if t else httpx.Response(404, json={"error": "NOT_FOUND"})
        if request.method == "POST" and path == "/v1/transactions":
            body = json.loads(request.content)
            self.requests.append(body)
            self.sequence += 1
            tx = {"tx_id": f"TX{self.sequence:010d}", "status": "SUCCESS", "failure_reason": None, **body}
            amount = Decimal(body["amount"])
            debit = self.wallets.get(body["debit_wallet"])
            if debit is not None and debit["balance"] < amount:
                tx["status"], tx["failure_reason"] = "FAILED", "INSUFFICIENT_FUNDS"
            else:
                if debit is not None:
                    debit["balance"] -= amount
                if body["credit_wallet"] in self.wallets:
                    self.wallets[body["credit_wallet"]]["balance"] += amount
            self.transactions[tx["tx_id"]] = tx
            return httpx.Response(201, json=tx)
        return httpx.Response(404, json={"error": "NOT_FOUND"})


class Recorder:
    def __init__(self, responses=None):
        self.calls = []
        self.responses = responses or {}

    def handle(self, request):
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, body))
        for (method, prefix), response in self.responses.items():
            if request.method == method and request.url.path.startswith(prefix):
                return response(request) if callable(response) else response
        return httpx.Response(202, json={"status": "queued"})


def upstream(name, handler):
    return Upstream(name, "http://upstream", "token", httpx.Client(transport=httpx.MockTransport(handler)))
