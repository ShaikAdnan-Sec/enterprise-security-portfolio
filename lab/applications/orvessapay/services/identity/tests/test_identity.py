import base64
import json
import logging
import secrets

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from app.challenges import MAX_ATTEMPTS, Sealer
from app.keycloak import InvalidCredentials, Keycloak, PasswordRejected
from app.main import create_app, masked

PHONE = "+60012345678"
PASSWORD = secrets.token_urlsafe(12)
NEW_PASSWORD = secrets.token_urlsafe(12)
KEY = base64.b64encode(b"k" * 32).decode()


class FakeKeycloak:
    def __init__(self):
        self.passwords = {PHONE: PASSWORD}
        self.resets = []

    def _tokens(self, username):
        access = jwt.encode({"sub": "kc-1", "customer_id": "C0000001", "preferred_username": username}, "x", algorithm="HS256")
        return {"access_token": access, "refresh_token": f"refresh-{username}", "expires_in": 900}

    def password_grant(self, username, password):
        if self.passwords.get(username) != password:
            raise InvalidCredentials()
        return self._tokens(username)

    def refresh(self, token):
        if not token.startswith("refresh-"):
            raise InvalidCredentials()
        return self._tokens(token.removeprefix("refresh-"))

    def logout(self, token):
        pass

    def find_user(self, username):
        if username not in self.passwords:
            return None
        return {"user_id": "kc-1", "username": username, "customer_id": "C0000001"}

    def reset_password(self, user_id, password):
        if len(password) < 8:
            raise PasswordRejected("invalidPasswordMinLengthMessage")
        self.resets.append(password)
        self.passwords[PHONE] = password


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def sms(self, to, template, params=None):
        self.sent.append((to, template, params or {}))

    def last_code(self):
        return [p["code"] for _, _, p in self.sent if "code" in p][-1]


@pytest.fixture
def stack(pool):
    keycloak, notifier = FakeKeycloak(), FakeNotifier()
    app = create_app(pool=pool, keycloak=keycloak, notifier=notifier, sealer=Sealer(KEY), tokens={"office-token": "back-office"})
    with TestClient(app) as client:
        yield client, keycloak, notifier, pool


def login(client, password=PASSWORD, device="dev-1"):
    return client.post("/v1/auth/login", json={"username": PHONE, "password": password},
                       headers={"X-Device-Id": device, "X-Forwarded-For": "192.0.2.10"})


def auth_events(caplog):
    return [r.fields for r in caplog.records if getattr(r, "fields", None) and r.getMessage() == "auth_event"]


def test_login_needs_the_sms_code_before_tokens_are_issued(stack, caplog):
    client, _, notifier, _ = stack
    caplog.set_level(logging.INFO)
    started = login(client)
    assert started.status_code == 200
    assert "access_token" not in started.json()
    assert started.json()["destination"] == masked(PHONE)
    assert notifier.sent[0][:2] == (PHONE, "otp_login")
    verified = client.post("/v1/auth/login/verify", json={"challenge_id": started.json()["challenge_id"], "code": notifier.last_code()},
                           headers={"X-Device-Id": "dev-1", "X-Device-Platform": "Android"})
    assert verified.status_code == 200
    assert verified.json()["refresh_token"] == f"refresh-{PHONE}"
    events = [e["event_type"] for e in auth_events(caplog)]
    assert events == ["LOGIN_SUCCESS", "NEW_DEVICE_REGISTERED"]


def test_wrong_password_is_logged_as_a_failed_login(stack, caplog):
    client, *_ = stack
    caplog.set_level(logging.INFO)
    assert login(client, password="wrong").status_code == 401
    event = auth_events(caplog)[0]
    assert event["event_type"] == "LOGIN_FAILED"
    assert event["ip"] == "192.0.2.10"
    assert event["username"] == PHONE


def test_a_code_works_once_and_locks_after_repeated_wrong_guesses(stack):
    client, _, notifier, _ = stack
    challenge = login(client).json()["challenge_id"]
    code = notifier.last_code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(MAX_ATTEMPTS):
        assert client.post("/v1/auth/login/verify", json={"challenge_id": challenge, "code": wrong}).status_code == 400
    assert client.post("/v1/auth/login/verify", json={"challenge_id": challenge, "code": code}).status_code == 400
    second = login(client).json()["challenge_id"]
    code = notifier.last_code()
    assert client.post("/v1/auth/login/verify", json={"challenge_id": second, "code": code}).status_code == 200
    assert client.post("/v1/auth/login/verify", json={"challenge_id": second, "code": code}).status_code == 400


def test_tokens_held_during_the_challenge_are_encrypted_and_cleared(stack):
    client, _, notifier, pool = stack
    challenge = login(client).json()["challenge_id"]
    with pool.connection() as conn:
        sealed = bytes(conn.execute("SELECT sealed_tokens FROM otp_challenges").fetchone()[0])
    assert b"refresh-" not in sealed
    client.post("/v1/auth/login/verify", json={"challenge_id": challenge, "code": notifier.last_code()})
    with pool.connection() as conn:
        assert conn.execute("SELECT sealed_tokens FROM otp_challenges").fetchone()[0] is None


def test_recovery_by_sms_resets_the_password_and_signs_in_a_new_device(stack, caplog):
    client, keycloak, notifier, _ = stack
    caplog.set_level(logging.INFO)
    started = client.post("/v1/auth/recovery", json={"username": PHONE}, headers={"X-Device-Id": "dev-9"})
    assert started.status_code == 202
    assert notifier.sent[-1][:2] == (PHONE, "otp_recovery")
    finished = client.post("/v1/auth/recovery/verify",
                           json={"challenge_id": started.json()["challenge_id"], "code": notifier.last_code(), "new_password": NEW_PASSWORD},
                           headers={"X-Device-Id": "dev-9"})
    assert finished.status_code == 200
    assert keycloak.resets == [NEW_PASSWORD]
    assert ("password_changed" in [t for _, t, _ in notifier.sent])
    assert [e["event_type"] for e in auth_events(caplog)] == ["OTP_RESET", "LOGIN_SUCCESS", "NEW_DEVICE_REGISTERED"]


def test_recovery_does_not_reveal_whether_an_account_exists(stack):
    client, _, notifier, _ = stack
    response = client.post("/v1/auth/recovery", json={"username": "+60099999999"})
    assert response.status_code == 202
    assert set(response.json()) == {"challenge_id", "channel", "expires_in"}
    assert notifier.sent == []


def test_refresh_and_rejected_password(stack):
    client, _, notifier, _ = stack
    assert client.post("/v1/auth/token/refresh", json={"refresh_token": f"refresh-{PHONE}"}).status_code == 200
    assert client.post("/v1/auth/token/refresh", json={"refresh_token": "bogus"}).status_code == 401
    started = client.post("/v1/auth/recovery", json={"username": PHONE}).json()
    short = client.post("/v1/auth/recovery/verify", json={"challenge_id": started["challenge_id"], "code": notifier.last_code(), "new_password": "short"})
    assert short.status_code == 422


def test_sealer_round_trip_is_bound_to_the_challenge():
    sealer = Sealer(KEY)
    blob = sealer.seal({"a": 1}, "challenge-1")
    assert sealer.open(blob, "challenge-1") == {"a": 1}
    with pytest.raises(Exception):
        sealer.open(blob, "challenge-2")
    assert json.dumps({"a": 1}).encode() not in blob


def test_back_office_can_list_a_customers_devices(stack):
    client, _, notifier, _ = stack
    challenge = login(client, device="dev-77").json()["challenge_id"]
    client.post("/v1/auth/login/verify", json={"challenge_id": challenge, "code": notifier.last_code()}, headers={"X-Device-Id": "dev-77"})
    assert client.get("/internal/customers/C0000001/devices").status_code == 401
    devices = client.get("/internal/customers/C0000001/devices", headers={"Authorization": "Bearer office-token"}).json()["devices"]
    assert [d["device_id"] for d in devices] == ["dev-77"]


@pytest.mark.parametrize("path,body", [
    ("/v1/auth/login", {"username": PHONE, "password": PASSWORD}),
    ("/v1/auth/token/refresh", {"refresh_token": "refresh-1"}),
    ("/v1/auth/logout", {"refresh_token": "refresh-1"}),
    ("/v1/auth/recovery", {"username": PHONE}),
])
@pytest.mark.parametrize("problem", [httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError])
def test_every_sign_in_route_says_so_when_keycloak_does_not_answer(pool, path, body, problem):
    def no_answer(request):
        raise problem("no answer", request=request)

    silent = Keycloak("http://keycloak", "orvessapay", "identity-service", "x", client=httpx.Client(transport=httpx.MockTransport(no_answer)))
    with TestClient(create_app(pool, silent, FakeNotifier(), Sealer(KEY), {})) as client:
        response = client.post(path, json=body)
    assert response.status_code == 503
    assert response.json() == {"detail": "sign-in is temporarily unavailable"}
