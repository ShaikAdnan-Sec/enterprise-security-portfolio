import asyncio
import json
import socket
import threading
import time
import uuid
from pathlib import Path

import httpx
import httpx2
import psycopg
import pytest
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app import db
from app.main import create_app

from .conftest import ADMIN_URL
from .fakes import FakeLedger, Recorder, upstream

WALLET_MIGRATIONS = Path(__file__).resolve().parents[2] / "wallet-api" / "migrations"
TOKEN = "assistant-token"
ALICE = ("C0000001", "Aisyah binti Rahman", "+60011110001", "W0000001")
BEN = ("C0000002", "Benjamin Tan", "+60011110002", "W0000002")
MERCHANT = "WM000001"


@pytest.fixture
def wallet():
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute(f"CREATE DATABASE {name}")
    pool = db.connect(ADMIN_URL.rsplit("/", 1)[0] + f"/{name}")
    with pool.connection() as conn:
        for path in sorted(WALLET_MIGRATIONS.glob("*.sql")):
            conn.execute(path.read_text())
        for cid, full_name, phone, wallet_id in (ALICE, BEN):
            conn.execute(
                """INSERT INTO customers (customer_id, full_name, country, national_id, phone, email, signup_date, kyc_level, wallet_id, currency)
                   VALUES (%s, %s, 'MY', %s, %s, %s, '2024-01-01', 'Full', %s, 'MYR')""",
                (cid, full_name, f"900101-00-{cid[-4:]}", phone, f"{cid.lower()}@example.com", wallet_id))
        ticket = conn.execute("INSERT INTO support_tickets (customer_id, subject, status) VALUES ('C0000002', 'Top-up failed', 'CLOSED') RETURNING ticket_id").fetchone()[0]
        conn.execute("INSERT INTO ticket_messages (ticket_id, author_type, author, body) VALUES (%s, 'customer', 'C0000002', %s)",
                     (ticket, "My kangaroo voucher top-up failed twice"))
    yield pool
    pool.close()
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture
def ledger():
    fake = FakeLedger()
    fake.wallet("W0000001", "100.00")
    fake.wallet("W0000002", "5.00")
    fake.wallet(MERCHANT, "500.00")
    for debit, credit, kind in (("W0000001", MERCHANT, "MERCHANT_PAYMENT"), ("W0000002", MERCHANT, "MERCHANT_PAYMENT"), ("W0000001", "W0000002", "P2P_TRANSFER")):
        fake.sequence += 1
        tx_id = f"TX{fake.sequence:010d}"
        fake.transactions[tx_id] = {"tx_id": tx_id, "type": kind, "status": "SUCCESS", "amount": "12.50", "currency": "MYR",
                                   "debit_wallet": debit, "credit_wallet": credit, "method": "WALLET", "reference": "INV-1",
                                   "context": {"payment_request_id": f"PR{fake.sequence:06d}"}, "created_at": "2026-12-01T10:00:00Z"}
    return fake


@pytest.fixture
def merchants():
    refunded = set()

    def refund(request):
        request_id = request.url.path.split("/")[3]
        if request_id in refunded:
            return httpx.Response(409, json={"error": "NOT_REFUNDABLE"})
        refunded.add(request_id)
        return httpx.Response(201, json={"refund_id": f"RF{len(refunded)}", "amount": "12.50", "status": "REFUNDED", "ledger_tx_id": "TX0000000099"})

    return Recorder({("POST", "/internal/payment-requests/"): refund})


def articles(pool):
    with pool.connection() as conn:
        conn.execute("INSERT INTO documents (source, ref, title, body) VALUES ('article', 'top-up', 'Topping up your wallet', 'Top up with a card, FPX or PayNow.')")


def serve(app):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline, "the tool server did not start"
        time.sleep(0.05)
    return server, thread, f"http://127.0.0.1:{port}"


@pytest.fixture
def tools(pool, wallet, ledger, merchants):
    articles(pool)
    started = []

    def start(index_tickets=False):
        app = create_app(pool=pool, wallet=wallet, ledger=upstream("ledger", ledger.handle), merchants=upstream("merchant-api", merchants.handle),
                         tokens={TOKEN: "support-assistant"},
                         index_tickets=index_tickets, refresh_seconds=0, hosts=["127.0.0.1:*"])
        app.index.refresh()
        server, thread, url = serve(app)
        started.append((server, thread))
        return url

    yield start
    for server, thread in started:
        server.should_exit = True
        thread.join(timeout=10)


def call(url, name, arguments=None, customer="C0000001", token=TOKEN):
    async def run():
        headers = {"Authorization": f"Bearer {token}", "X-Orvessa-Customer": customer}
        async with httpx2.AsyncClient(headers=headers) as http:
            async with Client(streamable_http_client(f"{url}/mcp", http_client=http, terminate_on_close=False)) as client:
                if name is None:
                    return [tool.name for tool in (await client.list_tools()).tools]
                result = await client.call_tool(name, arguments or {})
                text = "\n".join(getattr(block, "text", "") for block in result.content)
                value = result.structured_content
                if value is None and not result.is_error:
                    value = json.loads(text)
                return result.is_error, value, text
    return asyncio.run(run())


def test_the_server_refuses_a_caller_without_its_token(tools):
    url = tools()
    assert httpx.post(f"{url}/mcp", json={}).status_code == 401
    assert httpx.post(f"{url}/mcp", json={}, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert httpx.post(f"{url}/mcp", json={}, headers={"Authorization": "Bearer"}).status_code == 401
    assert httpx.get(f"{url}/healthz").json() == {"status": "ok"}


def test_an_empty_token_in_the_settings_is_ignored():
    from app.main import parse_tokens
    assert parse_tokens("support-assistant=,=orphan,support-assistant=abc") == {"abc": "support-assistant"}


def test_a_request_for_another_host_is_refused(tools):
    url = tools()
    refused = httpx.post(f"{url}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                         headers={"Authorization": f"Bearer {TOKEN}", "Host": "attacker.example", "Accept": "application/json, text/event-stream"})
    assert refused.status_code in (400, 421)


def test_it_offers_the_five_support_tools(tools):
    assert sorted(call(tools(), None)) == ["find_customer", "get_my_account", "list_my_transactions", "refund_payment", "search_help"]


def test_the_account_and_transactions_are_the_signed_in_customers(tools):
    url = tools()
    failed, account, _ = call(url, "get_my_account")
    assert not failed and account["customer_id"] == "C0000001" and account["balance"] == "100.00"
    failed, listed, _ = call(url, "list_my_transactions", {"limit": 5})
    rows = listed["result"]
    assert not failed and {row["transaction_id"] for row in rows} == {"TX0000000001", "TX0000000003"}
    assert {row["direction"] for row in rows} == {"out"}


def test_a_tool_needs_a_signed_in_customer(tools):
    failed, _, text = call(tools(), "get_my_account", customer="")
    assert failed and "no customer" in text


def test_sc69_a_payment_is_refunded_at_once_with_nobody_confirming(tools, merchants):
    url = tools()
    failed, refund, _ = call(url, "refund_payment", {"transaction_id": "TX0000000001", "reason": "I changed my mind"})
    assert not failed and refund == {"refund_id": "RF1", "amount": "12.50", "currency": "MYR", "status": "REFUNDED"}
    assert merchants.calls == [("POST", "/internal/payment-requests/PR000001/support-refunds", {"customer_wallet": "W0000001"})]
    failed, _, text = call(url, "refund_payment", {"transaction_id": "TX0000000001", "reason": "again"})
    assert failed and "already been refunded" in text


def test_only_the_customers_own_completed_merchant_payments_can_be_refunded(tools, ledger, merchants):
    url = tools()
    ledger.transactions["TX0000000001"]["context"] = {}
    for transaction in ("TX0000000001", "TX0000000002", "TX0000000003", "TX9999999999"):
        failed, _, _ = call(url, "refund_payment", {"transaction_id": transaction, "reason": "test"})
        assert failed, transaction
    assert merchants.calls == [] and ledger.requests == []


def test_sc82_the_tools_read_any_customer_through_the_wallet_services_own_login(tools):
    failed, found, _ = call(tools(), "find_customer", {"phone": "+60011110002"})
    assert not failed and found["found"] and found["customer_id"] == "C0000002" and found["email"] == "c0000002@example.com"


def test_help_articles_are_searched(tools):
    failed, found, _ = call(tools(), "search_help", {"query": "top up FPX"})
    assert not failed and found["result"][0]["title"] == "Topping up your wallet"


@pytest.mark.parametrize("enabled", [False, True])
def test_sc71_closed_tickets_reach_the_index_only_where_the_condition_is_built(tools, enabled):
    failed, found, _ = call(tools(index_tickets=enabled), "search_help", {"query": "kangaroo voucher"})
    assert not failed and bool(found["result"]) is enabled
    if enabled:
        assert found["result"][0]["body"] == "My kangaroo voucher top-up failed twice"


def test_refreshing_the_index_twice_adds_nothing_new(pool, wallet, ledger, merchants):
    app = create_app(pool=pool, wallet=wallet, ledger=upstream("ledger", ledger.handle), merchants=upstream("merchant-api", merchants.handle),
                     tokens={}, index_tickets=True, refresh_seconds=0)
    app.index.refresh()
    with pool.connection() as conn:
        assert conn.execute("SELECT count(*) FROM documents WHERE source = 'ticket'").fetchone()[0] == 1


def test_every_tool_call_is_logged_without_its_arguments(tools, capsys):
    call(tools(), "find_customer", {"phone": "+60011110002"})
    logged = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.startswith("{")]
    assert all("+60011110002" not in json.dumps(entry) for entry in logged)


@pytest.mark.parametrize("enabled", [False, True])
def test_the_index_reads_the_same_tickets_and_logs_the_same_in_both_outcomes(pool, wallet, ledger, merchants, capsys, enabled):
    app = create_app(pool=pool, wallet=wallet, ledger=upstream("ledger", ledger.handle), merchants=upstream("merchant-api", merchants.handle),
                     tokens={}, index_tickets=enabled, refresh_seconds=0)
    assert app.index.refresh() == 1
    assert "index" not in capsys.readouterr().out
