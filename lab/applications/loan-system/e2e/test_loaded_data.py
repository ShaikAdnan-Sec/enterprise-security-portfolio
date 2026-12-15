import csv
from decimal import Decimal

from helpers import SECRETS, load_staff, query


def test_every_sendera_lms_user_is_loaded_and_leavers_are_disabled():
    staff = load_staff()
    rows = {r[0]: (r[1], r[2]) for r in query("SELECT username, role, is_active FROM lms.app_users")}
    for member in staff:
        assert rows[member.username] == (member.role, member.active)
    assert sum(1 for m in staff if not m.active) >= 1
    assert {r[0] for r in query("SELECT DISTINCT role FROM lms.app_users")} >= {"LoanOfficer", "CreditAssessor", "CreditManager", "Collections",
                                                                                 "Finance", "CustomerService", "Administrator"}


def test_every_branch_has_a_portfolio():
    counts = dict(query("SELECT branch_code, COUNT(*) FROM lms.loans WHERE status = 'Active' GROUP BY branch_code"))
    assert set(counts) == {"KCH-HQ", "SBW-BR", "MYY-BR", "BTU-BR", "SAM-BR"}
    assert all(v >= 20 for v in counts.values())


def test_schedules_add_up_to_each_loan():
    mismatches = query("""
        SELECT l.id FROM lms.loans l JOIN lms.instalments i ON i.loan_id = l.id
        WHERE l.status IN ('Active', 'WrittenOff') AND l.id NOT IN (SELECT loan_id FROM lms.repayments WHERE rebate > 0)
        GROUP BY l.id, l.amount, l.total_interest, l.term_months
        HAVING SUM(i.principal_due) <> l.amount OR SUM(i.interest_due) <> l.total_interest OR COUNT(*) <> l.term_months""")
    assert mismatches == []


def test_repayments_match_what_the_schedule_shows_as_paid():
    mismatches = query("""
        SELECT r.loan_id FROM (SELECT loan_id, SUM(principal) p, SUM(interest) i, SUM(late_charge) c FROM lms.repayments GROUP BY loan_id) r
        JOIN (SELECT loan_id, SUM(principal_paid) p, SUM(interest_paid) i, SUM(late_charge_paid) c FROM lms.instalments GROUP BY loan_id) s ON s.loan_id = r.loan_id
        WHERE r.p <> s.p OR r.i <> s.i OR r.c <> s.c""")
    assert mismatches == []


def test_every_rate_is_within_the_statutory_cap_and_disclosed_as_an_effective_rate():
    rows = query("SELECT product_code, annual_flat_rate, effective_rate FROM lms.loans")
    for product, flat, effective in rows:
        assert flat <= (Decimal(12) if product == "MBS" else Decimal(18))
        assert effective > flat


def test_loaded_approvals_follow_the_approval_policy():
    breaches = query("""
        SELECT l.reference FROM lms.loans l JOIN lms.bureau_reports r ON r.id = l.bureau_report_id
        WHERE l.approved_at IS NOT NULL AND l.status <> 'Rejected' AND l.created_at < DATEADD(day, -1, SYSUTCDATETIME())
          AND (l.debt_service_ratio > 60 OR (l.route = 'FastTrack' AND r.score < 600)
               OR (l.route <> 'FastTrack' AND (l.approved_by = l.assessed_by OR l.approved_by = l.created_by)))""")
    assert breaches == []


def test_the_labelled_fraud_ring_shows_the_sc94_pattern():
    with open(SECRETS / "fraud-labels.csv", newline="", encoding="utf-8") as f:
        labels = list(csv.DictReader(f))
    assert len(labels) >= 5
    refs = tuple(label["loan_reference"] for label in labels)
    rows = query(f"""
        SELECT l.reference, l.route, l.created_by, l.approved_by, l.paid_to_account, u.username
        FROM lms.loans l JOIN lms.app_users u ON u.id = l.created_by WHERE l.reference IN ({', '.join(['%s'] * len(refs))})""", refs)
    assert len(rows) == len(labels)
    assert all(r[1] == "FastTrack" and r[2] == r[3] for r in rows)
    assert len({r[5] for r in rows}) == 1
    assert len({r[4] for r in rows}) < len(rows)
