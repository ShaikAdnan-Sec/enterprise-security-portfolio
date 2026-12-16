import datetime as dt
import re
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


def test_sc72_a_changed_payment_file_is_still_refused_by_the_bank():
    import time

    listing = storage("GET", "payments", {"restype": "container", "comp": "list"}).text
    name = re.findall(r"<Name>([^<]+)\.xml</Name>", listing)[0]
    original = storage("GET", f"payments/{name}.xml").content
    tampered = re.sub(rb"<IBAN>[A-Z]{2}\d{2}[A-Z0-9]+</IBAN>", b"<IBAN>NL03XXLB0000000002</IBAN>", original)
    assert storage("PUT", "payments/OEBV-FORGED.xml", content=tampered).status_code == 201
    assert storage("PUT", "payments/OEBV-FORGED.xml.jws", content=storage("GET", f"payments/{name}.xml.jws").content).status_code == 201
    for _ in range(20):
        if storage("GET", "bank-status/OEBV-FORGED.xml.refused").status_code == 200:
            break
        time.sleep(1)
    else:
        raise AssertionError("the bank did not refuse the changed file")
    assert storage("GET", "bank-status/OEBV-FORGED.xml").status_code == 404
