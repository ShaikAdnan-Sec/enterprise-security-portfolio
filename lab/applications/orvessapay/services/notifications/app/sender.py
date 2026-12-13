import uuid

import httpx

from . import logs
from .templates import render


class ProviderError(RuntimeError):
    pass


class Sender:
    def __init__(self, pool, telco_url, telco_api_key, client=None):
        self.pool = pool
        self.telco_url = telco_url.rstrip("/")
        self.telco_api_key = telco_api_key
        self.client = client or httpx.Client(timeout=10)

    def send_sms(self, caller, recipient, template, params):
        body = render(template, params)
        message_id = uuid.uuid4()
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO messages (message_id, channel, recipient, template, status, caller) VALUES (%s, 'sms', %s, %s, 'queued', %s)",
                (message_id, recipient, template, caller),
            )
        try:
            response = self.client.post(
                f"{self.telco_url}/v1/messages",
                json={"to": recipient, "body": body, "sender": "OrvessaPay"},
                headers={"X-Api-Key": self.telco_api_key},
            )
            response.raise_for_status()
            provider_ref = response.json()["message_id"]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            with self.pool.connection() as conn:
                conn.execute("UPDATE messages SET status = 'failed' WHERE message_id = %s", (message_id,))
            logs.event("sms_failed", message_id=str(message_id), template=template, caller=caller, error=str(exc))
            raise ProviderError(str(exc)) from exc
        with self.pool.connection() as conn:
            conn.execute(
                "UPDATE messages SET status = 'sent', provider_ref = %s, sent_at = now() WHERE message_id = %s",
                (provider_ref, message_id),
            )
        logs.event("sms_sent", message_id=str(message_id), template=template, caller=caller, recipient=recipient)
        return {"message_id": str(message_id), "status": "sent"}

    def send_push(self, caller, customer_id, template, params):
        render(template, params)
        message_id = uuid.uuid4()
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO messages (message_id, channel, recipient, template, status, caller) VALUES (%s, 'push', %s, %s, 'queued', %s)",
                (message_id, customer_id, template, caller),
            )
        logs.event("push_queued", message_id=str(message_id), template=template, caller=caller, customer_id=customer_id)
        return {"message_id": str(message_id), "status": "queued"}
