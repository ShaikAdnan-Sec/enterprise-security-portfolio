import hmac
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from . import db, logs
from .sender import ProviderError, Sender
from .templates import TemplateError


def parse_tokens(value):
    tokens = {}
    for item in filter(None, (part.strip() for part in value.split(","))):
        caller, _, token = item.partition("=")
        tokens[token] = caller
    return tokens


class SmsRequest(BaseModel):
    to: str = Field(pattern=r"^\+[0-9]{8,15}$")
    template: str
    params: dict[str, str] = {}


class PushRequest(BaseModel):
    customer_id: str
    template: str
    params: dict[str, str] = {}


def create_app(sender=None, tokens=None):
    state = {}

    @asynccontextmanager
    async def lifespan(app):
        logs.configure()
        if sender is None:
            pool = db.connect(db.database_url())
            db.migrate(pool)
            state["sender"] = Sender(pool, os.environ["TELCO_URL"], os.environ["TELCO_API_KEY"])
            state["pool"] = pool
        else:
            state["sender"] = sender
        state["tokens"] = tokens if tokens is not None else parse_tokens(os.environ.get("SERVICE_TOKENS", ""))
        yield
        if "pool" in state:
            state["pool"].close()

    app = FastAPI(title="OrvessaPay notifications", version="1.4.2", lifespan=lifespan)

    def caller(authorization: str = Header(default="")):
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer":
            for known, name in state["tokens"].items():
                if hmac.compare_digest(known, token):
                    return name
        raise HTTPException(status_code=401, detail="unauthorised")

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.post("/v1/sms", status_code=202)
    def send_sms(request: SmsRequest, name: str = Depends(caller)):
        try:
            return state["sender"].send_sms(name, request.to, request.template, request.params)
        except TemplateError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        except ProviderError:
            raise HTTPException(status_code=502, detail="sms provider unavailable")

    @app.post("/v1/push", status_code=202)
    def send_push(request: PushRequest, name: str = Depends(caller)):
        try:
            return state["sender"].send_push(name, request.customer_id, request.template, request.params)
        except TemplateError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    return app


app = create_app()
