import csv
import datetime as dt
import json
import random
import string

import pytest

from settlement_tools import calendar, data

DAY = dt.date(2026, 12, 15)


def rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def output(tmp_path_factory):
    folder = tmp_path_factory.mktemp("data")
    plan, people = [], []
    for number, (department, hired, status) in enumerate([("SET", "2024-01-01", "Active"), ("EFN", "2026-12-01", "Active"), ("ERK", "2023-01-01", "Active"), ("EMG", "2023-01-01", "Terminated")], 1):
        identifier = f"OEU{number:05d}"
        plan.append({"employee_id": identifier, "upn": f"Person{number}@orvessa.example"})
        people.append({"employee_id": identifier, "entity": "europe", "display_name": f"P {number}", "given_name": "P", "family_name": str(number),
                       "department_code": department, "hire_date": hired, "status": status})
    people.append(people[0] | {"employee_id": "ORV00001", "entity": "orvessa"})
    (folder / "directory_plan.json").write_text(json.dumps({"accounts": plan}), encoding="utf-8")
    data.write_csv(folder / "hr_employees.csv", people, list(people[0]))
    staff = data.generate(folder, folder / "out", 7, "small", dt.date(2026, 12, 16))
    return folder / "out", staff


def test_every_iban_has_valid_check_digits_and_a_bank_code_no_bank_uses(output):
    for merchant in rows(output[0] / "onboarding" / "merchants.csv"):
        iban = merchant["iban"]
        assert int("".join(str(int(c, 36)) for c in iban[4:] + iban[:4])) % 97 == 1
        assert iban[4:8] in ("XXLB", "9999", "X999") or iban[4:7] == "999"


def test_exactly_one_merchant_has_a_closed_account(output):
    assert [m["code"] for m in rows(output[0] / "onboarding" / "merchants.csv") if m["iban"].endswith("404")] == [data.CLOSED_ACCOUNT_MERCHANT]


def test_capture_files_balance_and_name_registered_merchants(output):
    known = {m["code"] for m in rows(output[0] / "onboarding" / "merchants.csv")}
    files = sorted((output[0] / "captures").glob("*.csv"))
    assert len(files) == 30
    for path in files:
        header, *lines, trailer = path.read_text(encoding="utf-8").splitlines()
        assert header == f"H,ORVESSAPAY,{path.stem}"
        cells = [line.split(",") for line in lines]
        assert {c[2] for c in cells} <= known
        assert trailer == f"T,{len(cells)},{sum(round(float(c[5]) * 100) for c in cells) / 100:.2f}"


def test_the_latest_day_has_no_rates_and_the_last_five_are_unsettled(output):
    rates = rows(output[0] / "onboarding" / "rates.csv")
    assert [r["settled"] for r in rates] == ["yes"] * 25 + ["no"] * 4
    assert max(r["business_date"] for r in rates) < max(p.stem for p in (output[0] / "captures").glob("*.csv"))


def test_staff_roles_follow_the_department_and_history_the_hire_date(output):
    assert [(p["role"], p["active"], p["history"]) for p in output[1]] == [
        ("Settlement.Prepare", "true", "true"), ("Settlement.Approve", "true", "false"), ("", "true", "true"), ("", "false", "false")]


def test_the_realm_gives_each_person_their_role_and_keeps_leavers_out(output):
    people = output[1]
    realm = data.realm(people, {p["username"]: "".join(random.choices(string.ascii_letters, k=20)) for p in people}, "secret", "https://localhost:8443")
    assert [u["clientRoles"] for u in realm["users"]] == [{"settlement": ["Settlement.Prepare"]}, {"settlement": ["Settlement.Approve"]}, {}, {}]
    assert [u["enabled"] for u in realm["users"]] == [True, True, True, False]
    assert realm["clients"][0]["attributes"]["pkce.code.challenge.method"] == "S256"


def test_the_same_seed_gives_the_same_day():
    book = data.merchants(random.Random(3), DAY)
    assert data.capture_file(random.Random(5), DAY, book, 50) == data.capture_file(random.Random(5), DAY, book, 50)


@pytest.mark.parametrize("day,open_", [("2026-12-25", False), ("2026-04-03", False), ("2026-04-06", False), ("2026-12-19", False), ("2026-12-24", True)])
def test_the_calendar_follows_target_closing_days(day, open_):
    assert calendar.is_business_day(dt.date.fromisoformat(day)) == open_
