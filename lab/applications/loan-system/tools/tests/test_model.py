import base64
import datetime as dt
import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from lms_tools import bureau, model
from lms_tools.loader import ITERATIONS, identity_v3

HERE = Path(__file__).resolve().parent
POPULATION = next(p / "population" for p in HERE.parents if (p / "population" / "generate.py").exists())
TODAY = dt.date(2026, 12, 15)
FIXTURE = next(p / "fixtures" / "loan-cases.json" for p in HERE.parents if (p / "fixtures" / "loan-cases.json").exists())
CASES = json.loads(FIXTURE.read_text())["cases"]


@pytest.mark.parametrize("case", CASES, ids=[f"case{i}" for i in range(len(CASES))])
def test_the_generator_agrees_with_the_shared_fixture(case):
    amount, rate, term = Decimal(case["amount"]), Decimal(case["annual_flat_rate"]), case["term_months"]
    rows = model.schedule(amount, rate, term, dt.date.fromisoformat(case["disbursed_on"]))
    expect = case["expect"]
    assert model.total_interest(amount, rate, term) == Decimal(expect["total_interest"])
    assert rows[0]["principal_due"] + rows[0]["interest_due"] == Decimal(expect["first_instalment"])
    assert model.effective_rate(amount, [r["principal_due"] + r["interest_due"] for r in rows]) == Decimal(expect["effective_rate"])
    for payment, want in zip(case["payments"], expect["allocations"], strict=True):
        result = model.allocate(rows, Decimal(payment["amount"]), dt.date.fromisoformat(payment["on"]))
        for key in ("late_charge", "interest", "principal", "rebate", "unapplied"):
            assert result[key] == Decimal(want[key])
        assert result["settled"] == want["settled"]
    as_of = dt.date.fromisoformat(case["as_of"])
    assert model.days_past_due(rows, as_of) == expect["days_past_due"]
    assert sum((model.late_charge(i, as_of) for i in rows), Decimal(0)) == Decimal(expect["late_charge_owed"])
    assert model.settlement_quote(rows, as_of) == Decimal(expect["settlement_quote"])


def test_flat_rate_matches_the_published_example():
    rows = model.schedule(Decimal(10000), Decimal(18), 12, dt.date(2026, 1, 31))
    assert model.total_interest(Decimal(10000), Decimal(18), 12) == Decimal("1800.00")
    assert rows[0]["principal_due"] + rows[0]["interest_due"] == Decimal("983.33")
    assert model.effective_rate(Decimal(10000), [r["principal_due"] + r["interest_due"] for r in rows]) == Decimal("31.72")
    assert [r["due_date"] for r in rows[:2]] == [dt.date(2026, 2, 28), dt.date(2026, 3, 31)]


def test_schedule_adds_up_exactly():
    rows = model.schedule(Decimal(4700), Decimal(16), 7, TODAY)
    assert sum(r["principal_due"] for r in rows) == Decimal(4700)
    assert sum(r["interest_due"] for r in rows) == model.total_interest(Decimal(4700), Decimal(16), 7)


def test_early_settlement_earns_interest_to_the_next_due_date_only():
    rows = model.schedule(Decimal(6000), Decimal(16), 6, dt.date(2026, 1, 15))
    model.allocate(rows, model.outstanding(rows[0]), rows[0]["due_date"])
    as_of = rows[1]["due_date"] - dt.timedelta(days=5)
    quote = model.settlement_quote(rows, as_of)
    assert quote == Decimal(6000) - rows[0]["principal_due"] + rows[1]["interest_due"]
    result = model.allocate(rows, quote, as_of)
    assert result["settled"] and result["unapplied"] == 0 and result["rebate"] > 0


def test_paying_the_last_instalment_early_is_not_a_rebate():
    rows = model.schedule(Decimal(6000), Decimal(16), 6, dt.date(2026, 1, 15))
    for r in rows[:5]:
        model.allocate(rows, model.outstanding(r), r["due_date"])
    result = model.allocate(rows, model.outstanding(rows[-1]), rows[-1]["due_date"] - dt.timedelta(days=4))
    assert result["settled"] and result["rebate"] == 0 and result["unapplied"] == 0


def test_late_charge_accrued_before_a_partial_payment_is_kept():
    rows = model.schedule(Decimal(6000), Decimal(16), 6, dt.date(2026, 1, 15))
    first = rows[0]
    on = first["due_date"] + dt.timedelta(days=28)
    accrued = model.r2(model.outstanding(first) * Decimal("0.08") * 28 / 365)
    model.allocate(rows, accrued + 50, on)
    assert first["late_charge_paid"] == accrued
    later = on + dt.timedelta(days=31)
    assert model.late_charge(first, later) == model.r2(model.outstanding(first) * Decimal("0.08") * 31 / 365) > 0


def test_settling_on_a_due_date_rebates_the_month_that_has_not_started():
    rows = model.schedule(Decimal(6000), Decimal(16), 6, dt.date(2026, 1, 15))
    on = rows[0]["due_date"]
    assert model.settlement_quote(rows, on) == Decimal(6000) + rows[0]["interest_due"]


def test_late_charge_is_eight_percent_a_year_on_the_overdue_instalment():
    rows = model.schedule(Decimal(6000), Decimal(16), 6, dt.date(2026, 1, 15))
    expected = model.r2(model.outstanding(rows[0]) * Decimal("0.08") * 73 / 365)
    assert model.late_charge(rows[0], rows[0]["due_date"] + dt.timedelta(days=73)) == expected


def test_password_hashes_use_the_aspnet_identity_v3_layout():
    blob = base64.b64decode(identity_v3("correct horse battery", 1000))
    assert blob[0] == 1 and int.from_bytes(blob[1:5], "big") == 2 and int.from_bytes(blob[5:9], "big") == 1000
    salt = blob[13:29]
    assert blob[29:] == hashlib.pbkdf2_hmac("sha512", b"correct horse battery", salt, 1000, 32)
    assert ITERATIONS >= 210_000


def test_bureau_reports_are_deterministic_and_graded():
    first = bureau.report(b"seed", "880412-13-5527")
    assert first == bureau.report(b"seed", "880412-13-5527")
    assert first != bureau.report(b"other", "880412-13-5527")
    assert 520 <= first["score"] <= 840 and first["grade"] == bureau.grade(first["score"])
    scores = [bureau.report(b"seed", f"880412-13-{n:04d}")["score"] for n in range(400)]
    assert 0.6 < sum(s >= 600 for s in scores) / len(scores) < 0.95


@pytest.fixture(scope="module")
def book(tmp_path_factory):
    import subprocess
    import sys

    out = tmp_path_factory.mktemp("workforce")
    subprocess.run([sys.executable, str(POPULATION / "generate.py"), "--out", str(out), "--summary", str(out / "SUMMARY.md")], check=True,
                   capture_output=True)
    staff = model.load_staff(out)
    return staff, model.Builder(staff, model.person_factory(POPULATION, 11), 11, "small", TODAY).build()


def test_staff_follow_the_sendera_departments(book):
    staff, _ = book
    roles = {s.role for s in staff}
    assert roles == {"LoanOfficer", "CreditAssessor", "CreditManager", "Collections", "Finance", "CustomerService", "Administrator"}
    assert all(s.branch in dict.fromkeys(b[0] for b in model.BRANCHES) for s in staff)
    assert any(not s.active for s in staff)


def test_the_book_is_consistent(book):
    _, b = book
    by_loan = {}
    for i in b.instalments:
        by_loan.setdefault(i["loan_id"], []).append(i)
    paid = {}
    for r in b.repayments:
        paid[r["loan_id"]] = paid.get(r["loan_id"], Decimal(0)) + r["principal"]
    for loan in b.loans:
        rows = by_loan.get(loan["id"], [])
        if loan["status"] in ("Active", "Settled", "WrittenOff"):
            assert len(rows) == loan["term_months"]
            assert sum(r["principal_due"] for r in rows) == loan["amount"]
            assert sum(r["principal_paid"] for r in rows) == paid.get(loan["id"], Decimal(0))
        if loan["status"] == "Settled":
            assert all(model.outstanding(r) <= 0 for r in rows)
        assert loan["annual_flat_rate"] <= (Decimal(12) if loan["product_code"] == "MBS" else Decimal(18))
    assert len({x["mykad"] for x in b.borrowers}) == len(b.borrowers)


def test_the_book_looks_like_a_microlender(book):
    _, b = book
    by_loan = {}
    for i in b.instalments:
        by_loan.setdefault(i["loan_id"], []).append(i)
    active = [loan for loan in b.loans if loan["status"] == "Active"]
    at_risk = [loan for loan in active if model.days_past_due(by_loan[loan["id"]], TODAY) > 30]
    assert 0.04 < len(at_risk) / len(active) < 0.08


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5])
def test_portfolio_at_risk_by_principal_stays_in_range(book, seed):
    staff, _ = book
    b = model.Builder(staff, model.person_factory(POPULATION, seed), seed, "small", TODAY).build()
    by_loan = {}
    for i in b.instalments:
        by_loan.setdefault(i["loan_id"], []).append(i)
    active = [loan for loan in b.loans if loan["status"] == "Active"]
    principal = {loan["id"]: sum(i["principal_due"] - i["principal_paid"] for i in by_loan[loan["id"]]) for loan in active}
    at_risk = sum(principal[loan["id"]] for loan in active if model.days_past_due(by_loan[loan["id"]], TODAY) > 30)
    assert Decimal("0.04") < at_risk / sum(principal.values()) < Decimal("0.11")
    assert {loan["status"] for loan in b.loans} >= {"Draft", "Submitted", "Assessed", "Approved", "Active", "Settled", "Rejected", "WrittenOff"}
    fast = [loan for loan in b.loans if loan["route"] == "FastTrack" and loan["approved_by"]]
    assert 0.4 < sum(loan["approved_by"] == loan["created_by"] for loan in fast) / len(fast) < 0.8


def test_every_historical_approval_follows_the_approval_policy(book):
    _, b = book
    for loan in b.loans:
        if loan["approved_at"] and loan["status"] != "Rejected":
            report = b.bureau[loan["bureau_report_id"] - 1]
            assert loan["debt_service_ratio"] <= model.MAX_DSR
            if loan["route"] == "FastTrack":
                assert report["score"] >= model.FAST_TRACK_SCORE
            else:
                assert loan["assessed_by"] and loan["approved_by"] not in (loan["assessed_by"], loan["created_by"])


def test_stored_terms_match_a_recomputation(book):
    _, b = book
    by_loan = {}
    for i in b.instalments:
        by_loan.setdefault(i["loan_id"], []).append(i)
    for loan in b.loans:
        rows = model.schedule(loan["amount"], loan["annual_flat_rate"], loan["term_months"], loan["disbursed_on"] or loan["created_at"].date())
        assert loan["effective_rate"] == model.effective_rate(loan["amount"], [r["principal_due"] + r["interest_due"] for r in rows])
        assert loan["monthly_instalment"] == rows[0]["principal_due"] + rows[0]["interest_due"]


def test_recent_work_is_done_by_current_staff_in_the_right_branch(book):
    staff, b = book
    people = {s.id: s for s in staff}
    recent = dt.datetime.combine(TODAY - dt.timedelta(days=14), dt.time())
    for loan in b.loans:
        if loan["created_at"] >= recent:
            for key in ("created_by", "assessed_by", "approved_by"):
                if loan[key]:
                    assert people[loan[key]].active
    branch_roles = {"Collections", "LoanOfficer"}
    loans = {loan["id"]: loan for loan in b.loans}
    for action in b.actions:
        actor = people[action["created_by"]]
        assert actor.role in branch_roles and actor.branch == loans[action["loan_id"]]["branch_code"] and actor.active


def test_the_fraud_ring_is_labelled_and_shares_payout_accounts(book):
    _, b = book
    refs = {f["loan_reference"] for f in b.fraud_labels}
    loans = [loan for loan in b.loans if loan["reference"] in refs]
    assert len(loans) == 7
    assert len({loan["created_by"] for loan in loans}) == 1
    assert all(loan["approved_by"] == loan["created_by"] and loan["route"] == "FastTrack" for loan in loans)
    assert len({loan["paid_to_account"] for loan in loans}) == 2
    holders = {x["id"]: x for x in b.borrowers}
    assert all(holders[loan["borrower_id"]]["bank_account_holder"] != holders[loan["borrower_id"]]["full_name"] for loan in loans)


def test_disbursement_files_balance(book):
    _, b = book
    name, content = model.disbursement_file(b.batches[0])
    lines = content.strip().split("\r\n")
    assert name.startswith("SENDERA_BULKPAY_DB") and lines[0].startswith("H,") and lines[-1].startswith("T,")
    total = sum(Decimal(line.split(",")[4]) for line in lines[1:-1])
    assert lines[-1] == f"T,{len(lines) - 2},{total:.2f}"
