import csv
import os
import re
import socket
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import httpx

API = os.environ.get("ORVESSAPAY_API_URL", "http://localhost:8080").rstrip("/")
MERCHANT = os.environ.get("ORVESSAPAY_MERCHANT_URL", "http://localhost:8081").rstrip("/")
TELCO = os.environ.get("TELCO_URL", "http://localhost:8090").rstrip("/")
KYC = os.environ.get("KYC_URL", "http://localhost:8104").rstrip("/")
SECRETS = Path(os.environ.get("SECRETS_DIR", ".lab/secrets"))
CODE = re.compile(r"\b(\d{6})\b")


class PasswordChanged(AssertionError):
    pass


@dataclass
class Customer:
    customer_id: str
    username: str
    password: str
    device: str = ""

    @property
    def sim(self):
        return "sim-" + self.username.lstrip("+")


def read_secret(name):
    with open(SECRETS / name, newline="") as f:
        return list(csv.DictReader(f))


def inbox(sim):
    return httpx.get(f"{TELCO}/v1/sims/{sim}/messages", timeout=10).json()["messages"]


def wait_for_code(sim, seen, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        messages = inbox(sim)
        for message in messages[seen:]:
            match = CODE.search(message["body"])
            if match:
                return match.group(1)
        time.sleep(0.3)
    raise AssertionError(f"no code reached {sim}")


def wait_until_named(name, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            return socket.getaddrinfo(name, None)
        except socket.gaierror:
            time.sleep(3)
    raise AssertionError(f"the name {name} was not published within {timeout} seconds")


def headers(token=None, device=None):
    result = {"X-Device-Id": device or "e2e-" + uuid.uuid4().hex[:12], "X-Device-Platform": "Android", "X-App-Version": "5.9.8"}
    if token:
        result["Authorization"] = f"Bearer {token}"
    return result


def login(customer, sim=None, device=None):
    sim = sim or customer.sim
    device = device or customer.device or "e2e-" + uuid.uuid4().hex[:12]
    seen = len(inbox(sim))
    started = httpx.post(f"{API}/v1/auth/login", json={"username": customer.username, "password": customer.password},
                         headers=headers(device=device), timeout=30)
    if started.status_code == 401:
        raise PasswordChanged(customer.customer_id)
    assert started.status_code == 200, started.text
    code = wait_for_code(sim, seen)
    verified = httpx.post(f"{API}/v1/auth/login/verify", json={"challenge_id": started.json()["challenge_id"], "code": code},
                          headers=headers(device=device), timeout=30)
    assert verified.status_code == 200, verified.text
    return verified.json()["access_token"]


class Session:
    def __init__(self, customer, token):
        self.customer = customer
        self.token = token
        self.http = httpx.Client(base_url=API, timeout=30, headers=headers(token, customer.device))

    def get(self, path, **kwargs):
        return self.http.get(path, **kwargs)

    def post(self, path, **kwargs):
        return self.http.post(path, **kwargs)

    def me(self):
        return self.get("/v1/me").json()

    def balance(self):
        return self.get("/v1/wallet").json()["balance"]

    def top_up(self, amount):
        response = self.post("/v1/topups", json={"amount": amount, "method": "FPX"})
        assert response.status_code == 201, response.text
        assert response.json()["status"] == "SUCCESS", response.json()
        return response.json()
