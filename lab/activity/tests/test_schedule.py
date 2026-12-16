import collections
import datetime as dt
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parent / "population")]

import generate
import schedule

WEDNESDAY = dt.date(2026, 12, 16)
SUNDAY = dt.date(2026, 12, 20)
CHRISTMAS = dt.date(2026, 12, 25)


@pytest.fixture(scope="session")
def workforce(tmp_path_factory):
    out = tmp_path_factory.mktemp("workforce")
    gen = generate.Generator(generate.load_yaml("org-model.yaml"), generate.load_yaml("names.yaml"))
    generate.write_outputs(gen, gen.run(), str(out))
    return schedule.load_workforce(out)


@pytest.fixture(scope="session")
def model():
    return yaml.safe_load((ROOT / "model.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def planner(model, workforce):
    return schedule.Schedule(model, *workforce)


@pytest.fixture(scope="session")
def wednesday(planner):
    return planner.day(WEDNESDAY)


def when(text):
    return dt.datetime.fromisoformat(text)


def test_same_day_is_identical_and_other_days_differ(model, workforce, planner, wednesday):
    again = schedule.Schedule(model, *workforce).day(WEDNESDAY)
    assert schedule.digest(again) == schedule.digest(wednesday)
    assert schedule.digest(planner.day(WEDNESDAY + dt.timedelta(days=1))) != schedule.digest(wednesday)


def test_one_persons_day_does_not_depend_on_anyone_else(model, workforce, wednesday):
    employees, plan = workforce
    chosen = wednesday[100]
    alone = [e for e in employees if chosen["id"].endswith(e["employee_id"])]
    assert schedule.Schedule(model, alone, plan).day(WEDNESDAY) == [chosen]


def test_only_people_employed_that_day_work(workforce, wednesday):
    people = {e["employee_id"]: e for e in workforce[0]}
    for session in wednesday:
        person = people[session["id"].split("-")[1]]
        assert person["hire_date"] <= "2026-12-16"
        assert not person["termination_date"] or person["termination_date"] >= "2026-12-16"
        assert not person["contract_end_date"] or person["contract_end_date"] >= "2026-12-16"
    assert any(e["termination_date"] and e["termination_date"] < "2026-12-16" for e in workforce[0])


def test_everything_happens_between_logon_and_logoff_in_order(wednesday):
    for session in wednesday:
        assert when(session["logon"]) < when(session["logoff"])
        for events in (session["files"], session["actions"]):
            times = [when(e["at"]) for e in events]
            assert times == sorted(times)
            assert all(when(session["logon"]) < t < when(session["logoff"]) for t in times)


def test_weekends_and_holidays_leave_only_the_teams_that_work_them(planner, wednesday):
    always = {"CSP", "FRD", "ITO"}
    for day in (SUNDAY, CHRISTMAS):
        sessions = planner.day(day)
        assert {s["department"] for s in sessions} == always
        assert 300 < len(sessions) < len(wednesday) / 4


def test_nobody_works_more_than_five_days_a_week(planner):
    monday = WEDNESDAY - dt.timedelta(days=WEDNESDAY.weekday())
    worked = collections.Counter(s["id"].split("-")[1] for n in range(7) for s in planner.day(monday + dt.timedelta(days=n)))
    assert max(worked.values()) == 5


def test_nobody_starts_again_without_rest(planner):
    ended = {}
    for n in range(28):
        for session in planner.day(dt.date(2026, 12, 7) + dt.timedelta(days=n)):
            person = session["id"].split("-")[1]
            if person in ended:
                assert when(session["logon"]) - ended[person] >= dt.timedelta(hours=8), session["id"]
            ended[person] = when(session["logoff"])


def test_a_contract_ending_tonight_has_no_shift_into_tomorrow(workforce, planner):
    crossing = 0
    for employee in [e for e in workforce[0] if e["department_code"] == "CSP" and e["status"] == "Active" and not e["contract_end_date"]][:60]:
        for n in range(21):
            day = WEDNESDAY + dt.timedelta(days=n)
            session = planner.session(employee, day)
            last_day = planner.session({**employee, "contract_end_date": day.isoformat()}, day)
            if session and when(session["logoff"]).date() > day:
                crossing += 1
                assert last_day is None
            else:
                assert last_day == session
    assert crossing > 10


def test_people_work_in_their_own_time_zone(planner, wednesday):
    for sessions, amsterdam in ((wednesday, 1), (planner.day(dt.date(2027, 7, 14)), 2)):
        offsets = {s["entity"]: when(s["logon"]).utcoffset() for s in sessions}
        assert offsets["europe"] == dt.timedelta(hours=amsterdam)
        assert offsets["sendera"] == dt.timedelta(hours=8)


def test_sarawak_holidays_close_sendera_only(planner):
    entities = {s["entity"] for s in planner.day(dt.date(2027, 7, 22))}
    assert entities == {"orvessa", "europe"}


def test_a_person_never_reads_and_writes_the_same_document_in_a_day(wednesday):
    for session in wednesday:
        used = {kind: {(f["share"], f["path"]) for f in session["files"] if f["operation"] == kind} for kind in ("read", "write")}
        assert not used["read"] & used["write"]


def test_files_are_opened_only_through_shares_the_person_belongs_to(workforce, wednesday):
    direct = collections.defaultdict(set)
    for m in workforce[1]["memberships"]:
        direct[m["member"]].add(m["group"])
    for session in wednesday:
        groups = direct[session["account"]]
        reachable = groups | {g for group in groups for g in direct[group]}
        assert all(f"{f['share']}-RW" in reachable for f in session["files"])


def test_old_department_access_is_used_rarely_and_only_to_read(planner):
    stale = [f for n in range(5) for s in planner.day(dt.date(2026, 12, 14 + n)) for f in s["files"]
             if planner.shares[s["account"]][f"{f['share']}-RW"]]
    assert 0 < len(stale) < 60
    assert all(f["operation"] == "read" for f in stale)


def test_every_share_has_documents(model, planner):
    codes = {share.split("-")[2] for held in planner.shares.values() for share in held}
    assert codes == set(model["files"]["documents"])


def test_application_roles_match_the_applications(model):
    applications = ROOT.parent / "applications"
    loader = (applications / "orvessapay" / "loader" / "load.py").read_text(encoding="utf-8")
    loan_model = (applications / "loan-system" / "tools" / "lms_tools" / "model.py").read_text(encoding="utf-8")
    for code, duty in model["departments"]["sendera"].items():
        if "role" in duty:
            assert f'"{code}": "{duty["role"]}"' in loan_model
    for name, code in {"Customer Support": "CSP", "Fraud Operations": "FRD", "Compliance": "CMP"}.items():
        assert f'"{name}": "{model["departments"]["orvessa"][code]["role"]}"' in loader


def test_sample_covers_every_role_and_respects_the_limit(wednesday):
    picked = schedule.sample(wednesday, "loan-system", 12, limit=3)
    assert len(picked) == 12
    assert {s["role"] for s in picked} >= {"LoanOfficer", "CreditAssessor", "Collections", "Finance", "CustomerService"}
    assert all(1 <= len(s["actions"]) <= 3 for s in picked)
    files = schedule.sample(wednesday, "files", 6, entity="sendera")
    assert len({s["department"] for s in files}) == 5
    assert {s["entity"] for s in files} == {"sendera"}


def test_summary_is_current(planner):
    assert schedule.summary(planner, schedule.REFERENCE_DAY) == (ROOT / "SUMMARY.md").read_text(encoding="utf-8")


def test_readme_results_match_the_sample(wednesday):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    files = schedule.sample(wednesday, "files", 12, entity="orvessa", limit=8)
    used = {kind: {(s["account"], f["share"], f["path"]) for s in files for f in s["files"] if f["operation"] == kind} for kind in ("read", "write")}
    shares = {(account, share) for group in used.values() for account, share, _ in group}
    loan = schedule.sample(wednesday, "loan-system", 18, limit=5)
    office = schedule.sample(wednesday, "back-office", 15, limit=6)
    count = collections.Counter(a["action"] for s in loan + office for a in s["actions"])
    assert f"| {len(files)} | {len(used['read'])} documents read and {len(used['write'])} written, through {len(shares)} shares | 0 |" in readme
    assert (f"| {len(loan)} | {count['draft_application']} borrowers and loans created, {count['record_contact']} collections contacts, "
            f"{count['download_batch']} payment files downloaded | 0 |") in readme
    assert f"| {len(office)} | {count['search_customer']} customer searches, {count['view_customer']} customer records opened | 0 |" in readme
