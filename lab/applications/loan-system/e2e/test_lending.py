import datetime as dt
import re
from decimal import Decimal

import pytest

from helpers import approve_fast_track, create_borrower, create_loan, flash, fresh_mykad, loan_action, loan_row, query, soup, user_id


def fact(response, label: str) -> str:
    for dt_node in soup(response).select("dl.facts dt"):
        if dt_node.get_text(strip=True) == label:
            return dt_node.find_next_sibling("dd").get_text(" ", strip=True)
    raise AssertionError(f"no {label} on the page")


def money(text: str) -> Decimal:
    return Decimal(re.search(r"RM ([\d,]+\.\d{2})", text).group(1).replace(",", ""))


def disburse(finance, loan_id: int) -> None:
    response = finance.post("/Disbursements", {"ids": str(loan_id)})
    assert response.status_code == 302
    assert "Batch created" in flash(finance.follow(response))


def test_standard_loan_runs_from_application_to_settlement(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "KCH-HQ"))
    borrower = create_borrower(officer, rng)
    loan = create_loan(officer, borrower, 8000)
    assert loan_row(loan)["route"] == "Standard"
    assert "Record the borrower" in flash(officer.follow(loan_action(officer, loan, "Submit", {"Consent": "false"})))
    assert "Submitted to credit assessment" in flash(officer.follow(loan_action(officer, loan, "Submit", {"Consent": "true"})))
    row = loan_row(loan)
    assert row["status"] == "Submitted" and row["bureau_report_id"] is not None
    assert loan_action(officer, loan, "Approve").status_code == 403

    first, second = pick("CreditAssessor"), pick("CreditAssessor")
    assessor = signed_in(first)
    assert "Assessment recorded" in flash(assessor.follow(loan_action(assessor, loan, "Assess", {"Recommendation": "Approve", "Note": "Verified sales ledger"})))
    assert "You assessed this application" in flash(assessor.follow(loan_action(assessor, loan, "Approve")))
    approver = signed_in(second)
    assert "Loan approved" in flash(approver.follow(loan_action(approver, loan, "Approve", {"Note": ""})))
    row = loan_row(loan)
    assert row["status"] == "Approved" and row["approved_by"] == user_id(second.username) != row["assessed_by"]

    finance = signed_in(pick("Finance"))
    disburse(finance, loan)
    row = loan_row(loan)
    account = query("SELECT bank_account FROM lms.borrowers WHERE id = %s", (borrower,))[0][0]
    assert row["status"] == "Active" and row["paid_to_account"] == account
    schedule = query("SELECT number, principal_due, interest_due FROM lms.instalments WHERE loan_id = %s ORDER BY number", (loan,))
    assert len(schedule) == 12
    assert sum(r[1] for r in schedule) == Decimal("8000.00")
    assert sum(r[2] for r in schedule) == Decimal("1280.00")

    first_instalment = schedule[0][1] + schedule[0][2]
    response = loan_action(finance, loan, "Repayment", {"PaymentAmount": str(first_instalment), "Channel": "DuitNow", "PaymentReference": f"DN{rng.randrange(10**11, 10**12)}"})
    assert flash(finance.follow(response)) == "Payment posted."
    page = finance.get(f"/Loans/{loan}")
    quote = money(fact(page, "Settlement today"))
    assert quote < Decimal("8000.00") + Decimal("1280.00") - first_instalment
    response = loan_action(finance, loan, "Repayment", {"PaymentAmount": str(quote), "Channel": "Cash"})
    message = flash(finance.follow(response))
    assert "fully settled" in message and "rebated" in message
    assert loan_row(loan)["status"] == "Settled"


def test_loans_above_twenty_thousand_need_the_head_of_credit(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "SBW-BR"))
    borrower = create_borrower(officer, rng, **{"Input.MonthlyIncome": "15000", "Input.MonthlyExpenses": "4000"})
    response = officer.post(f"/Loans/New?borrowerId={borrower}", {"BorrowerId": str(borrower), "ProductCode": "MBS", "Amount": "25000",
                                                                  "TermMonths": "36", "Purpose": "Used pickup", "Collateral": ""},
                            form_page=f"/Loans/New?borrowerId={borrower}")
    assert response.status_code == 200 and "secures a Mikro Aset loan" in response.text
    response = officer.post(f"/Loans/New?borrowerId={borrower}", {"BorrowerId": str(borrower), "ProductCode": "MBS", "Amount": "25000",
                                                                  "TermMonths": "36", "Purpose": "Used pickup", "Collateral": "Isuzu D-Max 2019"},
                            form_page=f"/Loans/New?borrowerId={borrower}")
    loan = int(response.headers["location"].rsplit("/", 1)[1])
    assert loan_row(loan)["route"] == "CreditManager"
    officer.follow(loan_action(officer, loan, "Submit", {"Consent": "true"}))
    assessor = signed_in(pick("CreditAssessor"))
    assessor.follow(loan_action(assessor, loan, "Assess", {"Recommendation": "Approve", "Note": "Asset valued above loan"}))
    other = signed_in(pick("CreditAssessor"))
    assert "Head of credit" in flash(other.follow(loan_action(other, loan, "Approve")))
    head = signed_in(pick("CreditManager", fresh=False))
    assert "Loan approved" in flash(head.follow(loan_action(head, loan, "Approve")))


def test_fast_track_refuses_a_weak_bureau_report(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "SAM-BR"))
    weak = fresh_mykad(rng, 0, 590)
    borrower = create_borrower(officer, rng, **{"Input.Mykad": weak})
    loan = create_loan(officer, borrower, 3000)
    officer.follow(loan_action(officer, loan, "Submit", {"Consent": "true"}))
    assert "bureau score of at least 600" in flash(officer.follow(loan_action(officer, loan, "Approve")))
    assert loan_row(loan)["status"] == "Submitted"
    assert "Application rejected" in flash(officer.follow(loan_action(officer, loan, "Reject", {"Note": "Weak bureau report"})))


def test_lists_are_scoped_to_the_branch_and_so_are_changes(pick, signed_in, rng):
    kch = signed_in(pick("LoanOfficer", "KCH-HQ"))
    kch_borrower = create_borrower(kch, rng)
    kch_loan = create_loan(kch, kch_borrower, 2000)
    miri = signed_in(pick("LoanOfficer", "MYY-BR"))
    branches = {td.get_text(strip=True) for td in soup(miri.get("/Borrowers")).select("tbody tr td:nth-of-type(6)")}
    assert branches == {"MYY-BR"}
    loan_branches = {td.get_text(strip=True) for td in soup(miri.get("/Loans")).select("tbody tr td:nth-of-type(4)")}
    assert loan_branches == {"MYY-BR"}
    assert miri.get(f"/Borrowers/{kch_borrower}/Edit").status_code == 403
    assert miri.get(f"/Loans/New?borrowerId={kch_borrower}").status_code == 403
    assert loan_action(miri, kch_loan, "Submit", {"Consent": "true"}).status_code == 403
    assert loan_action(miri, kch_loan, "Cancel").status_code == 403
    assert loan_row(kch_loan)["status"] == "Draft"


def test_roles_only_reach_their_own_functions(pick, signed_in):
    service = signed_in(pick("CustomerService"))
    assert "/AccessDenied" in service.get("/Disbursements").headers["location"]
    assert "/AccessDenied" in service.get("/Reports").headers["location"]
    assert "/AccessDenied" in service.get("/Borrowers/New").headers["location"]
    admin = signed_in(pick("Administrator"))
    assert "/AccessDenied" in admin.get("/Borrowers").headers["location"]
    assert "/AccessDenied" in admin.get("/Loans").headers["location"]
    assert admin.get("/Admin/Users").status_code == 200
    finance = signed_in(pick("Finance"))
    assert "/AccessDenied" in finance.get("/Admin/Users").headers["location"]
    active = query("SELECT TOP 1 id FROM lms.loans WHERE status = 'Active' AND branch_code = %s", (service.member.branch,))[0][0]
    assert loan_action(service, active, "Repayment", {"PaymentAmount": "100", "Channel": "Cash"}).status_code == 403


@pytest.mark.parametrize("field,value,message", [
    ("Input.Mykad", "881399-13-5527", "valid MyKad"),
    ("Input.Mykad", "100101-13-0021", "at least 18"),
    ("Input.Phone", "0828 1234", "mobile number"),
    ("Input.BankAccount", "12AB", "8 to 20 digits"),
    ("Input.Town", "Miri", "town served by the branch"),
    ("Input.FullName", "Ali\n=cmd|'/C calc'!A0", "not allowed"),
    ("Input.BankAccountHolder", "=HYPERLINK(1)", "as the bank holds it"),
])
def test_borrower_details_are_validated(pick, signed_in, rng, field, value, message):
    officer = signed_in(pick("LoanOfficer", "KCH-HQ", fresh=False))
    with pytest.raises(AssertionError):
        create_borrower(officer, rng, **{field: value})
    assert message in officer.last.text


def test_a_mykad_can_only_belong_to_one_borrower(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "KCH-HQ", fresh=False))
    existing = query("SELECT TOP 1 mykad FROM lms.borrowers")[0][0]
    with pytest.raises(AssertionError):
        create_borrower(officer, rng, **{"Input.Mykad": existing})
    assert "already exists" in officer.last.text


def test_amount_and_term_must_fit_the_product(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "BTU-BR"))
    borrower = create_borrower(officer, rng)
    page = f"/Loans/New?borrowerId={borrower}"
    for amount, term, message in (("25000", "12", "between RM"), ("5050", "12", "multiples of RM100"), ("5000", "48", "Term must be")):
        response = officer.post(page, {"BorrowerId": str(borrower), "ProductCode": "MBU", "Amount": amount, "TermMonths": term,
                                       "Purpose": "Stock", "Collateral": ""}, form_page=page)
        assert response.status_code == 200 and message in response.text


def test_the_database_refuses_a_rate_above_the_statutory_cap():
    loan = query("SELECT TOP 1 id FROM lms.loans WHERE product_code = 'MBU'")[0][0]
    with pytest.raises(Exception) as error:
        query("UPDATE lms.loans SET annual_flat_rate = 19 WHERE id = %s", (loan,))
    assert "ck_loans_rate_cap" in str(error.value)


def test_collections_work_their_own_branch_and_record_promises(pick, signed_in):
    collector = signed_in(pick("Collections", "SBW-BR"))
    page = collector.get("/Collections")
    rows = soup(page).select("tbody tr")
    branches = {r.select("td")[4].get_text(strip=True) for r in rows if len(r.select("td")) > 4}
    assert branches == {"SBW-BR"}
    loan = int(rows[0].select_one("a")["href"].rsplit("/", 1)[1])
    promise = (dt.date.today() + dt.timedelta(days=10)).isoformat()
    response = loan_action(collector, loan, "Action", {"ActionType": "PromiseToPay", "Outcome": "Will pay after the pepper harvest",
                                                       "PromiseDate": promise, "PromiseAmount": "350"})
    assert flash(collector.follow(response)) == "Contact recorded."
    assert query("SELECT COUNT(*) FROM lms.collection_actions WHERE loan_id = %s AND action_type = 'PromiseToPay' AND promise_amount = 350", (loan,))[0][0] >= 1


def test_write_off_needs_180_days_past_due(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "SAM-BR"))
    finance = signed_in(pick("Finance"))
    loan = create_loan(officer, create_borrower(officer, rng), 4000)
    approve_fast_track(officer, finance, loan)
    head = signed_in(pick("CreditManager", fresh=False))
    assert "at least 180 days" in flash(head.follow(loan_action(head, loan, "WriteOff")))
    query("UPDATE lms.instalments SET due_date = DATEADD(day, -235, due_date), late_accrued_to = NULL WHERE loan_id = %s AND number = 1", (loan,))
    assert flash(head.follow(loan_action(head, loan, "WriteOff"))) == "Loan written off."
    assert loan_row(loan)["status"] == "WrittenOff"


def test_a_payment_reference_can_only_be_posted_once(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "SAM-BR"))
    finance = signed_in(pick("Finance"))
    loan = create_loan(officer, create_borrower(officer, rng), 3000)
    approve_fast_track(officer, finance, loan)
    reference = f"DN{rng.randrange(10**11, 10**12)}"
    first = loan_action(finance, loan, "Repayment", {"PaymentAmount": "100", "Channel": "DuitNow", "PaymentReference": reference})
    assert flash(finance.follow(first)) == "Payment posted."
    second = loan_action(finance, loan, "Repayment", {"PaymentAmount": "100", "Channel": "DuitNow", "PaymentReference": reference})
    assert "already been posted" in flash(finance.follow(second))
    assert query("SELECT COUNT(*) FROM lms.repayments WHERE reference = %s", (reference,))[0][0] == 1


def test_changes_to_another_branch_are_refused(pick, signed_in, rng):
    kch = signed_in(pick("LoanOfficer", "KCH-HQ"))
    borrower = create_borrower(kch, rng)
    loan = create_loan(kch, borrower, 3000)
    kch.follow(loan_action(kch, loan, "Submit", {"Consent": "true"}))
    sibu = signed_in(pick("LoanOfficer", "SBW-BR"))
    edit = {"Phone": "013-1234567", "Email": "", "AddressLine": "x", "Town": "Kuching", "MonthlyIncome": "5000", "MonthlyExpenses": "1000",
            "BankName": "BSN", "BankAccount": "1234567890123456", "BankAccountHolder": "Someone Else"}
    assert sibu.post(f"/Borrowers/{borrower}/Edit", edit, form_page=f"/Borrowers/{borrower}").status_code == 403
    assert loan_action(sibu, loan, "Approve").status_code == 403
    assert loan_action(sibu, loan, "Reject", {"Note": "x"}).status_code == 403
    assert loan_row(loan)["status"] == "Submitted"
    active = query("SELECT TOP 1 id FROM lms.loans WHERE status = 'Active' AND branch_code = 'KCH-HQ'")[0][0]
    collector = signed_in(pick("Collections", "SBW-BR"))
    assert loan_action(collector, active, "Action", {"ActionType": "Call", "Outcome": "x"}).status_code == 403


@pytest.mark.bureaudown
def test_an_unreachable_bureau_leaves_the_application_in_draft(pick, signed_in, rng):
    officer = signed_in(pick("LoanOfficer", "KCH-HQ"))
    borrower = query("SELECT TOP 1 id FROM lms.borrowers WHERE branch_code = 'KCH-HQ' ORDER BY id DESC")[0][0]
    loan = create_loan(officer, borrower, 4000)
    message = flash(officer.follow(loan_action(officer, loan, "Submit", {"Consent": "true"})))
    assert "could not be reached" in message and "stays in draft" in message
    assert loan_row(loan)["status"] == "Draft"
