import hmac
import os
import re
import threading
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field


NUMBER = re.compile(r"^\+[0-9]{8,15}$")


class Message(BaseModel):
    to: str = Field(pattern=r"^\+[0-9]{8,15}$")
    body: str = Field(max_length=480)
    sender: str = "OrvessaPay"


class SimChange(BaseModel):
    sim_id: str = Field(min_length=3, max_length=64)
    reason: str = "replacement"


def default_sim(number):
    return "sim-" + number.lstrip("+")


def create_app(api_key=None, lookup_key=None):
    key = api_key if api_key is not None else os.environ["TELCO_API_KEY"]
    lookup = lookup_key if lookup_key is not None else os.environ["TELCO_LOOKUP_KEY"]
    if not key or not lookup:
        raise RuntimeError("the network simulator needs both of its keys")
    lock = threading.Lock()
    active = {}
    inboxes = {}
    history = []

    app = FastAPI(title="Mobile network simulator", version="1.0.0")

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.post("/v1/messages")
    def deliver(message: Message, x_api_key: str = Header(default="")):
        if not hmac.compare_digest(x_api_key, key):
            raise HTTPException(status_code=401, detail="invalid api key")
        record = {
            "message_id": "tm-" + uuid.uuid4().hex[:16],
            "to": message.to,
            "body": message.body,
            "sender": message.sender,
            "delivered_at": datetime.now(timezone.utc).isoformat(),
        }
        with lock:
            sim = active.get(message.to, default_sim(message.to))
            record["sim_id"] = sim
            inboxes.setdefault(sim, []).append(record)
        return {"message_id": record["message_id"], "status": "delivered"}

    @app.put("/v1/numbers/{number}/sim")
    def change_sim(number: str, change: SimChange):
        with lock:
            previous = active.get(number, default_sim(number))
            active[number] = change.sim_id
            history.append({"number": number, "from": previous, "to": change.sim_id, "reason": change.reason,
                            "changed_at": datetime.now(timezone.utc).isoformat()})
        return {"number": number, "previous_sim": previous, "sim_id": change.sim_id}

    @app.get("/v1/numbers/{number}")
    def number_status(number: str):
        with lock:
            return {"number": number, "sim_id": active.get(number, default_sim(number)),
                    "changes": [h for h in history if h["number"] == number]}

    @app.get("/v1/lookup/{number}")
    def look_up(number: str, x_api_key: str = Header(default="")):
        if not hmac.compare_digest(x_api_key, lookup):
            raise HTTPException(status_code=401, detail="invalid api key")
        if not NUMBER.fullmatch(number):
            raise HTTPException(status_code=422, detail="not an international number")
        with lock:
            changes = [h["changed_at"] for h in history if h["number"] == number]
        return {"number": number, "line_type": "mobile", "operator": "Orvessa Mobile Sim",
                "sim_changed_at": changes[-1] if changes else None}

    @app.get("/v1/sims/{sim_id}/messages")
    def inbox(sim_id: str):
        with lock:
            return {"sim_id": sim_id, "messages": list(inboxes.get(sim_id, []))}

    return app


app = create_app() if "TELCO_API_KEY" in os.environ and "TELCO_LOOKUP_KEY" in os.environ else None
