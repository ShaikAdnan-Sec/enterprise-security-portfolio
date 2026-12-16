import csv
import datetime as dt
import os
import re
import ssl
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

import httpx
import pymssql
from bs4 import BeautifulSoup

BASE = "https://localhost:8443"
LOGIN = "https://localhost:9443"
CA = os.environ.get("CA_FILE", "/pki/ca.crt")
SECRETS = Path(os.environ.get("SECRETS_DIR", "/secrets"))
SAS_URL = os.environ.get("SETTLEMENT_STORAGE_SAS_URL", "")
TOKEN = re.compile(r'name="__RequestVerificationToken" type="hidden" value="([^"]+)"')


def tls() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=CA)


@dataclass(frozen=True)
class Person:
    username: str
    password: str
    name: str
    role: str
    active: bool


def people() -> list[Person]:
    with open(SECRETS / "staff-credentials.csv", newline="", encoding="utf-8") as f:
        return [Person(r["username"], r["password"], r["name"], r["role"], r["active"] == "true") for r in csv.DictReader(f)]


def soup(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.text, "html.parser")


class Session:
    def __init__(self):
        self.http = httpx.Client(verify=tls(), follow_redirects=False, timeout=60, trust_env=False)

    def get(self, path: str) -> httpx.Response:
        return self.http.get(urllib.parse.urljoin(BASE, path))

    def follow(self, response: httpx.Response, limit: int = 10) -> httpx.Response:
        for _ in range(limit):
            if response.status_code not in (301, 302, 303, 307):
                return response
            response = self.http.get(urllib.parse.urljoin(str(response.url), response.headers["location"]))
        raise AssertionError("too many redirects")

    def sign_in(self, person: Person, password: str | None = None) -> httpx.Response:
        page = self.follow(self.get("/"))
        form = soup(page).find("form", id="kc-form-login")
        assert form, f"expected the sign-in page, got {page.status_code} at {page.url}"
        return self.follow(self.http.post(form["action"], data={"username": person.username, "password": password or person.password}))

    def post(self, path: str, data: dict, page: str | None = None, token: bool = True) -> httpx.Response:
        payload = dict(data)
        if token:
            source = self.get(page or path.split("?")[0])
            match = TOKEN.search(source.text)
            assert match, f"no anti-forgery token on {page or path}: {source.status_code}"
            payload["__RequestVerificationToken"] = match.group(1)
        return self.http.post(urllib.parse.urljoin(BASE, path), data=payload)

    def act(self, path: str, data: dict, page: str | None = None) -> str:
        response = self.follow(self.post(path, data, page))
        node = soup(response).select_one(".flash")
        assert node, f"no message after {path}: {response.status_code} {response.url}"
        return node.get_text(" ", strip=True)


def query(sql: str, params: tuple = (), user: str = "settlement_owner", secret: str = "SETTLEMENT_OWNER_PASSWORD") -> list[tuple]:
    with pymssql.connect(server="sqlserver", user=user, password=os.environ[secret], database="settlement", tds_version="7.4", encryption="require", autocommit=True) as conn:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def storage(method: str, path: str = "", params: dict | None = None, content: bytes | None = None, url: str | None = None) -> httpx.Response:
    base, _, sas = (url or SAS_URL).partition("?")
    query_string = "&".join(filter(None, [urllib.parse.urlencode(params or {}), sas]))
    headers = {"x-ms-blob-type": "BlockBlob"} if content is not None else {}
    return httpx.request(method, f"{base}{'/' + path if path else ''}?{query_string}", headers=headers, content=content, verify=tls(), trust_env=False, timeout=30)


def capture_file(day: dt.date, lines: list[tuple[str, str, str, str]], start: int = 9_000_000) -> bytes:
    rows = [f"D,OPX{day:%y%m%d}-{start + i:07d},{m},{k},{c},{a}" for i, (m, k, c, a) in enumerate(lines)]
    cents = sum(round(float(a) * 100) for *_, a in lines)
    return ("\n".join([f"H,ORVESSAPAY,{day.isoformat()}", *rows, f"T,{len(rows)},{cents // 100}.{cents % 100:02d}"]) + "\n").encode()


def balance(code: str) -> float:
    return float(query("SELECT COALESCE(SUM(amount), 0) FROM stl.balance_entries WHERE merchant_code = %s", (code,))[0][0])
