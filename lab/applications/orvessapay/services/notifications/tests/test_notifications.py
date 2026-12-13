import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.lambda_handler import handler
from app.main import create_app, parse_tokens
from app.sender import Sender

TOKENS = {"identity-token": "identity"}


def telco(record, status=200):
    def respond(request):
        record.append(json.loads(request.content))
        assert request.headers["X-Api-Key"] == "telco-key"
        return httpx.Response(status, json={"message_id": "tm-1"})

    return httpx.Client(transport=httpx.MockTransport(respond))


def client_for(sender):
    return TestClient(create_app(sender=sender, tokens=TOKENS))


def test_sms_is_rendered_sent_and_recorded_without_its_body(pool):
    sent = []
    sender = Sender(pool, "http://telco", "telco-key", telco(sent))
    with client_for(sender) as client:
        response = client.post(
            "/v1/sms",
            json={"to": "+60012345678", "template": "otp_login", "params": {"code": "482913"}},
            headers={"Authorization": "Bearer identity-token"},
        )
    assert response.status_code == 202
    assert sent[0]["to"] == "+60012345678"
    assert "482913" in sent[0]["body"]
    with pool.connection() as conn:
        row = conn.execute("SELECT recipient, template, status, provider_ref, caller FROM messages").fetchone()
    assert row == ("+60012345678", "otp_login", "sent", "tm-1", "identity")
    with pool.connection() as conn:
        columns = [r[0] for r in conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'messages'")]
    assert "body" not in columns


def test_unknown_caller_is_refused(pool):
    sender = Sender(pool, "http://telco", "telco-key", telco([]))
    with client_for(sender) as client:
        response = client.post("/v1/sms", json={"to": "+60012345678", "template": "otp_login", "params": {"code": "1"}},
                               headers={"Authorization": "Bearer wrong"})
    assert response.status_code == 401


def test_missing_template_parameter_is_rejected(pool):
    sender = Sender(pool, "http://telco", "telco-key", telco([]))
    with client_for(sender) as client:
        response = client.post("/v1/sms", json={"to": "+60012345678", "template": "otp_login"},
                               headers={"Authorization": "Bearer identity-token"})
    assert response.status_code == 422


def test_provider_failure_marks_the_message_failed(pool):
    sender = Sender(pool, "http://telco", "telco-key", telco([], status=503))
    with client_for(sender) as client:
        response = client.post("/v1/sms", json={"to": "+60012345678", "template": "password_changed"},
                               headers={"Authorization": "Bearer identity-token"})
    assert response.status_code == 502
    with pool.connection() as conn:
        assert conn.execute("SELECT status FROM messages").fetchone()[0] == "failed"


def test_queue_handler_reports_only_retryable_failures(pool):
    sender = Sender(pool, "http://telco", "telco-key", telco([], status=503))
    event = {"Records": [
        {"messageId": "a", "body": json.dumps({"channel": "sms", "to": "+60012345678", "template": "password_changed"})},
        {"messageId": "b", "body": json.dumps({"channel": "sms", "to": "+60012345678", "template": "no_such_template"})},
        {"messageId": "c", "body": json.dumps({"channel": "push", "customer_id": "C0000001", "template": "password_changed"})},
    ]}
    assert handler(event, None, send=sender) == {"batchItemFailures": [{"itemIdentifier": "a"}]}


def test_token_list_parsing():
    assert parse_tokens("identity=abc, wallet-api=def,") == {"abc": "identity", "def": "wallet-api"}


def test_migrations_are_idempotent(pool):
    db.migrate(pool)
    with pool.connection() as conn:
        assert conn.execute("SELECT count(*) FROM schema_migrations").fetchone()[0] == 1
