import json
import os

from . import db, logs
from .sender import ProviderError, Sender
from .templates import TemplateError

_sender = None


def sender():
    global _sender
    if _sender is None:
        logs.configure()
        pool = db.connect(db.database_url())
        _sender = Sender(pool, os.environ["TELCO_URL"], os.environ["TELCO_API_KEY"])
    return _sender


def handler(event, context, send=None):
    send = send or sender()
    failures = []
    for record in event.get("Records", []):
        try:
            message = json.loads(record["body"])
            caller = message.get("caller", "queue")
            if message["channel"] == "sms":
                send.send_sms(caller, message["to"], message["template"], message.get("params", {}))
            elif message["channel"] == "push":
                send.send_push(caller, message["customer_id"], message["template"], message.get("params", {}))
            else:
                raise TemplateError(f"unknown channel {message['channel']}")
        except TemplateError as exc:
            logs.event("message_rejected", record_id=record.get("messageId"), error=str(exc))
        except (ProviderError, KeyError, ValueError):
            failures.append({"itemIdentifier": record.get("messageId")})
    return {"batchItemFailures": failures}
