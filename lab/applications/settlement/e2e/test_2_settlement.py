import datetime as dt
import re
import time
from decimal import Decimal

import pytest

from helpers import balance, capture_file, query, soup, storage

PREPARE, APPROVE, COMPLIANCE = "Settlement.Prepare", "Settlement.Approve", "Settlement.Compliance"
OTHER_ACCOUNT = "NL03XXLB0000000002"


def open_days() -> list[dt.date]:
    names = re.findall(r"<Name>(\d{4}-\d{2}-\d{2})\.csv</Name>", storage("GET", "captures", {"restype": "container", "comp": "list"}).text)
    done = {row[0] for row in query("SELECT business_date FROM stl.capture_files")}
    return sorted(d for d in map(dt.date.fromisoformat, names) if d not in done)


def wait_for_bank(operator, batch: int) -> None:
    for _ in range(30):
        operator.act("/Batches?handler=Bank", {}, "/Batches")
        if query("SELECT status FROM stl.batches WHERE id = %s", (batch,))[0][0] == "Completed":
            return
        time.sleep(1)
    raise AssertionError("the bank did not report")


def latest_batch() -> int:
    return query("SELECT MAX(id) FROM stl.batches")[0][0]


def fingerprint(session, batch: int) -> str:
    return soup(session.get(f"/Batches/{batch}")).find("input", {"name": "fingerprint"})["value"]


def prepare(operator, day: dt.date) -> int:
    operator.post("/Captures?handler=Prepare", {"date": day.isoformat()}, "/Captures")
    batch = latest_batch()
    assert query("SELECT business_date, status FROM stl.batches WHERE id = %s", (batch,)) == [(day, "Prepared")]
    return batch


@pytest.fixture(scope="module")
def day() -> dt.date:
    return open_days()[0]


def test_a_later_day_cannot_jump_the_queue(signed_in, day):
    operator = signed_in(PREPARE)
    later = open_days()[1]
    assert "Imported" in operator.act("/Captures?handler=Import", {"date": later.isoformat()}, "/Captures")
    assert "Import the earlier capture files first" in operator.act("/Captures?handler=Prepare", {"date": later.isoformat()}, "/Captures")
    assert "Imported" in operator.act("/Captures?handler=Import", {"date": day.isoformat()}, "/Captures")
    assert "earlier business dates first" in operator.act("/Captures?handler=Prepare", {"date": later.isoformat()}, "/Captures")
    assert "already imported" in operator.act("/Captures?handler=Import", {"date": day.isoformat()}, "/Captures")


def test_the_preparer_cannot_approve_and_the_approver_cannot_prepare(signed_in, day):
    operator, controller = signed_in(PREPARE), signed_in(APPROVE)
    batch = prepare(operator, day)
    assert operator.post(f"/Batches/{batch}?handler=Approve", {"fingerprint": "x"}, f"/Batches/{batch}").headers["location"].startswith("https://localhost:8443/AccessDenied")
    assert controller.post("/Captures?handler=Import", {"date": day.isoformat()}, "/").headers["location"].startswith("https://localhost:8443/AccessDenied")
    assert query("SELECT status FROM stl.batches WHERE id = %s", (batch,))[0][0] == "Prepared"


def test_the_database_itself_refuses_one_person_approving_their_own_batch():
    import pymssql

    batch = latest_batch()
    with pytest.raises(pymssql.Error, match="ck_batches_four_eyes"):
        query("UPDATE stl.batches SET status = 'Approved', decided_by = prepared_by, decided_by_id = prepared_by_id WHERE id = %s", (batch,))


def test_a_hold_placed_after_preparation_stops_the_approval(signed_in, day):
    controller, officer, operator = signed_in(APPROVE), signed_in(COMPLIANCE), signed_in(PREPARE)
    batch = latest_batch()
    code = query("SELECT TOP 1 merchant_code FROM stl.batch_items WHERE batch_id = %s AND payout_eur > 0 AND merchant_code <> 'EU00137' ORDER BY payout_eur DESC", (batch,))[0][0]
    seen = fingerprint(controller, batch)
    assert "on hold" in officer.act(f"/Merchants/{code}?handler=Hold", {"hold": "true", "reason": "Sanctions screening hit under review"}, f"/Merchants/{code}")
    assert "changed after the batch was prepared" in controller.act(f"/Batches/{batch}?handler=Approve", {"fingerprint": seen}, f"/Batches/{batch}")
    assert "Refused" in controller.act(f"/Batches/{batch}?handler=Refuse", {"note": "Merchant placed on hold"}, f"/Batches/{batch}")

    before = balance(code)
    batch = prepare(operator, day)
    assert "signed payment file" in controller.act(f"/Batches/{batch}?handler=Approve", {"fingerprint": fingerprint(controller, batch)}, f"/Batches/{batch}")
    assert query("SELECT payout_eur, end_to_end_id FROM stl.batch_items WHERE batch_id = %s AND merchant_code = %s", (batch, code)) == [(0, None)]
    assert balance(code) > before
    wait_for_bank(operator, batch)
    assert "released" in officer.act(f"/Merchants/{code}?handler=Hold", {"hold": "false", "reason": "Cleared by the screening team"}, f"/Merchants/{code}")


def test_an_account_change_needs_a_second_person_and_reaches_the_payment_file(signed_in):
    operator, controller = signed_in(PREPARE), signed_in(APPROVE)
    day = query("SELECT MAX(business_date) FROM stl.capture_files")[0][0]
    code = query("SELECT TOP 1 merchant_code FROM stl.captures WHERE business_date = %s AND kind = 'Sale' AND merchant_code <> 'EU00137' GROUP BY merchant_code ORDER BY SUM(amount) DESC", (day,))[0][0]
    page = f"/Merchants/{code}"
    assert "not valid" in operator.act(f"{page}?handler=Request", {"iban": "NL04XXLB0000000002", "reason": "Called back"}, page)
    assert "Finance must approve" in operator.act(f"{page}?handler=Request", {"iban": OTHER_ACCOUNT, "reason": "Called back on the contract number"}, page)
    change = query("SELECT MAX(id) FROM stl.bank_changes")[0][0]
    assert "AccessDenied" in operator.post(f"{page}?handler=Decide", {"id": str(change), "approve": "true"}, page).headers["location"]
    assert query("SELECT iban FROM stl.merchants WHERE code = %s", (code,))[0][0] != OTHER_ACCOUNT
    assert "Account changed" in controller.act(f"{page}?handler=Decide", {"id": str(change), "approve": "true"}, page)

    if not query("SELECT 1 FROM stl.rates WHERE business_date = %s", (day,)):
        assert "Rates entered" in operator.act("/Rates", {"date": day.isoformat(), "myr": "0.2101", "sgd": "0.6702"})
    batch = prepare(operator, day)
    controller.act(f"/Batches/{batch}?handler=Approve", {"fingerprint": fingerprint(controller, batch)}, f"/Batches/{batch}")
    message = query("SELECT message_id FROM stl.batches WHERE id = %s", (batch,))[0][0]
    assert OTHER_ACCOUNT in storage("GET", f"payments/{message}.xml").text
    wait_for_bank(operator, batch)


def test_rates_are_checked_and_fixed_once_a_batch_uses_them(signed_in):
    operator = signed_in(PREPARE)
    used = query("SELECT MAX(business_date) FROM stl.batches WHERE status = 'Completed'")[0][0].isoformat()
    assert "already uses the rates" in operator.act("/Rates", {"date": used, "myr": "0.2", "sgd": "0.6"})
    for myr in ("4.75", "0", "0.0000001", "-0.2", "x"):
        assert "euro for one unit" in operator.act("/Rates", {"date": "2020-01-02", "myr": myr, "sgd": "0.6"})


def test_a_batch_waits_for_its_rates(signed_in):
    operator, controller = signed_in(PREPARE), signed_in(APPROVE)
    day = open_days()[0]
    assert "Imported" in operator.act("/Captures?handler=Import", {"date": day.isoformat()}, "/Captures")
    query("DELETE FROM stl.rates WHERE business_date = %s", (day,))
    assert "exchange rates" in operator.act("/Captures?handler=Prepare", {"date": day.isoformat()}, "/Captures")
    assert "Rates entered" in operator.act("/Rates", {"date": day.isoformat(), "myr": "0.2901", "sgd": "0.6702"})
    batch = prepare(operator, day)
    assert "finance must refuse it" in operator.act("/Rates", {"date": day.isoformat(), "myr": "0.2101", "sgd": "0.6702"})
    assert "Refused" in controller.act(f"/Batches/{batch}?handler=Refuse", {"note": "Ringgit rate mistyped"}, f"/Batches/{batch}")
    wrong = query("SELECT SUM(sales_eur) FROM stl.batch_items WHERE batch_id = %s", (batch,))[0][0]
    assert "0.290100" in controller.get(f"/Batches/{batch}").text
    assert "Rates replaced" in operator.act("/Rates", {"date": day.isoformat(), "myr": "0.2101", "sgd": "0.6702"})
    assert query("SELECT revision, eur_per_unit FROM stl.rates WHERE business_date = %s AND currency = 'MYR' ORDER BY revision", (day,)) == [(1, Decimal("0.290100")), (2, Decimal("0.210100"))]
    assert "0.290100" in controller.get(f"/Batches/{batch}").text
    batch = prepare(operator, day)
    assert query("SELECT SUM(sales_eur) FROM stl.batch_items WHERE batch_id = %s", (batch,))[0][0] < wrong
    assert "signed payment file" in controller.act(f"/Batches/{batch}?handler=Approve", {"fingerprint": fingerprint(controller, batch)}, f"/Batches/{batch}")
    wait_for_bank(operator, batch)


def test_bad_capture_files_are_refused_and_recorded(signed_in):
    operator = signed_in(PREPARE)
    day = dt.date(2025, 1, 2)
    unbalanced = capture_file(day, [("EU00001", "SALE", "MYR", "10.00")]).replace(b"T,1,10.00", b"T,1,99.00")
    storage("PUT", f"captures/{day}.csv", content=unbalanced)
    assert "does not agree" in operator.act("/Captures?handler=Import", {"date": day.isoformat()}, "/Captures")
    assert query("SELECT COUNT(*) FROM stl.audit_log WHERE action = 'captures.refused' AND entity = %s", (f"captures/{day}.csv",))[0][0] == 1
    storage("DELETE", f"captures/{day}.csv")


def test_a_file_that_cannot_be_imported_is_set_aside_by_finance(signed_in):
    operator, controller = signed_in(PREPARE), signed_in(APPROVE)
    first = query("SELECT MIN(business_date) FROM stl.capture_files")[0][0]
    gap = next(d for d in (first + dt.timedelta(days=n) for n in range(1, 10)) if d.weekday() == 5)
    storage("PUT", f"captures/{gap}.csv", content=b"H,ORVESSAPAY\n")
    assert gap in open_days()
    assert "AccessDenied" in operator.post("/Captures?handler=SetAside", {"date": gap.isoformat(), "reason": "x"}, "/Captures").headers["location"]
    assert "set aside" in controller.act("/Captures?handler=SetAside", {"date": gap.isoformat(), "reason": "Not a settlement day"}, "/Captures")
    assert f'value="{gap}"' not in controller.get("/Captures").text
    storage("PUT", f"captures/{gap}.csv", content=capture_file(gap, [("EU00001", "SALE", "MYR", "10.00")]))
    assert f'value="{gap}"' in controller.get("/Captures").text
    storage("DELETE", f"captures/{gap}.csv")


def test_a_day_before_settlement_began_is_refused_and_holds_nothing_up(signed_in):
    day = dt.date(2025, 1, 3)
    storage("PUT", f"captures/{day}.csv", content=capture_file(day, [("EU00001", "SALE", "MYR", "10.00")], start=8_000_000))
    page = signed_in(PREPARE).get("/Captures").text
    assert f'value="{day}"' not in page
    assert "before settlement began" in signed_in(PREPARE).act("/Captures?handler=Import", {"date": day.isoformat()}, "/Captures")
    storage("DELETE", f"captures/{day}.csv")


@pytest.mark.bankdown
def test_an_approved_batch_stays_open_until_the_bank_reports(signed_in):
    operator, controller = signed_in(PREPARE), signed_in(APPROVE)
    for waiting in open_days():
        operator.act("/Captures?handler=Import", {"date": waiting.isoformat()}, "/Captures")
    day = query("""SELECT MIN(f.business_date) FROM stl.capture_files f
                   WHERE NOT EXISTS (SELECT 1 FROM stl.batches b WHERE b.business_date = f.business_date AND b.status <> 'Refused')""")[0][0]
    if not query("SELECT 1 FROM stl.rates WHERE business_date = %s", (day,)):
        operator.act("/Rates", {"date": day.isoformat(), "myr": "0.2101", "sgd": "0.6702"})
    batch = prepare(operator, day)
    controller.act(f"/Batches/{batch}?handler=Approve", {"fingerprint": fingerprint(controller, batch)}, f"/Batches/{batch}")
    assert "not reported yet" in operator.act("/Batches?handler=Bank", {}, "/Batches")
    message = query("SELECT message_id FROM stl.batches WHERE id = %s", (batch,))[0][0]

    forged = storage("GET", "bank-status/" + query("SELECT TOP 1 message_id FROM stl.batches WHERE status = 'Completed' AND payments > 0 ORDER BY id DESC")[0][0] + ".xml").content
    storage("PUT", f"bank-status/{message}.xml", content=forged)
    storage("PUT", f"bank-status/{message}.xml.jws", content=b"e30..AAAA")
    assert "signature" in operator.act("/Batches?handler=Bank", {}, "/Batches")
    assert query("SELECT status FROM stl.batches WHERE id = %s", (batch,))[0][0] == "Released"
    for suffix in ("xml", "xml.jws"):
        assert storage("DELETE", f"bank-status/{message}.{suffix}").status_code == 202
