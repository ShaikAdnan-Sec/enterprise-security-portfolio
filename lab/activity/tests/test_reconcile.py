import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import reconcile

LOAN_PLAN = [{"id": "d-1", "account": "jlim", "upn": "jlim@sendera.local", "files": [], "actions": [
    {"action": "draft_application"}, {"action": "view_loans"}, {"action": "record_contact"}]}]
LOAN_DONE = [{"session": "d-1", "action": a, "outcome": "done"}
             for a in ("sign_in", "draft_application", "view_loans", "record_contact", "sign_out")]
LOAN_AUDIT = ["jlim,auth.login", "jlim,borrower.created", "jlim,loan.created", "jlim,collection.action_added", "jlim,auth.logout", "svc-lms-job,data.migrated"]
LOAN_LOG = ['{"Message":"lms.auth.login_succeeded user=jlim ip=10.0.0.1","{OriginalFormat}":"lms.auth.login_succeeded user={User} ip={Ip}"}']
OFFICE_USER = "mei.tan@orvessa.example"
OFFICE_PLAN = [{"id": "d-2", "account": "mei.tan", "upn": OFFICE_USER, "files": [], "actions": [
    {"action": "search_customer"}, {"action": "view_customer"}]}]
OFFICE_DONE = [{"session": "d-2", "action": a, "outcome": "done"} for a in ("sign_in", "search_customer", "view_customer", "sign_out")]
OFFICE_LOG = [{"event": "sign_in", "username": OFFICE_USER}, {"event": "sign_out", "username": OFFICE_USER},
              {"event": "staff_action", "action": "customer_search", "actor": OFFICE_USER},
              {"event": "staff_action", "action": "customer_viewed", "actor": OFFICE_USER}]
FILE_PLAN = [{"id": "d-3", "account": "Mei.Tan", "files": [
    {"share": "FS-ORV-FIN", "path": "Month End/Accruals 2026-12.csv", "operation": "read"},
    {"share": "FS-ORV-FIN", "path": "Payables/Invoice Register 2026-12.csv", "operation": "write"}]}]
FILE_EVENTS = [
    {"id": 4624, "account": "mei.tan", "logon_type": 2, "success": True},
    {"id": 5140, "account": "mei.tan", "share": "FS-ORV-FIN", "success": True},
    {"id": 5145, "account": "mei.tan", "share": "FS-ORV-FIN", "path": "Month End\\Accruals 2026-12.csv", "access": 0x120089, "kind": "file", "success": True},
    {"id": 5145, "account": "mei.tan", "share": "FS-ORV-FIN", "path": "Payables\\Invoice Register 2026-12.csv", "access": 0x12019F, "kind": "file", "success": True},
    {"id": 5145, "account": "mei.tan", "share": "FS-ORV-FIN", "path": "Payables", "access": 0x100081, "kind": "folder", "success": True},
    {"id": 4624, "account": "DWM-3", "logon_type": 2, "success": True},
    {"id": 5140, "account": "mei.tan", "share": "IPC$", "success": True}]
OTHER_FILE = {"id": 5145, "account": "mei.tan", "share": "FS-ORV-HRM", "path": "Payroll\\Payroll Changes 2026-12.csv", "access": 1, "kind": "file", "success": True}


@pytest.fixture
def write(tmp_path):
    def lines(name, values):
        path = tmp_path / name
        path.write_text("".join((v if isinstance(v, str) else json.dumps(v)) + "\n" for v in values), encoding="utf-8")
        return str(path)
    return lines


@pytest.fixture
def loan(write):
    def run(audit=LOAN_AUDIT, performed=LOAN_DONE, log=LOAN_LOG):
        return reconcile.main(["loan-system", "--plan", write("plan", LOAN_PLAN), "--performed", write("performed", performed),
                               "--audit", write("audit", audit), "--log", write("log", log)])
    return run


@pytest.fixture
def office(write):
    def run(log=OFFICE_LOG):
        return reconcile.main(["back-office", "--plan", write("plan", OFFICE_PLAN), "--performed", write("performed", OFFICE_DONE),
                               "--log", write("log", ["Server listening", *log])])
    return run


@pytest.fixture
def files(write):
    def run(events=FILE_EVENTS):
        return reconcile.main(["files", "--plan", write("plan", FILE_PLAN), "--events", write("events", events)])
    return run


def without(values, index):
    return values[:index] + values[index + 1:]


def test_matching_telemetry_passes(loan, office, files):
    assert loan() == 0
    assert office() == 0
    assert files() == 0


@pytest.mark.parametrize("index", range(5))
def test_a_missing_loan_system_record_fails(loan, index):
    assert loan(audit=without(LOAN_AUDIT, index)) == 1


@pytest.mark.parametrize("index", range(4))
def test_a_missing_back_office_record_fails(office, index):
    assert office(log=without(OFFICE_LOG, index)) == 1


@pytest.mark.parametrize("index", range(4))
def test_a_missing_windows_event_fails(files, index):
    assert files(events=without(FILE_EVENTS, index)) == 1


def test_a_missing_or_extra_sign_in_fails(loan):
    assert loan(log=[]) == 1
    assert loan(log=[*LOAN_LOG, "lms.auth.login_succeeded user=other ip=10.0.0.2"]) == 1


def test_activity_nobody_scheduled_fails(loan, office, capsys):
    assert loan(audit=[*LOAN_AUDIT, "intruder,report.exported"]) == 1
    assert office(log=[*OFFICE_LOG, {"event": "staff_action", "action": "customers_exported", "actor": "intruder"}]) == 1
    assert capsys.readouterr().err.count("intruder") == 2


@pytest.mark.parametrize("extra", [
    OTHER_FILE,
    {**OTHER_FILE, "success": False},
    {**OTHER_FILE, "kind": "missing"},
    {**OTHER_FILE, "share": "C$"},
    {**FILE_EVENTS[2], "access": 0x2},
    {**FILE_EVENTS[2], "access": 0x10000},
    {**FILE_EVENTS[2], "access": 0x40000},
    {**FILE_EVENTS[2], "access": 0x80000},
    {**FILE_EVENTS[4], "path": "Payroll"},
    {"id": 5140, "account": "intruder$", "share": "FS-ORV-FIN", "success": True},
    {"id": 5140, "account": "mei.tan", "share": "FS-ORV-HRM", "success": True},
    {"id": 5140, "account": "intruder", "share": "FS-ORV-FIN", "success": True},
    {"id": 4624, "account": "intruder", "logon_type": 2, "success": True},
    {"id": 4624, "account": "intruder", "logon_type": 10, "success": True},
])
def test_unscheduled_windows_activity_fails_and_is_counted(files, capsys, extra):
    assert files(events=[*FILE_EVENTS, extra]) == 1
    assert "| Anything not scheduled | 0 | 0 |" not in capsys.readouterr().out


def test_a_refused_access_does_not_count_as_the_scheduled_one(files):
    assert files(events=[*FILE_EVENTS[:2], {**FILE_EVENTS[2], "success": False}, *FILE_EVENTS[3:]]) == 1


def test_writing_a_document_does_not_count_as_reading_it(files):
    assert files(events=[*FILE_EVENTS[:2], {**FILE_EVENTS[2], "access": 0x12019F}, *FILE_EVENTS[3:]]) == 1


@pytest.mark.parametrize("change", [
    lambda steps: steps[:3] + steps[4:],
    lambda steps: [{**s, "outcome": "failed"} if s["action"] == "view_loans" else s for s in steps],
    lambda steps: [{**s, "outcome": "nothing to do"} if s["action"] == "draft_application" else s for s in steps],
    lambda steps: [*steps, {"session": "d-9", "action": "sign_in", "outcome": "done"}],
])
def test_the_agents_own_record_must_cover_every_step(loan, change):
    assert loan(performed=change(LOAN_DONE)) == 1


@pytest.mark.parametrize("event", ["auth.login_failed", "auth.account_locked", "authz.denied"])
def test_a_refusal_in_the_loan_system_log_fails(loan, event):
    assert loan(log=[*LOAN_LOG, f"lms.{event} user=jlim reason=x ip=10.0.0.1"]) == 1


def test_an_empty_worklist_is_reported_not_hidden(loan, capsys):
    done = [{**d, "outcome": "nothing to do"} if d["action"] == "record_contact" else d for d in LOAN_DONE]
    audit = [a for a in LOAN_AUDIT if "collection" not in a]
    assert loan(audit=audit, performed=done) == 0
    assert "Of 3 scheduled actions, 2 were carried out and 1 found an empty worklist" in capsys.readouterr().out


def test_an_empty_plan_is_not_a_pass(write, files):
    assert reconcile.main(["files", "--plan", write("none", [""]), "--events", write("events", FILE_EVENTS)]) == 1
