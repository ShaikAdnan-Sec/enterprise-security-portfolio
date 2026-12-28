import argparse
import csv
import hashlib
import io
import json
import os
import random
import re
import secrets
import sys
import time
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import boto3
import httpx
import psycopg

HERE = Path(__file__).resolve().parent
BANKS = {"MY": ["Maybank", "CIMB Bank", "Public Bank", "RHB Bank", "Hong Leong Bank", "AmBank", "Bank Islam", "Bank Rakyat"],
         "SG": ["DBS Bank", "OCBC Bank", "UOB"]}
STAFF_ROLES = {"Customer Support": "support-agent", "Fraud Operations": "fraud-analyst", "Compliance": "kyc-reviewer"}
SYSTEM_WALLETS = ("FUNDING-CARD", "FUNDING-FPX", "FUNDING-PAYNOW", "PROMO", "BANK", "LENDING", "MIGRATION")
WORDS = ["sayang", "kucing", "rumah", "bunga", "malaysia", "selamat", "nasi", "lemak", "durian", "harimau", "merdeka", "cinta",
         "bintang", "pantai", "kopi", "teh", "langit", "hujan", "singapore", "orchid", "dragon", "lucky", "sunshine", "manchester"]


TICKETS = [
    ("Top-up not received", "I topped up {amount} by FPX this morning and my bank shows it taken, but my wallet does not.",
     "Thank you for waiting. The top-up reached your wallet after the bank's delay; you should see it now."),
    ("Charged twice", "The merchant charged me twice for the same order, {amount} each time.",
     "We checked the two payments and refunded the second one to your wallet."),
    ("Verification taking long", "I uploaded my MyKad three days ago and my verification is still pending.",
     "Your documents are approved and your wallet now has Full verification."),
    ("Wrong recipient", "I sent {amount} to the wrong number by mistake. Can you get it back?",
     "We contacted the recipient, who has returned the money to you."),
    ("Cannot sign in", "The sign-in code never arrives on my phone.",
     "Your operator had a delay delivering messages. Please try again now; the codes should arrive."),
    ("Cashback missing", "I paid at three shops last month but did not get cashback.",
     "Cashback is claimed in Rewards once a month. Your claim for last month is now credited."),
    ("Withdrawal delayed", "My withdrawal of {amount} to my bank has not arrived after two days.",
     "The bank has confirmed the transfer; it should show in your account today."),
    ("Close my account", "Please close my account, I am moving overseas.",
     "Your account is closed. Thank you for using OrvessaPay."),
]


def minor(value):
    return int((Decimal(value) * 100).to_integral_value()) if value not in ("", None) else None


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def copy_rows(conn, table, columns, rows):
    with conn.cursor().copy(f"COPY {table} ({', '.join(columns)}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)


def wait_for(url, attempts=90):
    for _ in range(attempts):
        try:
            if httpx.get(url, timeout=5).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(2)
    raise SystemExit(f"{url} did not become ready")


def human_password(rng):
    while True:
        candidate = human_candidate(rng)
        if len(candidate) >= 8:
            return candidate


def human_candidate(rng):
    word = rng.choice(WORDS)
    style = rng.randrange(4)
    if style == 0:
        return word.capitalize() + str(rng.randrange(1000, 9999))
    if style == 1:
        return word + str(rng.choice([123, 1234, 2024, 2025, 2026, 99])) + rng.choice(["!", "@", ""])
    if style == 2:
        return word.capitalize() + "@" + str(rng.randrange(10, 99)) + rng.choice(WORDS)[:3]
    return rng.choice(WORDS).capitalize() + rng.choice(WORDS) + str(rng.randrange(1, 99))


def pdf_specimen(customer, document_type):
    lines = [
        "SYNTHETIC KYC SPECIMEN - NOT A REAL IDENTITY DOCUMENT",
        f"Document type: {document_type}",
        f"Name: {customer['full_name']}",
        f"Identity number: {customer['national_id']}",
        f"Date of birth: {customer['date_of_birth']}",
        f"OrvessaPay customer: {customer['customer_id']}",
    ]
    text = "BT /F1 12 Tf 50 780 Td 16 TL " + " ".join(
        "(" + line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") '" for line in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.7\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1"))
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        out.write(f"{offset:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def otp_credential(secret):
    return {"type": "otp", "userLabel": "Authenticator app", "secretData": json.dumps({"value": secret}),
            "credentialData": json.dumps({"subType": "totp", "digits": 6, "counter": 0, "period": 30, "algorithm": "HmacSHA1"})}


class Loader:
    def __init__(self, data_dir, secrets_dir, seed, workforce_dir=None):
        self.workforce = Path(workforce_dir) if workforce_dir else None
        self.data = Path(data_dir)
        self.secrets = Path(secrets_dir)
        self.rng = random.Random(seed)
        self.customers = read(self.data / "customers.csv")
        self.merchants = read(self.data / "merchants.csv")
        self.by_id = {c["customer_id"]: c for c in self.customers}
        self.currencies = sorted({c["currency"] for c in self.customers} | {m["currency"] for m in self.merchants})

    def db(self, name):
        return psycopg.connect(os.environ[f"{name.upper()}_DATABASE_URL"])

    def already_loaded(self):
        with self.db("wallet") as conn:
            return conn.execute("SELECT count(*) FROM customers").fetchone()[0] > 0

    def wallet(self):
        cards = read(self.data / "cards.csv")
        with self.db("wallet") as conn:
            copy_rows(conn, "customers", ["customer_id", "full_name", "given_name", "family_name", "gender", "date_of_birth", "country", "city",
                                          "national_id", "phone", "email", "signup_date", "kyc_level", "wallet_id", "currency", "bnpl_eligible", "status"],
                      ([c["customer_id"], c["full_name"], c["given_name"], c["family_name"], c["gender"], c["date_of_birth"], c["country"], c["city"],
                        c["national_id"], c["phone"], c["email"], c["signup_date"], c["kyc_level"], c["wallet_id"], c["currency"],
                        c["bnpl_eligible"] == "True", c["status"]] for c in self.customers))
            copy_rows(conn, "cards", ["card_id", "customer_id", "token", "bin", "last4", "expiry"],
                      ([k["card_id"], k["customer_id"], k["token"], k["bin"], k["last4"], k["expiry"]] for k in cards if k["source"] == "customer"))
        print(f"wallet: {len(self.customers)} customers")

    def ledger(self):
        transactions = read(self.data / "transactions.csv")
        transactions.sort(key=lambda t: t["tx_id"])
        wallets = {}
        for c in self.customers:
            wallets[c["wallet_id"]] = ["customer", c["customer_id"], c["currency"], c["kyc_level"], False]
        for m in self.merchants:
            wallets["W" + m["merchant_id"]] = ["merchant", m["merchant_id"], m["currency"], None, False]
        for currency in self.currencies:
            for kind in SYSTEM_WALLETS:
                wallets[f"SYS-{kind}-{currency}"] = ["system", kind, currency, None, True]

        balance = defaultdict(int)
        opened = set()
        rows, entries = [], []

        def open_wallet(wallet_id, before, when, currency):
            if wallet_id in opened or wallets[wallet_id][0] != "customer":
                return
            opened.add(wallet_id)
            if before:
                tx_id = f"MG{len(opened):010d}"
                rows.append([tx_id, "OPENING_BALANCE", "SUCCESS", None, before, currency, f"SYS-MIGRATION-{currency}", wallet_id, "SYSTEM",
                             "migration", None, "loader", "{}", None, before, when])
                balance[f"SYS-MIGRATION-{currency}"] -= before
                balance[wallet_id] += before
                entries.append([tx_id, f"SYS-MIGRATION-{currency}", -before, balance[f"SYS-MIGRATION-{currency}"], when])
                entries.append([tx_id, wallet_id, before, before, when])

        for t in transactions:
            currency, kind = t["currency"], t["type"]
            own = t["wallet_id"]
            if kind == "TOPUP":
                debit, credit = f"SYS-FUNDING-{t['method']}-{currency}", own
            elif kind in ("MERCHANT_PAYMENT", "BILL_PAYMENT"):
                debit, credit = own, "W" + t["counterparty_id"]
            elif kind == "P2P_TRANSFER":
                debit, credit = own, self.by_id[t["counterparty_id"]]["wallet_id"]
            elif kind == "PROMO_CASHBACK":
                debit, credit = f"SYS-PROMO-{currency}", own
            elif kind == "WITHDRAWAL":
                debit, credit = own, f"SYS-BANK-{currency}"
            elif kind == "BNPL_REPAYMENT":
                debit, credit = own, f"SYS-LENDING-{currency}"
            else:
                continue
            amount = minor(t["amount"])
            own_before = minor(t["balance_before"])
            open_wallet(own, own_before, t["timestamp"], currency)
            if kind == "P2P_TRANSFER":
                open_wallet(credit, minor(t["counterparty_balance_before"]), t["timestamp"], currency)
            context = {k: t[k] for k in ("device_id", "ip", "card_id") if t[k]}
            context["customer_id"] = t["customer_id"]
            if t["counterparty_type"] in ("CUSTOMER", "MERCHANT"):
                context["counterparty_id"] = t["counterparty_id"]
            debit_after = credit_after = None
            if t["status"] == "SUCCESS":
                balance[debit] -= amount
                balance[credit] += amount
                debit_after, credit_after = balance[debit], balance[credit]
                entries.append([t["tx_id"], debit, -amount, debit_after, t["timestamp"]])
                entries.append([t["tx_id"], credit, amount, credit_after, t["timestamp"]])
            rows.append([t["tx_id"], kind, t["status"], t["failure_reason"] or None, amount, currency, debit, credit, t["method"], "",
                         None, "history", json.dumps(context), debit_after, credit_after, t["timestamp"]])

        with self.db("ledger") as conn:
            copy_rows(conn, "wallets", ["wallet_id", "owner_type", "owner_id", "currency", "kyc_level", "allow_negative", "balance_minor"],
                      ([wid, v[0], v[1], v[2], v[3], v[4], balance[wid]] for wid, v in wallets.items()))
            copy_rows(conn, "transactions", ["tx_id", "type", "status", "failure_reason", "amount_minor", "currency", "debit_wallet", "credit_wallet",
                                             "method", "reference", "idempotency_key", "caller", "context", "debit_balance_after",
                                             "credit_balance_after", "created_at"], rows)
            copy_rows(conn, "entries", ["tx_id", "wallet_id", "amount_minor", "balance_after", "created_at"], entries)
            last = max((int(t["tx_id"][2:]) for t in transactions), default=0)
            conn.execute("SELECT setval('tx_seq', %s)", (last,))
            mismatched = conn.execute("""SELECT count(*) FROM wallets w LEFT JOIN (SELECT wallet_id, sum(amount_minor) total FROM entries GROUP BY wallet_id) e
                                         USING (wallet_id) WHERE w.balance_minor <> coalesce(e.total, 0)""").fetchone()[0]
            negative = conn.execute("SELECT count(*) FROM wallets WHERE owner_type <> 'system' AND balance_minor < 0").fetchone()[0]
        if mismatched or negative:
            raise SystemExit(f"ledger load inconsistent: {mismatched} wallets differ from their entries, {negative} negative")
        print(f"ledger: {len(wallets)} wallets, {len(rows)} transactions, {len(entries)} entries, reconciled")
        return transactions

    def promotions(self, transactions):
        last_topup = {}
        claims = []
        for t in transactions:
            if t["type"] == "TOPUP" and t["status"] == "SUCCESS":
                last_topup[t["wallet_id"]] = t["tx_id"]
            elif t["type"] == "PROMO_CASHBACK" and t["status"] == "SUCCESS":
                code = "TOPUP5" if t["currency"] == "MYR" else "TOPUP5SG"
                claims.append([code, t["customer_id"], t["wallet_id"], last_topup.get(t["wallet_id"], ""), minor(t["amount"]), t["tx_id"], t["timestamp"]])
        with self.db("promotions") as conn:
            copy_rows(conn, "claims", ["campaign_code", "customer_id", "wallet_id", "topup_tx_id", "amount_minor", "ledger_tx_id", "created_at"], claims)
            conn.execute("UPDATE campaigns c SET spent_minor = coalesce((SELECT sum(amount_minor) FROM claims WHERE campaign_code = c.code), 0)")
        print(f"promotions: {len(claims)} historic claims")

    def merchant(self):
        keys = []
        with self.db("merchant") as conn:
            copy_rows(conn, "merchants", ["merchant_id", "name", "mcc", "mcc_description", "country", "city", "currency", "onboarded", "terminals",
                                          "risk_tier", "wallet_id"],
                      ([m["merchant_id"], m["name"], m["mcc"], m["mcc_description"], m["country"], m["city"], m["currency"], m["onboarded"],
                        int(m["terminals"]), m["risk_tier"], "W" + m["merchant_id"]] for m in self.merchants))
            for m in self.merchants:
                conn.execute("""UPDATE merchants SET payout_bank = %s, payout_account = %s, payout_holder = %s, payout_updated_at = %s,
                                payout_updated_by = 'onboarding' WHERE merchant_id = %s""",
                             (self.rng.choice(BANKS[m["country"]]), f"0000{self.rng.randrange(10**7, 10**8)}{self.rng.randrange(10, 100)}",
                              m["name"] + " Enterprise", m["onboarded"], m["merchant_id"]))
            rows = []
            for m in self.merchants:
                key_id, secret = secrets.token_hex(6), secrets.token_hex(16)
                rows.append([key_id, m["merchant_id"], hashlib.sha256(secret.encode()).hexdigest(), "integration"])
                keys.append({"merchant_id": m["merchant_id"], "api_key": f"opk_live_{key_id}_{secret}"})
            copy_rows(conn, "api_keys", ["key_id", "merchant_id", "secret_hash", "label"], rows)
        self.write_secret("merchant-api-keys.csv", ["merchant_id", "api_key"], keys)
        print(f"merchant: {len(self.merchants)} merchants with API keys")

    def identity(self):
        devices = read(self.data / "devices.csv")
        with self.db("identity") as conn:
            copy_rows(conn, "devices", ["customer_id", "device_id", "platform", "app_version", "first_seen", "last_seen"],
                      ([d["customer_id"], d["device_id"], d["platform"], d["app_version"], d["first_seen"], d["first_seen"]] for d in devices))
        print(f"identity: {len(devices)} devices")

    def support(self):
        import yaml
        articles = yaml.safe_load((HERE / "help-articles.yaml").read_text(encoding="utf-8"))
        with self.db("support") as conn:
            copy_rows(conn, "documents", ["source", "ref", "title", "body"], [("article", a["ref"], a["title"], a["body"]) for a in articles])
        active = [c for c in self.customers if c["status"] == "Active"]
        chosen = self.rng.sample(active, k=max(1, len(active) // 30))
        with self.db("wallet") as conn:
            for customer in chosen:
                subject, question, answer = self.rng.choice(TICKETS)
                status = self.rng.choices(["CLOSED", "ANSWERED", "OPEN"], weights=[7, 2, 1])[0]
                days = self.rng.randint(1, 89)
                amount = f"{customer['currency']} {self.rng.randint(5, 300)}.{self.rng.randint(0, 99):02d}"
                ticket = conn.execute(
                    """INSERT INTO support_tickets (customer_id, subject, status, created_at, updated_at)
                       VALUES (%s, %s, %s, now() - make_interval(days => %s), now() - make_interval(days => %s)) RETURNING ticket_id""",
                    (customer["customer_id"], subject, status, days, max(0, days - 2))).fetchone()[0]
                conn.execute("INSERT INTO ticket_messages (ticket_id, author_type, author, body, created_at) VALUES (%s, 'customer', %s, %s, now() - make_interval(days => %s))",
                             (ticket, customer["customer_id"], question.format(amount=amount), days))
                if status != "OPEN":
                    conn.execute("INSERT INTO ticket_messages (ticket_id, author_type, author, body, created_at) VALUES (%s, 'staff', 'Customer Support', %s, now() - make_interval(days => %s))",
                                 (ticket, answer, max(0, days - 2)))
        print(f"support: {len(articles)} help articles, {len(chosen)} past tickets")

    def kyc(self):
        s3 = boto3.client("s3", endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None)
        for bucket in (os.environ["KYC_BUCKET"], os.environ["EXPORT_BUCKET"]):
            try:
                s3.head_bucket(Bucket=bucket)
            except s3.exceptions.ClientError:
                s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": s3.meta.region_name})
        rows = []
        for c in self.customers:
            if not c["kyc_document_key"]:
                continue
            body = pdf_specimen(c, c["kyc_document_type"])
            s3.put_object(Bucket=os.environ["KYC_BUCKET"], Key=c["kyc_document_key"], Body=body, ContentType="application/pdf",
                          ServerSideEncryption="AES256", Metadata={"customer-id": c["customer_id"]})
            status = "VERIFIED" if c["kyc_verified_date"] else "PENDING"
            rows.append(["D" + c["customer_id"][1:], c["customer_id"], c["kyc_document_type"], c["kyc_document_key"], "application/pdf", len(body),
                         hashlib.sha256(body).hexdigest(), status, c["signup_date"], c["kyc_verified_date"] or None,
                         "onboarding" if c["kyc_verified_date"] else None])
        with self.db("kyc") as conn:
            copy_rows(conn, "documents", ["document_id", "customer_id", "document_type", "object_key", "content_type", "size_bytes", "sha256", "status",
                                          "uploaded_at", "reviewed_at", "reviewer"], rows)
        print(f"kyc: {len(rows)} documents")

    def admin_headers(self):
        base = os.environ["KEYCLOAK_URL"].rstrip("/")
        token = httpx.post(f"{base}/realms/master/protocol/openid-connect/token", data={
            "grant_type": "password", "client_id": "admin-cli", "username": os.environ["KC_ADMIN_USERNAME"],
            "password": os.environ["KC_ADMIN_PASSWORD"]}, timeout=30).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def import_users(self, realm, users, label):
        base = os.environ["KEYCLOAK_URL"].rstrip("/")
        wait_for(f"{base}/realms/{realm}")
        for start in range(0, len(users), 250):
            batch = users[start:start + 250]
            response = httpx.post(f"{base}/admin/realms/{realm}/partialImport", headers=self.admin_headers(), timeout=600,
                                  json={"ifResourceExists": "SKIP", "users": batch})
            if response.status_code != 200:
                raise SystemExit(f"keycloak import into {realm} failed: {response.status_code} {response.text[:300]}")
            print(f"keycloak: {min(start + 250, len(users))}/{len(users)} {label}", flush=True)

    def merchant_users(self):
        users, rows = [], []
        for m in self.merchants:
            username = f"owner@{m['merchant_id'].lower()}.merchant.example"
            password, secret = secrets.token_urlsafe(15), secrets.token_hex(20)
            users.append({"username": username, "email": username, "emailVerified": True, "enabled": True, "firstName": "Owner",
                          "lastName": m["name"], "attributes": {"merchant_id": [m["merchant_id"]]},
                          "credentials": [{"type": "password", "value": password, "temporary": False}, otp_credential(secret)]})
            rows.append({"merchant_id": m["merchant_id"], "username": username, "password": password, "totp_secret": secret})
        self.import_users("orvessapay-merchants", users, "merchant users")
        self.write_secret("merchant-users.csv", ["merchant_id", "username", "password", "totp_secret"], rows)

    def staff_users(self):
        if self.workforce is None:
            return
        employees = {e["employee_id"]: e for e in read(self.workforce / "hr_employees.csv")}
        accounts = json.loads((self.workforce / "directory_plan.json").read_text())["accounts"]
        users, rows = [], []
        for account in accounts:
            employee = employees.get(account["employee_id"])
            if not employee or employee["entity"] != "orvessa" or employee["status"] != "Active" or employee["department"] not in STAFF_ROLES:
                continue
            role = STAFF_ROLES[employee["department"]]
            if role == "support-agent" and re.match(r"^(Lead|Manager|Senior Manager|Head)\b", employee["title"]):
                role = "support-lead"
            password, secret = secrets.token_urlsafe(15), secrets.token_hex(20)
            users.append({"username": account["upn"], "email": account["mail"], "emailVerified": True, "enabled": True,
                          "firstName": employee["given_name"], "lastName": employee["family_name"], "realmRoles": [role],
                          "attributes": {}, "credentials": [{"type": "password", "value": password, "temporary": False}, otp_credential(secret)]})
            rows.append({"username": account["upn"], "name": employee["display_name"], "title": employee["title"], "role": role,
                         "password": password, "totp_secret": secret})
        self.import_users("orvessa-staff", users, "staff")
        self.write_secret("staff-credentials.csv", ["username", "name", "title", "role", "password", "totp_secret"], rows)

    def keycloak(self, reuse_share):
        base = os.environ["KEYCLOAK_URL"].rstrip("/")
        wait_for(f"{base}/realms/orvessapay")
        credentials, breach = [], []
        reused = set(self.rng.sample([c["customer_id"] for c in self.customers], max(1, int(len(self.customers) * reuse_share))))
        users = []
        for c in self.customers:
            password = human_password(self.rng) if c["customer_id"] in reused else secrets.token_urlsafe(12)
            credentials.append({"customer_id": c["customer_id"], "username": c["phone"], "password": password})
            if c["customer_id"] in reused:
                breach.append(f"{c['phone']}:{password}")
            users.append({"username": c["phone"], "enabled": c["status"] == "Active", "firstName": c["given_name"], "lastName": c["family_name"],
                          "email": c["email"], "emailVerified": True, "attributes": {"customer_id": [c["customer_id"]]},
                          "credentials": [{"type": "password", "value": password, "temporary": False}]})
        others = [c for c in self.customers if c["customer_id"] not in reused]
        for c in self.rng.sample(others, min(len(others), len(reused) * 20)):
            breach.append(f"{c['phone']}:{human_password(self.rng)}")
        phones = {c["phone"] for c in self.customers}
        while len(breach) < len(reused) * 29:
            phone = f"+600{self.rng.randrange(10_000_000, 99_999_999)}"
            if phone not in phones:
                breach.append(f"{phone}:{human_password(self.rng)}")
        self.rng.shuffle(breach)
        self.import_users("orvessapay", users, "customers")
        self.write_secret("customer-credentials.csv", ["customer_id", "username", "password"], credentials)
        (self.secrets / "breach-corpus.txt").write_text("\n".join(breach) + "\n")
        print(f"keycloak: {len(users)} users, {len(reused)} reused passwords in a breach corpus of {len(breach)} lines")

    def write_secret(self, name, fields, rows):
        self.secrets.mkdir(parents=True, exist_ok=True)
        path = self.secrets / name
        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        os.chmod(path, 0o600)


def main():
    parser = argparse.ArgumentParser(description="Load the synthetic OrvessaPay population into the running services")
    parser.add_argument("--data", default="/data")
    parser.add_argument("--secrets", default="/secrets")
    parser.add_argument("--workforce", default=None)
    parser.add_argument("--seed", type=int, default=int(os.environ.get("LOADER_SEED", "0")) or None)
    parser.add_argument("--reuse-share", type=float, default=0.01)
    args = parser.parse_args()
    loader = Loader(args.data, args.secrets, args.seed, args.workforce)
    if loader.already_loaded():
        print("data already loaded; nothing to do")
        return 0
    loader.wallet()
    transactions = loader.ledger()
    loader.promotions(transactions)
    loader.merchant()
    loader.identity()
    loader.kyc()
    loader.support()
    loader.keycloak(args.reuse_share)
    loader.merchant_users()
    loader.staff_users()
    print("load complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
