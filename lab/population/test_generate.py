import datetime as dt
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import generate


@pytest.fixture(scope="module")
def built():
    gen = generate.Generator(generate.load_yaml("org-model.yaml"), generate.load_yaml("names.yaml"))
    plan = gen.run()
    return gen, plan


def test_deterministic(tmp_path):
    digests = []
    for i in range(2):
        gen = generate.Generator(generate.load_yaml("org-model.yaml"), generate.load_yaml("names.yaml"))
        plan = gen.run()
        out = tmp_path / str(i)
        generate.write_outputs(gen, plan, str(out))
        digests.append(generate.fingerprint(str(out)))
    assert digests[0] == digests[1]


def test_different_seed_changes_output(tmp_path):
    gen = generate.Generator(generate.load_yaml("org-model.yaml"), generate.load_yaml("names.yaml"), seed=1)
    plan = gen.run()
    generate.write_outputs(gen, plan, str(tmp_path))
    with open(os.path.join(os.path.dirname(generate.__file__), "SUMMARY.md"), encoding="utf-8") as f:
        assert generate.fingerprint(str(tmp_path)) not in f.read()


def test_headcounts_match_model(built):
    gen, _ = built
    for ent, cfg in gen.model["entities"].items():
        for dept in cfg["departments"]:
            actual = sum(1 for e in gen.employees if e["entity"] == ent and e["department_code"] == dept["code"])
            assert actual == dept["headcount"], (ent, dept["code"])
        execs = sum(1 for e in gen.employees if e["entity"] == ent and e["department_code"] == "EXEC")
        assert execs == len(cfg["executives"])


def test_unique_identifiers(built):
    gen, plan = built
    assert len({e["employee_id"] for e in gen.employees}) == len(gen.employees)
    for ent in gen.model["entities"]:
        accts = [a for a in plan["accounts"] if a["entity"] == ent]
        assert len({a["account"] for a in accts}) == len(accts)
    assert len({a["upn"] for a in plan["accounts"] + plan["admin_accounts"]}) == len(plan["accounts"]) + len(plan["admin_accounts"])
    assert all(len(a["account"]) <= 20 for a in plan["accounts"] + plan["admin_accounts"])


def test_reporting_lines_are_valid_trees(built):
    gen, _ = built
    by_id = {e["employee_id"]: e for e in gen.employees}
    roots = [e for e in gen.employees if not e["manager_id"]]
    assert len(roots) == len(gen.model["entities"])
    for e in gen.employees:
        seen = set()
        cur = e
        while cur["manager_id"]:
            assert cur["employee_id"] not in seen
            seen.add(cur["employee_id"])
            manager = by_id[cur["manager_id"]]
            assert manager["entity"] == cur["entity"]
            cur = manager


def test_lifecycle_dates_are_consistent(built):
    gen, _ = built
    as_of = dt.date.fromisoformat(gen.model["as_of"])
    for e in gen.employees:
        hire = dt.date.fromisoformat(e["hire_date"])
        assert hire <= as_of
        if e["termination_date"]:
            assert e["status"] == "Terminated"
            assert hire < dt.date.fromisoformat(e["termination_date"]) <= as_of
        if e["contract_end_date"]:
            assert e["employment_type"] == "Contractor"
            assert dt.date.fromisoformat(e["contract_end_date"]) > hire


def test_movers_keep_old_access(built):
    gen, plan = built
    movers = [e for e in gen.employees if e.get("previous_department_code")]
    assert movers
    retained = {(m["group"], m["member"]) for m in plan["memberships"] if m["reason"] == "retained after move"}
    for e in movers:
        assert (f"GG-{e['entity'][:3].upper()}-DEPT-{e['previous_department_code']}", e["account"]) in retained


def test_memberships_reference_existing_objects(built):
    _, plan = built
    groups = {g["name"] for g in plan["groups"]}
    users = {a["account"] for a in plan["accounts"]} | {a["account"] for a in plan["admin_accounts"]}
    for m in plan["memberships"]:
        assert m["group"] in groups
        assert m["member"] in (groups if m["member_type"] == "group" else users)


def test_security_team_matches_company_profile(built):
    gen, _ = built
    sec = [e for e in gen.employees if e["entity"] == "orvessa" and e["department_code"] == "SEC"]
    assert len(sec) == 14
    assert sum(1 for e in sec if e["team"] == "Security Operations") == 6
    assert sum(1 for e in sec if e["team"] == "GRC") == 3
    ciso = next(e for e in sec if e["title"] == "Chief Information Security Officer")
    cro = next(e for e in gen.employees if e["title"] == "Chief Risk Officer")
    assert ciso["manager_id"] == cro["employee_id"]


def test_non_human_identities_have_owners(built):
    _, plan = built
    assert all(s["owner_employee_id"] for s in plan["service_accounts"])
    assert all(r["owner_employee_id"] for r in plan["app_registrations"])
    assert sum(1 for s in plan["service_accounts"] if s["spn"]) >= 5
