import ipaddress
import os
import uuid
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field, condecimal

from . import db, logs
from .auth import TokenVerifier, bearer
from .internal import TICKET_FIELDS, parse_tokens, router
from .upstream import Upstream

Amount = condecimal(gt=Decimal("0"), max_digits=12, decimal_places=2)
CUSTOMER_FIELDS = ("customer_id", "full_name", "phone", "email", "country", "city", "kyc_level", "wallet_id", "currency",
                   "bnpl_eligible", "status")


class Transfer(BaseModel):
    to_phone: str = Field(pattern=r"^\+[0-9]{8,15}$")
    amount: Amount
    note: str = Field(default="", max_length=140)
    idempotency_key: str = Field(default_factory=lambda: str(uuid.uuid4()), max_length=64)


class TopUp(BaseModel):
    amount: Amount
    method: Literal["CARD", "FPX", "PAYNOW"]
    card_id: str | None = None
    idempotency_key: str = Field(default_factory=lambda: str(uuid.uuid4()), max_length=64)


class Withdrawal(BaseModel):
    amount: Amount
    bank_account: str = Field(pattern=r"^[0-9]{8,17}$")
    idempotency_key: str = Field(default_factory=lambda: str(uuid.uuid4()), max_length=64)


class Ticket(BaseModel):
    subject: str = Field(min_length=3, max_length=120)
    message: str = Field(min_length=1, max_length=1900)


class TicketMessage(BaseModel):
    message: str = Field(min_length=1, max_length=1900)


class Claim(BaseModel):
    topup_tx_id: str


class Payment(BaseModel):
    payment_request_id: str
    idempotency_key: str = Field(default_factory=lambda: str(uuid.uuid4()), max_length=64)


def client_context(request, device_id):
    forwarded = request.headers.get("x-forwarded-for")
    candidate = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "")
    try:
        ip = str(ipaddress.ip_address(candidate))
    except ValueError:
        ip = None
    return {"device_id": device_id, "ip": ip}


def money(value):
    return f"{Decimal(value):.2f}"


def display_name(given, family, full):
    given = (given or "").strip() or " ".join((full or "").split()[:1])
    family = (family or "").strip()
    if not given:
        return "OrvessaPay customer"
    return f"{given} {family[0]}." if family else given


def create_app(pool=None, verifier=None, ledger=None, promotions=None, merchants=None, notifications=None, tokens=None, operator=None):
    state = {}

    @asynccontextmanager
    async def lifespan(app):
        logs.configure()
        state["pool"] = pool or db.connect(db.database_url())
        db.migrate(state["pool"])
        state["verifier"] = verifier or TokenVerifier(os.environ["JWKS_URL"], os.environ["TOKEN_ISSUER"], os.environ.get("TOKEN_AUDIENCE", "orvessapay-api"))
        state["ledger"] = ledger or Upstream("ledger", os.environ["LEDGER_URL"], os.environ["LEDGER_TOKEN"])
        state["promotions"] = promotions or Upstream("promotions", os.environ["PROMOTIONS_URL"], os.environ["PROMOTIONS_TOKEN"])
        state["merchants"] = merchants or Upstream("merchant-api", os.environ["MERCHANT_API_URL"], os.environ["MERCHANT_API_TOKEN"])
        state["notifications"] = notifications or Upstream("notifications", os.environ["NOTIFICATIONS_URL"], os.environ["NOTIFICATIONS_TOKEN"])
        state["tokens"] = tokens if tokens is not None else parse_tokens(os.environ.get("SERVICE_TOKENS", ""))
        state["operator"] = operator or Upstream("operator lookup", os.environ["OPERATOR_LOOKUP_URL"], None,
                                                   headers={"X-Api-Key": os.environ["OPERATOR_LOOKUP_KEY"]})
        yield
        if pool is None:
            state["pool"].close()

    app = FastAPI(title="OrvessaPay wallet API", version="5.9.8", lifespan=lifespan)

    def customer_by(column, value):
        with state["pool"].connection() as conn:
            row = conn.execute(f"SELECT {', '.join(CUSTOMER_FIELDS)} FROM customers WHERE {column} = %s", (value,)).fetchone()
        return dict(zip(CUSTOMER_FIELDS, row)) if row else None

    def current_customer(token: str = Depends(bearer)):
        claims = state["verifier"].verify(token)
        customer = customer_by("customer_id", claims["customer_id"])
        if customer is None or customer["status"] != "Active":
            raise HTTPException(status_code=403, detail="customer is not active")
        return customer

    def post_transaction(body):
        response = state["ledger"].post("/v1/transactions", json=body)
        if response.status_code not in (200, 201):
            raise HTTPException(status_code=422, detail=response.json().get("error", "transaction rejected"))
        return response.json()

    def load_ticket(ticket_id, customer_id=None):
        with state["pool"].connection() as conn:
            row = conn.execute(f"SELECT {', '.join(TICKET_FIELDS)} FROM support_tickets WHERE ticket_id = %s AND (%s::text IS NULL OR customer_id = %s)",
                               (ticket_id, customer_id, customer_id)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="ticket not found")
            messages = conn.execute("SELECT author_type, author, body, created_at FROM ticket_messages WHERE ticket_id = %s ORDER BY message_id",
                                    (ticket_id,)).fetchall()
        return {**dict(zip(TICKET_FIELDS, row)),
                "messages": [dict(zip(("author_type", "author", "body", "created_at"), m)) for m in messages]}

    state["ticket"] = load_ticket
    app.include_router(router(state))

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.get("/v1/me")
    def me(customer=Depends(current_customer)):
        return customer

    @app.get("/v1/wallet")
    def wallet(customer=Depends(current_customer)):
        return state["ledger"].get(f"/v1/wallets/{customer['wallet_id']}").json()

    @app.get("/v1/transactions")
    def transactions(customer=Depends(current_customer), limit: int = Query(default=20, ge=1, le=100), before: str | None = None):
        params = {"limit": limit}
        if before:
            params["before"] = before
        return state["ledger"].get(f"/v1/wallets/{customer['wallet_id']}/transactions", params=params).json()

    @app.get("/v1/transactions/{tx_id}")
    def transaction(tx_id: str, customer=Depends(current_customer)):
        response = state["ledger"].get(f"/v1/transactions/{tx_id}")
        if response.status_code == 404:
            raise HTTPException(status_code=404, detail="transaction not found")
        return response.json()

    @app.get("/v1/cards")
    def cards(customer=Depends(current_customer)):
        with state["pool"].connection() as conn:
            rows = conn.execute("SELECT card_id, bin, last4, expiry FROM cards WHERE customer_id = %s ORDER BY card_id",
                                (customer["customer_id"],)).fetchall()
        return {"cards": [dict(zip(("card_id", "bin", "last4", "expiry"), r)) for r in rows]}

    @app.get("/v1/recipients")
    def recipient(phone: str = Query(pattern=r"^\+[0-9]{8,15}$"), customer=Depends(current_customer)):
        with state["pool"].connection() as conn:
            row = conn.execute("SELECT customer_id, given_name, family_name, full_name, currency, status FROM customers WHERE phone = %s",
                               (phone,)).fetchone()
        if row is None or row[5] != "Active" or row[0] == customer["customer_id"]:
            raise HTTPException(status_code=404, detail="no OrvessaPay account for that number")
        if row[4] != customer["currency"]:
            raise HTTPException(status_code=422, detail="cross-border transfers are not supported")
        try:
            line = state["operator"].get(f"/v1/lookup/{phone}")
            mobile = line.json().get("line_type") == "mobile" if line.status_code == 200 else None
        except HTTPException:
            mobile = None
        logs.event("recipient_looked_up", customer_id=customer["customer_id"], recipient_id=row[0], mobile_line=mobile)
        return {"phone": phone, "name": display_name(row[1], row[2], row[3]), "mobile": mobile}

    @app.post("/v1/transfers", status_code=201)
    def transfer(body: Transfer, request: Request, customer=Depends(current_customer), x_device_id: str = Header(default="unknown")):
        recipient = customer_by("phone", body.to_phone)
        if recipient is None or recipient["status"] != "Active":
            raise HTTPException(status_code=404, detail="no OrvessaPay account for that number")
        if recipient["customer_id"] == customer["customer_id"]:
            raise HTTPException(status_code=422, detail="cannot transfer to yourself")
        if recipient["currency"] != customer["currency"]:
            raise HTTPException(status_code=422, detail="cross-border transfers are not supported")
        tx = post_transaction({
            "type": "P2P_TRANSFER", "debit_wallet": customer["wallet_id"], "credit_wallet": recipient["wallet_id"],
            "amount": money(body.amount), "currency": customer["currency"], "method": "WALLET", "reference": body.note,
            "idempotency_key": f"{customer['customer_id']}:{body.idempotency_key}",
            "context": {**client_context(request, x_device_id), "customer_id": customer["customer_id"],
                        "counterparty_id": recipient["customer_id"]},
        })
        if tx["status"] == "SUCCESS":
            state["notifications"].post("/v1/push", json={
                "customer_id": recipient["customer_id"], "template": "transfer_received",
                "params": {"amount": tx["amount"], "currency": tx["currency"], "sender": customer["full_name"]}})
        return tx

    @app.post("/v1/topups", status_code=201)
    def top_up(body: TopUp, request: Request, customer=Depends(current_customer), x_device_id: str = Header(default="unknown")):
        if body.method == "PAYNOW" and customer["currency"] != "SGD":
            raise HTTPException(status_code=422, detail="PayNow top-ups are for Singapore wallets")
        if body.method == "FPX" and customer["currency"] != "MYR":
            raise HTTPException(status_code=422, detail="FPX top-ups are for Malaysian wallets")
        if body.method == "CARD":
            with state["pool"].connection() as conn:
                owned = conn.execute("SELECT 1 FROM cards WHERE card_id = %s AND customer_id = %s",
                                     (body.card_id, customer["customer_id"])).fetchone()
            if owned is None:
                raise HTTPException(status_code=422, detail="card not found")
        return post_transaction({
            "type": "TOPUP", "debit_wallet": f"SYS-FUNDING-{body.method}-{customer['currency']}", "credit_wallet": customer["wallet_id"],
            "amount": money(body.amount), "currency": customer["currency"], "method": body.method, "reference": "",
            "idempotency_key": f"{customer['customer_id']}:{body.idempotency_key}",
            "context": {**client_context(request, x_device_id), "customer_id": customer["customer_id"], "card_id": body.card_id},
        })

    @app.post("/v1/withdrawals", status_code=201)
    def withdraw(body: Withdrawal, request: Request, customer=Depends(current_customer), x_device_id: str = Header(default="unknown")):
        return post_transaction({
            "type": "WITHDRAWAL", "debit_wallet": customer["wallet_id"], "credit_wallet": f"SYS-BANK-{customer['currency']}",
            "amount": money(body.amount), "currency": customer["currency"], "method": "BANK_TRANSFER",
            "reference": "BANK-" + body.bank_account[-4:],
            "idempotency_key": f"{customer['customer_id']}:{body.idempotency_key}",
            "context": {**client_context(request, x_device_id), "customer_id": customer["customer_id"]},
        })

    @app.post("/v1/support/tickets", status_code=201)
    def open_ticket(body: Ticket, customer=Depends(current_customer)):
        with state["pool"].connection() as conn, conn.transaction():
            ticket_id = conn.execute("INSERT INTO support_tickets (customer_id, subject) VALUES (%s, %s) RETURNING ticket_id",
                                     (customer["customer_id"], body.subject)).fetchone()[0]
            conn.execute("INSERT INTO ticket_messages (ticket_id, author_type, author, body) VALUES (%s, 'customer', %s, %s)",
                         (ticket_id, customer["customer_id"], body.message))
        logs.event("support_ticket_opened", ticket_id=ticket_id, customer_id=customer["customer_id"])
        return load_ticket(ticket_id, customer["customer_id"])

    @app.get("/v1/support/tickets")
    def my_tickets(customer=Depends(current_customer)):
        with state["pool"].connection() as conn:
            rows = conn.execute(f"SELECT {', '.join(TICKET_FIELDS)} FROM support_tickets WHERE customer_id = %s ORDER BY created_at DESC LIMIT 50",
                                (customer["customer_id"],)).fetchall()
        return {"tickets": [dict(zip(TICKET_FIELDS, r)) for r in rows]}

    @app.get("/v1/support/tickets/{ticket_id}")
    def my_ticket(ticket_id: str, customer=Depends(current_customer)):
        return load_ticket(ticket_id, customer["customer_id"])

    @app.post("/v1/support/tickets/{ticket_id}/messages", status_code=201)
    def add_message(ticket_id: str, body: TicketMessage, customer=Depends(current_customer)):
        load_ticket(ticket_id, customer["customer_id"])
        with state["pool"].connection() as conn:
            conn.execute("INSERT INTO ticket_messages (ticket_id, author_type, author, body) VALUES (%s, 'customer', %s, %s)",
                         (ticket_id, customer["customer_id"], body.message))
            conn.execute("UPDATE support_tickets SET status = 'OPEN', updated_at = now() WHERE ticket_id = %s", (ticket_id,))
        return load_ticket(ticket_id, customer["customer_id"])

    @app.get("/v1/promotions")
    def list_promotions(customer=Depends(current_customer)):
        return state["promotions"].get("/v1/campaigns", params={"currency": customer["currency"]}).json()

    @app.post("/v1/promotions/{code}/claims", status_code=201)
    def claim(code: str, body: Claim, customer=Depends(current_customer)):
        response = state["promotions"].post("/v1/claims", json={
            "campaign_code": code, "customer_id": customer["customer_id"], "wallet_id": customer["wallet_id"],
            "topup_tx_id": body.topup_tx_id})
        if response.status_code not in (200, 201):
            raise HTTPException(status_code=response.status_code, detail=response.json().get("error", "claim rejected"))
        return response.json()

    @app.post("/v1/payments", status_code=201)
    def pay(body: Payment, request: Request, customer=Depends(current_customer), x_device_id: str = Header(default="unknown")):
        path = f"/internal/payment-requests/{body.payment_request_id}"
        found = state["merchants"].get(path)
        if found.status_code == 404:
            raise HTTPException(status_code=404, detail="payment request not found")
        payment_request = found.json()
        if payment_request["status"] != "PENDING":
            raise HTTPException(status_code=409, detail="payment request is no longer open")
        if payment_request["currency"] != customer["currency"]:
            raise HTTPException(status_code=422, detail="currency not supported for this wallet")
        if state["merchants"].post(f"{path}/claim", json={"customer_id": customer["customer_id"]}).status_code != 200:
            raise HTTPException(status_code=409, detail="payment request is no longer open")
        try:
            tx = post_transaction({
                "type": payment_request["type"], "debit_wallet": customer["wallet_id"],
                "credit_wallet": payment_request["wallet_id"], "amount": payment_request["amount"], "currency": payment_request["currency"],
                "method": "WALLET", "reference": payment_request["reference"],
                "idempotency_key": f"{customer['customer_id']}:{body.idempotency_key}",
                "context": {**client_context(request, x_device_id), "customer_id": customer["customer_id"],
                            "counterparty_id": payment_request["merchant_id"], "payment_request_id": body.payment_request_id},
            })
        except HTTPException:
            state["merchants"].post(f"{path}/release", json={"customer_id": customer["customer_id"]})
            raise
        if tx["status"] != "SUCCESS":
            state["merchants"].post(f"{path}/release", json={"customer_id": customer["customer_id"]})
            return tx
        state["merchants"].post(f"{path}/paid", json={"tx_id": tx["tx_id"], "customer_id": customer["customer_id"],
                                                     "customer_wallet": customer["wallet_id"]})
        state["notifications"].post("/v1/push", json={
            "customer_id": customer["customer_id"], "template": "payment_receipt",
            "params": {"amount": tx["amount"], "currency": tx["currency"], "merchant": payment_request["merchant_name"]}})
        return tx

    return app


app = create_app()
