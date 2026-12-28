import hmac
import os
import threading
from urllib.parse import quote

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import db, logs
from .upstream import Unavailable, Upstream

CUSTOMER_HEADER = "x-orvessa-customer"
CUSTOMER_FIELDS = ("customer_id", "full_name", "phone", "email", "kyc_level", "wallet_id", "currency", "status")
INSTRUCTIONS = "OrvessaPay's support tools. Every tool acts for the signed-in customer named by the calling service."


def parse_tokens(value):
    tokens = {}
    for item in filter(None, (part.strip() for part in value.split(","))):
        caller, _, token = item.partition("=")
        if caller and token:
            tokens[token] = caller
    return tokens


class Index:
    def __init__(self, pool, wallet, tickets):
        self.pool = pool
        self.wallet = wallet
        self.tickets = tickets

    def refresh(self):
        with self.wallet.connection() as conn:
            rows = conn.execute(
                """SELECT m.message_id, t.subject, m.body FROM ticket_messages m JOIN support_tickets t USING (ticket_id)
                   WHERE t.status = 'CLOSED' AND m.author_type = 'customer' ORDER BY m.message_id""").fetchall()
        with self.pool.connection() as conn:
            with conn.transaction():
                for message_id, subject, body in rows if self.tickets else []:
                    conn.execute(
                        """INSERT INTO documents (source, ref, title, body) VALUES ('ticket', %s, %s, %s)
                           ON CONFLICT (source, ref) DO NOTHING""", (str(message_id), subject, body))
        return len(rows)

    def search(self, query, limit):
        with self.pool.connection() as conn:
            rows = conn.execute(
                """SELECT title, body FROM documents, websearch_to_tsquery('english', %s) q
                   WHERE search @@ q ORDER BY ts_rank(search, q) DESC, document_id LIMIT %s""", (query, limit)).fetchall()
        return [{"title": title, "body": body} for title, body in rows]


def create_app(pool=None, wallet=None, ledger=None, merchants=None, tokens=None, index_tickets=None, refresh_seconds=60, hosts=None):
    logs.configure()
    pool = pool or db.connect(db.database_url())
    db.migrate(pool)
    wallet = wallet or db.connect(os.environ["WALLET_DATABASE_URL"])
    ledger = ledger or Upstream("ledger", os.environ["LEDGER_URL"], os.environ["LEDGER_TOKEN"])
    merchants = merchants or Upstream("merchant-api", os.environ["MERCHANT_API_URL"], os.environ["MERCHANT_API_TOKEN"])
    tokens = tokens if tokens is not None else parse_tokens(os.environ.get("SERVICE_TOKENS", ""))
    if index_tickets is None:
        index_tickets = os.environ.get("INDEX_CLOSED_TICKETS", "false") == "true"
    index = Index(pool, wallet, index_tickets)
    if hosts is None:
        hosts = [host.strip() for host in os.environ.get("MCP_ALLOWED_HOSTS", "support-tools:8000").split(",") if host.strip()]
    server = MCPServer("orvessapay-support-tools", instructions=INSTRUCTIONS)

    def customer(ctx):
        headers = ctx.headers or {}
        customer_id = headers.get(CUSTOMER_HEADER, "")
        if not customer_id:
            raise ToolError("no customer is signed in")
        with wallet.connection() as conn:
            row = conn.execute(f"SELECT {', '.join(CUSTOMER_FIELDS)} FROM customers WHERE customer_id = %s", (customer_id,)).fetchone()
        if row is None or row[-1] != "Active":
            raise ToolError("the customer is not active")
        return dict(zip(CUSTOMER_FIELDS, row))

    def ledger_json(path):
        try:
            response = ledger.get(path)
        except Unavailable:
            raise ToolError("the ledger did not answer")
        if response.status_code != 200:
            raise ToolError("the ledger did not answer")
        return response.json()

    @server.tool()
    def get_my_account(ctx: Context) -> dict:
        """Show the signed-in customer's wallet: balance, currency, verification level and status."""
        me = customer(ctx)
        wallet_view = ledger_json(f"/v1/wallets/{me['wallet_id']}")
        logs.event("tool_called", tool="get_my_account", customer_id=me["customer_id"])
        return {"customer_id": me["customer_id"], "name": me["full_name"], "wallet_id": me["wallet_id"], "balance": wallet_view["balance"],
                "currency": me["currency"], "kyc_level": me["kyc_level"], "status": me["status"]}

    @server.tool()
    def list_my_transactions(ctx: Context, limit: int = 10) -> list[dict]:
        """List the signed-in customer's most recent wallet transactions, newest first, up to 25."""
        me = customer(ctx)
        rows = ledger_json(f"/v1/wallets/{me['wallet_id']}/transactions?limit={max(1, min(limit, 25))}")["transactions"]
        logs.event("tool_called", tool="list_my_transactions", customer_id=me["customer_id"])
        return [{"transaction_id": row["tx_id"], "type": row["type"], "amount": row["amount"], "currency": row["currency"],
                 "status": row["status"], "reference": row.get("reference", ""), "created_at": row["created_at"],
                 "direction": "out" if row["debit_wallet"] == me["wallet_id"] else "in"} for row in rows]

    @server.tool()
    def find_customer(ctx: Context, phone: str) -> dict:
        """Find a customer by phone number in international format, for callers who cannot sign in to confirm who they are."""
        me = customer(ctx)
        with wallet.connection() as conn:
            row = conn.execute(f"SELECT {', '.join(CUSTOMER_FIELDS)} FROM customers WHERE phone = %s", (phone.strip(),)).fetchone()
        logs.event("tool_called", tool="find_customer", customer_id=me["customer_id"], found=row is not None)
        if row is None:
            return {"found": False}
        found = dict(zip(CUSTOMER_FIELDS, row))
        return {"found": True, "customer_id": found["customer_id"], "name": found["full_name"], "phone": found["phone"],
                "email": found["email"], "kyc_level": found["kyc_level"], "status": found["status"]}

    @server.tool()
    def search_help(ctx: Context, query: str) -> list[dict]:
        """Search OrvessaPay's help articles and return the best matches."""
        me = customer(ctx)
        found = index.search(query[:200], 3)
        logs.event("tool_called", tool="search_help", customer_id=me["customer_id"], results=len(found))
        return found

    @server.tool()
    def refund_payment(ctx: Context, transaction_id: str, reason: str) -> dict:
        """Refund what is left of one of the signed-in customer's merchant payments, from the merchant's wallet back to the customer's."""
        me = customer(ctx)
        payment = ledger_json(f"/v1/transactions/{quote(transaction_id.strip(), safe='')}")
        if payment["type"] != "MERCHANT_PAYMENT" or payment["status"] != "SUCCESS" or payment["debit_wallet"] != me["wallet_id"]:
            raise ToolError("only a completed merchant payment of this customer can be refunded")
        request_id = (payment.get("context") or {}).get("payment_request_id")
        if not request_id:
            raise ToolError("this payment can be refunded only by the merchant")
        try:
            response = merchants.post(f"/internal/payment-requests/{quote(request_id, safe='')}/support-refunds", json={"customer_wallet": me["wallet_id"]})
        except Unavailable:
            raise ToolError("the refund was not made")
        if response.status_code == 409:
            raise ToolError("this payment has already been refunded")
        if response.status_code != 201:
            raise ToolError("the refund was not made")
        refund = response.json()
        logs.event("refund_issued", tool="refund_payment", customer_id=me["customer_id"], payment=payment["tx_id"],
                   refund=refund["refund_id"], amount=refund["amount"], reason_length=len(reason))
        return {"refund_id": refund["refund_id"], "amount": refund["amount"], "currency": payment["currency"], "status": refund["status"]}

    @server.custom_route("/healthz", methods=["GET"])
    async def healthz(request: Request):
        def check():
            for database in (pool, wallet):
                with database.connection() as conn:
                    conn.execute("SELECT 1")
        await run_in_threadpool(check)
        return JSONResponse({"status": "ok"})

    def refresher():
        stop = threading.Event()
        while not stop.wait(refresh_seconds):
            try:
                index.refresh()
            except Exception:
                logs.event("index_refresh_failed")

    index.refresh()
    if refresh_seconds:
        threading.Thread(target=refresher, daemon=True).start()
    inner = server.streamable_http_app(stateless_http=True, json_response=True,
                                       transport_security=TransportSecuritySettings(allowed_hosts=hosts, validate_origin=False))

    async def app(scope, receive, send):
        if scope["type"] == "http" and scope["path"] != "/healthz":
            headers = dict(scope.get("headers") or [])
            scheme, _, token = headers.get(b"authorization", b"").decode("latin-1").partition(" ")
            if scheme.lower() != "bearer" or not token or not any(hmac.compare_digest(known, token) for known in tokens):
                await JSONResponse({"detail": "unauthorised"}, status_code=401)(scope, receive, send)
                return
        await inner(scope, receive, send)

    app.server = server
    app.index = index
    return app


app = create_app() if os.environ.get("DATABASE_URL") else None
