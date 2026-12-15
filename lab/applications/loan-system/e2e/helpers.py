import csv
import datetime as dt
import os
import random
import re
import ssl
from dataclasses import dataclass
from pathlib import Path

import httpx
import pymssql
from bs4 import BeautifulSoup

BASE = os.environ.get("LMS_URL", "https://lms.sendera.local:8443")
CA = os.environ.get("LMS_CA", "/caddy-data/caddy/pki/authorities/local/root.crt")
SECRETS = Path(os.environ.get("SECRETS_DIR", "/secrets"))
BUREAU = os.environ.get("BUREAU_URL", "http://bureau:8000")
TOKEN = re.compile(r'name="__RequestVerificationToken" type="hidden" value="([^"]+)"')


def tls() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=CA)


@dataclass(frozen=True)
class StaffMember:
    username: str
    password: str
    role: str
    branch: str
    active: bool
    display_name: str


def load_staff() -> list[StaffMember]:
    with open(SECRETS / "staff-credentials.csv", newline="", encoding="utf-8") as f:
        return [StaffMember(r["username"], r["password"], r["role"], r["branch"], r["active"] == "true", r["display_name"]) for r in csv.DictReader(f)]


OPEN: list["Session"] = []


class Session:
    def __init__(self, member: StaffMember | None = None):
        OPEN.append(self)
        self.member = member
        self.http = httpx.Client(base_url=BASE, verify=tls(), follow_redirects=False, timeout=30, trust_env=False)
        self.last: httpx.Response | None = None

    def close(self):
        self.http.close()

    def get(self, path: str, **kw) -> httpx.Response:
        self.last = self.http.get(path, **kw)
        return self.last

    def token(self, path: str) -> str:
        page = self.get(path)
        assert page.status_code == 200, f"GET {path} returned {page.status_code}"
        match = TOKEN.search(page.text)
        assert match, f"no anti-forgery token on {path}"
        return match.group(1)

    def post(self, path: str, data: dict, form_page: str | None = None, token: bool = True) -> httpx.Response:
        payload = dict(data)
        if token:
            payload["__RequestVerificationToken"] = self.token(form_page or path.split("?")[0])
        self.last = self.http.post(path, data=payload)
        return self.last

    def follow(self, response: httpx.Response) -> httpx.Response:
        assert response.status_code in (302, 303), f"expected a redirect, got {response.status_code}: {response.text[:400]}"
        return self.get(response.headers["location"])

    def login(self, member: StaffMember) -> httpx.Response:
        self.member = member
        return self.post("/Login", {"Username": member.username, "Password": member.password})


def soup(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.text, "html.parser")


def flash(response: httpx.Response) -> str:
    node = soup(response).select_one(".flash")
    return node.get_text(" ", strip=True) if node else ""


def database():
    return pymssql.connect(server=os.environ.get("LMS_DB_HOST", "sqlserver"), user="lms_owner", password=os.environ["LMS_OWNER_PASSWORD"],
                           database="lms", tds_version="7.4", encryption="require", autocommit=True)


def query(sql: str, params: tuple = ()) -> list[tuple]:
    with database() as conn:
        cur = conn.cursor()
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else []


def bureau_report(mykad: str) -> dict:
    response = httpx.post(f"{BUREAU}/v1/reports", json={"mykad": mykad, "consent_reference": "TEST-PROBE"},
                          headers={"Authorization": f"Bearer {os.environ['BUREAU_API_KEY']}"}, trust_env=False, timeout=10, verify=tls())
    response.raise_for_status()
    return response.json()


def fresh_mykad(rng: random.Random, minimum_score: int = 0, maximum_score: int = 1000, maximum_commitments: float = 400) -> str:
    taken = {r[0] for r in query("SELECT mykad FROM lms.borrowers")}
    for _ in range(2000):
        dob = dt.date(rng.randint(1965, 2000), rng.randint(1, 12), rng.randint(1, 28))
        value = f"{dob:%y%m%d}-13-{rng.randrange(0, 10000):04d}"
        if value in taken:
            continue
        report = bureau_report(value)
        if minimum_score <= report["score"] <= maximum_score and report["monthly_commitments"] <= maximum_commitments:
            return value
    raise AssertionError(f"no MyKad with a bureau score between {minimum_score} and {maximum_score} in 2000 tries")


def create_borrower(session: Session, rng: random.Random, minimum_score: int = 640, **overrides) -> int:
    town = {"KCH-HQ": "Kuching", "SBW-BR": "Sibu", "MYY-BR": "Miri", "BTU-BR": "Bintulu", "SAM-BR": "Sri Aman"}[session.member.branch]
    name = overrides.pop("name", f"Test Borrower {rng.randrange(10**6)}")
    data = {
        "Input.FullName": name, "Input.Mykad": fresh_mykad(rng, minimum_score), "Input.Phone": f"013-{rng.randrange(1000000, 9999999)}",
        "Input.Email": "", "Input.AddressLine": "No. 12, Jalan Pasar", "Input.Town": town, "Input.BusinessName": f"Kedai Runcit {name.split()[-1]}",
        "Input.BusinessType": "Sundry shop", "Input.SsmNumber": "", "Input.MonthlyIncome": "6000", "Input.MonthlyExpenses": "2500",
        "Input.BankName": "Maybank", "Input.BankAccount": "".join(str(rng.randrange(10)) for _ in range(12)), "Input.BankAccountHolder": name,
    }
    data.update(overrides)
    response = session.post("/Borrowers/New", data)
    assert response.status_code == 302, response.text[:600]
    return int(response.headers["location"].rsplit("/", 1)[1])


def create_loan(session: Session, borrower_id: int, amount: int, product: str = "MBU", term: int = 12) -> int:
    response = session.post(f"/Loans/New?borrowerId={borrower_id}", {"BorrowerId": str(borrower_id), "ProductCode": product, "Amount": str(amount),
                                                                     "TermMonths": str(term), "Purpose": "Stock for the festive season", "Collateral": ""},
                            form_page=f"/Loans/New?borrowerId={borrower_id}")
    assert response.status_code == 302, response.text[:800]
    return int(response.headers["location"].rsplit("/", 1)[1])


def loan_action(session: Session, loan_id: int, handler: str, data: dict | None = None) -> httpx.Response:
    return session.post(f"/Loans/{loan_id}?handler={handler}", data or {}, form_page=f"/Loans/{loan_id}")


def loan_row(loan_id: int) -> dict:
    cols = ["status", "created_by", "approved_by", "assessed_by", "route", "branch_code", "paid_to_account", "disbursed_on", "bureau_report_id"]
    row = query(f"SELECT {', '.join(cols)} FROM lms.loans WHERE id = %s", (loan_id,))[0]
    return dict(zip(cols, row))


def user_id(username: str) -> int:
    return query("SELECT id FROM lms.app_users WHERE username = %s", (username,))[0][0]


def approve_fast_track(officer: Session, finance: Session, loan_id: int) -> None:
    officer.follow(loan_action(officer, loan_id, "Submit", {"Consent": "true"}))
    assert "Loan approved" in flash(officer.follow(loan_action(officer, loan_id, "Approve", {"Note": ""})))
    response = finance.post("/Disbursements", {"ids": str(loan_id)})
    assert "Batch created" in flash(finance.follow(response))
