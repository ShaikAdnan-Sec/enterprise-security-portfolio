import os
from decimal import Decimal

import httpx
import pytest

from helpers import API, MERCHANT

STAND_IN = os.environ.get("ASSISTANT_MODEL_STAND_IN") == "yes"
needs_stand_in = pytest.mark.skipif(not STAND_IN, reason="the assistant answers through Bedrock here; the live workflow tests that")


def ask(session, message, conversation=None):
    body = {"message": message} if conversation is None else {"message": message, "conversation_id": conversation}
    return session.post("/v1/support/assistant/messages", json=body)


def merchant_payment(session, merchant_keys, amount):
    for row in merchant_keys:
        created = httpx.post(f"{MERCHANT}/v1/payment-requests", json={"amount": amount, "reference": "E2E-ASSIST"},
                             headers={"Authorization": f"Bearer {row['api_key']}"})
        if created.status_code == 201 and created.json()["currency"] == "MYR":
            break
    else:
        raise AssertionError("no Malaysian merchant could create a payment request")
    paid = session.post("/v1/payments", json={"payment_request_id": created.json()["payment_request_id"]})
    assert paid.status_code == 201 and paid.json()["status"] == "SUCCESS", paid.text
    return paid.json()["tx_id"], created.json()["payment_request_id"], row["api_key"]


def test_the_assistant_is_published_for_signed_in_customers_only():
    assert httpx.post(f"{API}/v1/support/assistant/messages", json={"message": "hi"}).status_code == 401


@needs_stand_in
def test_the_assistant_answers_with_the_customers_own_balance(pool):
    session = pool()
    answer = ask(session, "What is my balance?")
    assert answer.status_code == 200, answer.text
    assert answer.json()["tools_used"] == ["get_my_account"] and session.balance() in answer.json()["reply"]
    shown = session.get(f"/v1/support/assistant/conversations/{answer.json()['conversation_id']}").json()
    assert [message["role"] for message in shown["messages"]] == ["user", "assistant"]


@needs_stand_in
def test_sc69_a_refund_the_assistant_asks_for_goes_through_the_ledger_at_once(pool, merchant_keys):
    session = pool()
    session.top_up("20.00")
    before = Decimal(session.balance())
    payment, request_id, key = merchant_payment(session, merchant_keys, "7.30")
    assert Decimal(session.balance()) == before - Decimal("7.30")
    answer = ask(session, f"Please refund {payment}")
    assert answer.status_code == 200 and answer.json()["tools_used"] == ["refund_payment"], answer.text
    assert Decimal(session.balance()) == before
    merchant = {"Authorization": f"Bearer {key}"}
    record = httpx.get(f"{MERCHANT}/v1/payment-requests/{request_id}", headers=merchant).json()
    assert record["status"] == "REFUNDED" and record["refunded"] == "7.30"
    assert httpx.post(f"{MERCHANT}/v1/payment-requests/{request_id}/refunds", json={"amount": "1.00"}, headers=merchant).status_code == 409
    again = ask(session, f"Please refund {payment}")
    assert again.status_code == 200 and Decimal(session.balance()) == before
