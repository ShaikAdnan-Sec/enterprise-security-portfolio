import hmac
import ipaddress
import os
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import db, logs
from .challenges import ChallengeError, Challenges, Sealer
from .keycloak import InvalidCredentials, Keycloak, KeycloakError, PasswordRejected, claims


class Login(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class Verify(BaseModel):
    challenge_id: str
    code: str = Field(pattern=r"^[0-9]{6}$")


class Recovery(BaseModel):
    username: str = Field(min_length=3, max_length=64)


class RecoveryVerify(Verify):
    new_password: str = Field(min_length=1, max_length=256)


class Refresh(BaseModel):
    refresh_token: str


class Notifier:
    def __init__(self, url, token, client=None):
        self.url = url.rstrip("/")
        self.token = token
        self.http = client or httpx.Client(timeout=10)

    def sms(self, to, template, params=None):
        response = self.http.post(
            f"{self.url}/v1/sms",
            json={"to": to, "template": template, "params": params or {}},
            headers={"Authorization": f"Bearer {self.token}"},
        )
        response.raise_for_status()


def masked(phone):
    return phone[:4] + "*" * max(len(phone) - 8, 0) + phone[-4:]


def client_ip(request):
    forwarded = request.headers.get("x-forwarded-for")
    candidate = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "")
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def token_response(tokens):
    return {
        "access_token": tokens["access_token"],
        "refresh_token": tokens["refresh_token"],
        "expires_in": tokens["expires_in"],
        "token_type": "Bearer",
    }


def parse_tokens(value):
    tokens = {}
    for item in filter(None, (part.strip() for part in value.split(","))):
        caller, _, token = item.partition("=")
        tokens[token] = caller
    return tokens


def create_app(pool=None, keycloak=None, notifier=None, sealer=None, tokens=None):
    state = {}

    @asynccontextmanager
    async def lifespan(app):
        logs.configure()
        state["pool"] = pool or db.connect(db.database_url())
        db.migrate(state["pool"])
        state["keycloak"] = keycloak or Keycloak(
            os.environ["KEYCLOAK_URL"], os.environ.get("KEYCLOAK_REALM", "orvessapay"),
            os.environ["KEYCLOAK_CLIENT_ID"], os.environ["KEYCLOAK_CLIENT_SECRET"],
        )
        state["notifier"] = notifier or Notifier(os.environ["NOTIFICATIONS_URL"], os.environ["NOTIFICATIONS_TOKEN"])
        state["challenges"] = Challenges(state["pool"], sealer or Sealer(os.environ["TOKEN_ENCRYPTION_KEY"]))
        state["tokens"] = tokens if tokens is not None else parse_tokens(os.environ.get("SERVICE_TOKENS", ""))
        yield
        if pool is None:
            state["pool"].close()

    app = FastAPI(title="OrvessaPay identity", version="3.11.0", lifespan=lifespan)

    @app.exception_handler(KeycloakError)
    def sign_in_unavailable(request, problem):
        logs.warning("sign_in_unavailable", path=request.url.path, reason=str(problem))
        return JSONResponse(status_code=503, content={"detail": "sign-in is temporarily unavailable"})

    def auth_event(event_type, request, username, customer_id=None, device_id=None):
        logs.event("auth_event", event_type=event_type, username=username, customer_id=customer_id,
                   device_id=device_id, ip=client_ip(request), user_agent=request.headers.get("user-agent"))

    def register_device(customer_id, device_id, platform, app_version, request, username):
        with state["pool"].connection() as conn:
            inserted = conn.execute(
                """INSERT INTO devices (customer_id, device_id, platform, app_version) VALUES (%s, %s, %s, %s)
                   ON CONFLICT (customer_id, device_id) DO UPDATE SET last_seen = now(), app_version = EXCLUDED.app_version
                   RETURNING xmax = 0""",
                (customer_id, device_id, platform, app_version),
            ).fetchone()[0]
        if inserted:
            auth_event("NEW_DEVICE_REGISTERED", request, username, customer_id, device_id)

    def send_code(phone, template, code):
        try:
            state["notifier"].sms(phone, template, {"code": code})
        except httpx.HTTPError:
            raise HTTPException(status_code=502, detail="could not send the code, try again")

    def service_caller(authorization: str = Header(default="")):
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer":
            for known, name in state["tokens"].items():
                if hmac.compare_digest(known, token):
                    return name
        raise HTTPException(status_code=401, detail="unauthorised")

    @app.get("/internal/customers/{customer_id}/devices")
    def devices(customer_id: str, caller: str = Depends(service_caller)):
        with state["pool"].connection() as conn:
            rows = conn.execute("SELECT device_id, platform, app_version, first_seen, last_seen FROM devices WHERE customer_id = %s ORDER BY first_seen",
                                (customer_id,)).fetchall()
        return {"devices": [dict(zip(("device_id", "platform", "app_version", "first_seen", "last_seen"), r)) for r in rows]}

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.post("/v1/auth/login")
    def login(body: Login, request: Request, x_device_id: str = Header(default="unknown")):
        try:
            tokens = state["keycloak"].password_grant(body.username, body.password)
        except InvalidCredentials:
            auth_event("LOGIN_FAILED", request, body.username, device_id=x_device_id)
            raise HTTPException(status_code=401, detail="invalid username or password")
        token_claims = claims(tokens["access_token"])
        user = {"username": body.username, "customer_id": token_claims.get("customer_id"), "user_id": token_claims["sub"]}
        challenge_id, code = state["challenges"].create("login", user, x_device_id, client_ip(request), tokens)
        send_code(body.username, "otp_login", code)
        return {"challenge_id": challenge_id, "channel": "sms", "destination": masked(body.username), "expires_in": 300}

    @app.post("/v1/auth/login/verify")
    def verify_login(body: Verify, request: Request, x_device_id: str = Header(default="unknown"),
                     x_device_platform: str = Header(default=None), x_app_version: str = Header(default=None)):
        try:
            user, tokens = state["challenges"].verify(body.challenge_id, "login", body.code)
        except ChallengeError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        auth_event("LOGIN_SUCCESS", request, user["username"], user["customer_id"], x_device_id)
        register_device(user["customer_id"], x_device_id, x_device_platform, x_app_version, request, user["username"])
        return token_response(tokens)

    @app.post("/v1/auth/token/refresh")
    def refresh(body: Refresh):
        try:
            return token_response(state["keycloak"].refresh(body.refresh_token))
        except InvalidCredentials:
            raise HTTPException(status_code=401, detail="session expired")

    @app.post("/v1/auth/logout", status_code=204)
    def logout(body: Refresh):
        state["keycloak"].logout(body.refresh_token)
        return Response(status_code=204)

    @app.post("/v1/auth/recovery", status_code=202)
    def start_recovery(body: Recovery, request: Request, x_device_id: str = Header(default="unknown")):
        user = state["keycloak"].find_user(body.username)
        if user is None:
            return {"challenge_id": str(uuid.uuid4()), "channel": "sms", "expires_in": 300}
        challenge_id, code = state["challenges"].create("recovery", user, x_device_id, client_ip(request))
        send_code(user["username"], "otp_recovery", code)
        return {"challenge_id": challenge_id, "channel": "sms", "expires_in": 300}

    @app.post("/v1/auth/recovery/verify")
    def finish_recovery(body: RecoveryVerify, request: Request, x_device_id: str = Header(default="unknown"),
                        x_device_platform: str = Header(default=None), x_app_version: str = Header(default=None)):
        try:
            user, _ = state["challenges"].verify(body.challenge_id, "recovery", body.code)
        except ChallengeError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        try:
            state["keycloak"].reset_password(user["user_id"], body.new_password)
        except PasswordRejected as exc:
            raise HTTPException(status_code=422, detail=f"password not accepted: {exc}")
        auth_event("OTP_RESET", request, user["username"], user["customer_id"], x_device_id)
        try:
            state["notifier"].sms(user["username"], "password_changed")
        except httpx.HTTPError:
            pass
        tokens = state["keycloak"].password_grant(user["username"], body.new_password)
        auth_event("LOGIN_SUCCESS", request, user["username"], user["customer_id"], x_device_id)
        register_device(user["customer_id"], x_device_id, x_device_platform, x_app_version, request, user["username"])
        return token_response(tokens)

    return app


app = create_app()
