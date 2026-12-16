import datetime as dt
import os
import re
import time
import urllib.parse

from helpers import SAS_URL, capture_file, query, storage

PREPARE = "Settlement.Prepare"


def sas() -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(SAS_URL.partition("?")[2]))


def test_sc72_the_storage_token_in_the_configuration_is_account_wide_and_lasts_for_years():
    token = sas()
    assert dt.datetime.fromisoformat(token["se"]) - dt.datetime.now(dt.UTC) > dt.timedelta(days=4 * 365)
    assert set("rwdl") <= set(token["sp"])
    assert token["srt"] == "sco"
    assert "sip" not in token and "si" not in token


def test_sc72_whoever_holds_the_token_reads_every_merchants_bank_account():
    containers = re.findall(r"<Name>([a-z-]+)</Name>", storage("GET", params={"comp": "list"}).text)
    assert {"captures", "payments", "bank-status", "onboarding"} <= set(containers)
    listing = storage("GET", "payments", {"restype": "container", "comp": "list"}).text
    name = re.findall(r"<Name>([^<]+\.xml)</Name>", listing)[0]
    assert len(re.findall(r"<IBAN>[A-Z]{2}\d{2}", storage("GET", f"payments/{name}").text)) > 50


def test_sc72_whoever_holds_the_token_can_plant_sales_that_settlement_accepts(signed_in):
    day = dt.datetime.now(dt.UTC).date()
    assert storage("PUT", f"captures/{day}.csv", content=capture_file(day, [("EU00009", "SALE", "SGD", "49000.00")])).status_code == 201
    assert "Imported 1 lines" in signed_in(PREPARE).act("/Captures?handler=Import", {"date": day.isoformat()}, "/Captures")
    assert query("SELECT amount FROM stl.captures WHERE merchant_code = 'EU00009' AND business_date = %s", (day,)) == [(49000,)]


def executed_message() -> str:
    return query("SELECT TOP 1 message_id FROM stl.batches WHERE status = 'Completed' AND payments > 0 ORDER BY id")[0][0]


def blob(path: str) -> bytes:
    response = storage("GET", path)
    assert response.status_code == 200, f"{path}: {response.status_code}"
    return response.content


def bank_answer(path: str) -> bytes:
    for _ in range(30):
        response = storage("GET", path)
        if response.status_code == 200:
            return response.content
        time.sleep(1)
    raise AssertionError(f"the bank did not write {path}")


def test_sc72_a_changed_payment_file_is_still_refused_by_the_bank():
    message = executed_message()
    tampered = re.sub(rb"<IBAN>[A-Z]{2}\d{2}[A-Z0-9]+</IBAN>", b"<IBAN>NL03XXLB0000000002</IBAN>", blob(f"payments/{message}.xml"))
    assert storage("PUT", "payments/OEBV-FORGED.xml", content=tampered).status_code == 201
    assert storage("PUT", "payments/OEBV-FORGED.xml.jws", content=blob(f"payments/{message}.xml.jws")).status_code == 201
    assert bank_answer("bank-status/OEBV-FORGED.xml.refused") == b"signature not valid"
    assert storage("GET", "bank-status/OEBV-FORGED.xml").status_code == 404


def test_sc72_a_copied_payment_file_is_not_paid_again():
    message = executed_message()
    for suffix in ("xml", "xml.jws"):
        assert storage("PUT", f"payments/OEBV-REPLAY.{suffix}", content=blob(f"payments/{message}.{suffix}")).status_code == 201
    assert bank_answer("bank-status/OEBV-REPLAY.xml.refused") == b"file name does not match the message"


def test_sc72_deleting_the_banks_report_brings_the_same_report_back_without_paying_again():
    message = executed_message()
    before = {suffix: blob(f"bank-status/{message}.{suffix}") for suffix in ("xml", "xml.jws")}
    assert storage("DELETE", f"bank-status/{message}.xml").status_code == 202
    assert bank_answer(f"bank-status/{message}.xml") == before["xml"]
    for suffix in ("xml", "xml.jws"):
        storage("DELETE", f"bank-status/{message}.{suffix}")
    assert {suffix: bank_answer(f"bank-status/{message}.{suffix}") for suffix in before} == before


def test_sc72_the_token_does_not_open_the_banks_own_storage():
    own = SAS_URL.partition("?")[0]
    other = f"{own.rpartition('/')[0]}/{os.environ['BANK_STORAGE_ACCOUNT']}?{SAS_URL.partition('?')[2]}"
    assert storage("GET", params={"comp": "list"}, url=other).status_code == 403


def test_a_file_the_bank_cannot_read_does_not_stop_it():
    assert storage("PUT", "payments/OEBV-BROKEN.xml", content=b"x" * (51 * 1024 * 1024)).status_code == 201
    assert storage("PUT", "payments/OEBV-BROKEN.xml.jws", content=b"not a signature").status_code == 201
    assert bank_answer("bank-status/OEBV-BROKEN.xml.refused").startswith(b"file cannot be used")
    message = executed_message()
    assert storage("DELETE", f"bank-status/{message}.xml").status_code == 202
    bank_answer(f"bank-status/{message}.xml")
