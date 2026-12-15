import argparse
import base64
import csv
import datetime as dt
import hashlib
import os
import secrets
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

import pymssql

from lms_tools import model

ITERATIONS = 210_000


def identity_v3(password: str, iterations: int = ITERATIONS) -> str:
    salt = os.urandom(16)
    subkey = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, iterations, 32)
    blob = b"\x01" + (2).to_bytes(4, "big") + iterations.to_bytes(4, "big") + (16).to_bytes(4, "big") + salt + subkey
    return base64.b64encode(blob).decode()


def connect(retries: int = 60):
    for attempt in range(retries):
        try:
            return pymssql.connect(server=os.environ.get("LMS_DB_HOST", "sqlserver"), user="lms_owner", password=os.environ["LMS_OWNER_PASSWORD"],
                                   database=os.environ.get("LMS_DB_NAME", "lms"), tds_version="7.4", encryption="require", autocommit=False,
                                   appname="Sendera LMS loader")
        except pymssql.OperationalError:
            if attempt == retries - 1:
                raise
            time.sleep(2)


def insert(cur, table: str, columns: list[str], rows: list[dict], identity: bool = False) -> None:
    if not rows:
        return
    per_statement = max(1, 2000 // len(columns))
    if identity:
        cur.execute(f"SET IDENTITY_INSERT {table} ON")
    for start in range(0, len(rows), per_statement):
        chunk = rows[start:start + per_statement]
        values = ",".join("(" + ",".join(["%s"] * len(columns)) + ")" for _ in chunk)
        params = tuple(row[c] for row in chunk for c in columns)
        cur.execute(f"INSERT INTO {table} ({', '.join(columns)}) VALUES {values}", params)
    if identity:
        cur.execute(f"SET IDENTITY_INSERT {table} OFF")


def write_csv(path: Path, rows: list[dict]) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Load Sendera staff and a synthetic loan book into the loan system")
    parser.add_argument("--workforce", type=Path, required=True)
    parser.add_argument("--population", type=Path, default=Path("/app/population"))
    parser.add_argument("--secrets", type=Path, default=Path("/secrets"))
    parser.add_argument("--scale", choices=list(model.Builder.SCALES), default=os.environ.get("DATA_SCALE", "small"))
    parser.add_argument("--seed", type=int, default=int(os.environ.get("LOADER_SEED", "26082026")))
    args = parser.parse_args()

    today = dt.datetime.now(ZoneInfo("Asia/Kuching")).date()
    staff = model.load_staff(args.workforce)
    book = model.Builder(staff, model.person_factory(args.population, args.seed), args.seed, args.scale, today).build()

    passwords = {s.username: secrets.token_urlsafe(15) for s in staff}
    with ProcessPoolExecutor() as pool:
        hashes = dict(zip(passwords, pool.map(identity_v3, passwords.values(), chunksize=8)))

    conn = connect()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM lms.app_users")
    if cur.fetchone()[0] > 0:
        print("the loan system already holds data; run 'docker compose down -v' for a fresh build")
        return 1

    insert(cur, "lms.branches", ["code", "name", "town", "division"], book.branches)
    users = [{"id": s.id, "username": s.username, "display_name": s.display_name, "employee_id": s.employee_id, "title": s.title, "role": s.role,
              "branch_code": s.branch, "password_hash": hashes[s.username], "is_active": s.active} for s in staff]
    insert(cur, "lms.app_users", list(users[0]), users, identity=True)
    borrower_cols = ["id", "reference", "full_name", "mykad", "date_of_birth", "gender", "phone", "email", "address_line", "town", "branch_code",
                     "business_name", "business_type", "ssm_number", "monthly_income", "monthly_expenses", "bank_name", "bank_account",
                     "bank_account_holder", "bank_changed_at", "bank_changed_by", "created_by", "created_at", "updated_at"]
    insert(cur, "lms.borrowers", borrower_cols, book.borrowers, identity=True)
    insert(cur, "lms.bureau_reports", ["id", "borrower_id", "report_id", "pulled_at", "pulled_by", "score", "grade", "open_facilities",
                                       "monthly_commitments", "worst_arrears_months", "enquiries_12m", "special_attention", "consent_reference"],
           book.bureau, identity=True)
    batches = []
    for b in book.batches:
        name, content = model.disbursement_file(b)
        batches.append({"id": b["id"], "reference": b["reference"], "value_date": b["value_date"], "loan_count": len(b["loans"]),
                        "total_amount": sum(loan["amount"] for loan, *_ in b["loans"]), "file_name": name, "file_content": content,
                        "created_by": b["created_by"], "created_at": b["created_at"]})
    insert(cur, "lms.disbursement_batches", list(batches[0]) if batches else [], batches, identity=True)
    loan_cols = ["id", "reference", "borrower_id", "product_code", "branch_code", "amount", "term_months", "annual_flat_rate", "total_interest",
                 "monthly_instalment", "effective_rate", "purpose", "collateral", "route", "status", "debt_service_ratio", "bureau_report_id",
                 "created_by", "created_at", "submitted_at", "assessed_by", "assessed_at", "recommendation", "assessment_note", "approved_by",
                 "approved_at", "decision_note", "disbursement_batch_id", "disbursed_on", "paid_to_bank", "paid_to_account", "settled_on",
                 "written_off_on", "written_off_by"]
    insert(cur, "lms.loans", loan_cols, book.loans, identity=True)
    insert(cur, "lms.instalments", ["loan_id", "number", "due_date", "principal_due", "interest_due", "principal_paid", "interest_paid",
                                    "late_charge_paid", "late_charge_accrued", "late_accrued_to", "paid_on"], book.instalments)
    insert(cur, "lms.repayments", ["id", "loan_id", "received_on", "amount", "channel", "reference", "late_charge", "interest", "principal",
                                   "rebate", "unapplied", "posted_by", "posted_at"], book.repayments, identity=True)
    insert(cur, "lms.collection_actions", ["id", "loan_id", "action_type", "outcome", "promise_date", "promise_amount", "created_by", "created_at"],
           book.actions, identity=True)
    for sequence, value in (("borrower_number", len(book.borrowers)), ("loan_number", len(book.loans)), ("batch_number", len(book.batches))):
        cur.execute(f"ALTER SEQUENCE lms.{sequence} RESTART WITH {value + 1}")
    cur.execute("""INSERT INTO lms.audit_log (username, action, entity, entity_id, details)
                   VALUES ('svc-lms-job', 'data.migrated', 'system', 'loader', %s)""",
                (f'{{"borrowers": {len(book.borrowers)}, "loans": {len(book.loans)}, "source": "LoanDesk 5 export"}}',))
    conn.commit()
    conn.close()

    args.secrets.mkdir(parents=True, exist_ok=True)
    write_csv(args.secrets / "staff-credentials.csv", [{"username": s.username, "password": passwords[s.username], "role": s.role,
                                                       "branch": s.branch, "active": str(s.active).lower(), "display_name": s.display_name} for s in staff])
    write_csv(args.secrets / "fraud-labels.csv", book.fraud_labels)
    statuses = {}
    for loan in book.loans:
        statuses[loan["status"]] = statuses.get(loan["status"], 0) + 1
    print(f"loaded {len(staff)} staff, {len(book.borrowers)} borrowers, {len(book.loans)} loans "
          f"({', '.join(f'{k} {v}' for k, v in sorted(statuses.items()))}), {len(book.repayments)} repayments, "
          f"{len(book.batches)} disbursement batches, {len(book.fraud_labels)} labelled fraud loans")
    return 0


if __name__ == "__main__":
    sys.exit(main())
