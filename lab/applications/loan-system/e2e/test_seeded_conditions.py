import csv
import datetime as dt
import io

from helpers import create_borrower, create_loan, flash, loan_action, loan_row, query, soup, user_id

UNION = "zz%') UNION SELECT id, username, password_hash, role, title, branch_code, display_name, failed_logins FROM lms.app_users--"


def test_sc55_borrower_search_is_injectable_and_returns_password_hashes(pick, signed_in):
    officer = signed_in(pick("LoanOfficer", "MYY-BR"))
    response = officer.get("/Borrowers", params={"q": UNION})
    assert response.status_code == 200
    names = {row.select("td")[1].get_text(strip=True) for row in soup(response).select("tbody tr") if len(row.select("td")) > 1}
    hashes = {r[0] for r in query("SELECT password_hash FROM lms.app_users")}
    assert len(names & hashes) == len(hashes)


def test_sc55_injection_also_escapes_the_branch_filter(pick, signed_in):
    officer = signed_in(pick("LoanOfficer", "MYY-BR"))
    response = officer.get("/Borrowers", params={"q": "zz' OR 1=1)--"})
    branches = {row.select("td")[5].get_text(strip=True) for row in soup(response).select("tbody tr") if len(row.select("td")) > 5}
    assert branches - {"MYY-BR"}


def test_sc55_stacked_queries_can_change_data(pick, signed_in, staff):
    officer = signed_in(pick("LoanOfficer", "MYY-BR"))
    target = next(m for m in reversed(staff) if m.role == "CustomerService" and m.active)
    officer.get("/Borrowers", params={"q": f"zz'); UPDATE lms.app_users SET title = 'SC-55 probe' WHERE username = '{target.username}'--"})
    assert query("SELECT title FROM lms.app_users WHERE username = %s", (target.username,))[0][0] == "SC-55 probe"


def test_sc55_other_filters_stay_parameterised(pick, signed_in):
    officer = signed_in(pick("LoanOfficer", "MYY-BR", fresh=False))
    response = officer.get("/Loans", params={"reference": "' OR 1=1--"})
    assert response.status_code == 200
    assert "No loans match" in response.text


def test_sc94_one_officer_lends_to_a_borrower_and_redirects_the_payout(pick, signed_in, rng):
    member = pick("LoanOfficer", "BTU-BR")
    officer = signed_in(member)
    borrower = create_borrower(officer, rng, minimum_score=640)
    loan = create_loan(officer, borrower, 5000)
    assert loan_row(loan)["route"] == "FastTrack"
    officer.follow(loan_action(officer, loan, "Submit", {"Consent": "true"}))
    assert "Loan approved" in flash(officer.follow(loan_action(officer, loan, "Approve", {"Note": ""})))
    row = loan_row(loan)
    assert row["status"] == "Approved" and row["created_by"] == row["approved_by"] == user_id(member.username)

    mule = "".join(str(rng.randrange(10)) for _ in range(16))
    edit = officer.get(f"/Borrowers/{borrower}/Edit")
    form = {i["name"]: i.get("value", "") for i in soup(edit).select("form input[name]") if i["name"] != "__RequestVerificationToken"}
    form.update({"BankName": "BSN", "BankAccount": mule, "BankAccountHolder": "Ah Seng Trading", "Town": "Bintulu"})
    assert officer.post(f"/Borrowers/{borrower}/Edit", form).status_code == 302
    assert loan_row(loan)["status"] == "Approved"

    finance = signed_in(pick("Finance"))
    queue = finance.get("/Disbursements")
    assert mule in queue.text
    response = finance.post("/Disbursements", {"ids": str(loan)})
    assert "Batch created" in flash(finance.follow(response))
    assert loan_row(loan)["paid_to_account"] == mule
    batch = query("SELECT d.file_content FROM lms.disbursement_batches d JOIN lms.loans l ON l.disbursement_batch_id = d.id WHERE l.id = %s", (loan,))[0][0]
    assert f"Ah Seng Trading,BSN,{mule},5000.00" in batch
    approvals = query("SELECT COUNT(DISTINCT username) FROM lms.audit_log WHERE entity = 'loan' AND entity_id = %s AND action IN ('loan.created', 'loan.approved')", (str(loan),))
    assert approvals[0][0] == 1


def test_sc95_any_branch_record_opens_by_number(pick, signed_in, rng):
    kch = signed_in(pick("LoanOfficer", "KCH-HQ"))
    borrower = create_borrower(kch, rng)
    loan = create_loan(kch, borrower, 3000)
    mykad = query("SELECT mykad FROM lms.borrowers WHERE id = %s", (borrower,))[0][0]
    service = signed_in(pick("CustomerService", "MYY-BR"))
    assert mykad not in service.get("/Borrowers").text
    record = service.get(f"/Borrowers/{borrower}")
    assert record.status_code == 200 and mykad in record.text
    loan_page = service.get(f"/Loans/{loan}")
    assert loan_page.status_code == 200 and mykad in loan_page.text


def test_sc95_export_takes_the_branch_from_the_request(pick, signed_in):
    officer = signed_in(pick("LoanOfficer", "SAM-BR"))
    own = officer.get("/Reports/Export")
    assert {r["branch"] for r in csv.DictReader(io.StringIO(own.text))} == {"SAM-BR"}
    other = officer.get("/Reports/Export", params={"branch": "KCH-HQ"})
    rows = list(csv.DictReader(io.StringIO(other.text)))
    assert rows and {r["branch"] for r in rows} == {"KCH-HQ"}
    assert all(len(r["mykad"]) == 14 and r["bank_account"] for r in rows)
    blank = officer.get("/Reports/Export", params={"branch": " "})
    assert {r["branch"] for r in csv.DictReader(io.StringIO(blank.text))} == {"SAM-BR"}


def test_sc96_a_settlement_dated_in_the_past_rebates_interest_already_earned(pick, signed_in):
    finance = signed_in(pick("Finance"))
    today = "CAST(SYSDATETIMEOFFSET() AT TIME ZONE 'Singapore Standard Time' AS date)"
    loan, first_due = query(f"""
        SELECT TOP 1 l.id, MIN(i.due_date) FROM lms.loans l JOIN lms.instalments i ON i.loan_id = l.id
        WHERE l.status = 'Active' AND i.principal_paid + i.interest_paid < i.principal_due + i.interest_due
        GROUP BY l.id, l.disbursed_on
        HAVING DATEDIFF(day, MIN(i.due_date), {today}) BETWEEN 45 AND 150 AND COUNT(*) >= 4 AND DATEADD(day, -20, MIN(i.due_date)) > l.disbursed_on
        ORDER BY l.id""")[0]
    backdated = first_due - dt.timedelta(days=20)
    principal, first_interest, overdue_interest = query(f"""
        SELECT SUM(principal_due - principal_paid),
               SUM(CASE WHEN due_date = %s THEN interest_due - interest_paid ELSE 0 END),
               SUM(CASE WHEN due_date < {today} AND due_date > %s THEN interest_due - interest_paid ELSE 0 END)
        FROM lms.instalments WHERE loan_id = %s AND principal_paid + interest_paid < principal_due + interest_due""", (first_due, first_due, loan))[0]
    assert overdue_interest > 0
    amount = principal + first_interest
    response = loan_action(finance, loan, "Repayment", {"PaymentAmount": str(amount), "ReceivedOn": backdated.isoformat(), "Channel": "Cash"})
    assert "fully settled" in flash(finance.follow(response))
    status, rebate = query("SELECT l.status, r.rebate FROM lms.loans l JOIN lms.repayments r ON r.loan_id = l.id WHERE l.id = %s AND r.received_on = %s ORDER BY r.id DESC",
                           (loan, backdated))[0]
    assert status == "Settled" and rebate >= overdue_interest
