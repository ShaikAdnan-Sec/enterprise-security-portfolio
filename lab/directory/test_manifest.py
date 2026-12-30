import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import manifest


@pytest.fixture(scope="module")
def plan(tmp_path_factory):
    out = tmp_path_factory.mktemp("population")
    subprocess.run([sys.executable, str(HERE.parent / "population" / "generate.py"), "--out", str(out)], check=True, capture_output=True)
    return manifest.load(out)


@pytest.fixture(scope="module")
def correct(plan):
    return manifest.build(*plan, set())


@pytest.fixture(scope="module")
def drawn(plan):
    return manifest.build(*plan, {"SC-02", "SC-12"})


def test_every_group_person_and_only_them_is_imported(plan, correct):
    directory, _ = plan
    expected = {a["account"] for a in directory["accounts"] if a["entity"] == "orvessa" and a["directory"] == "active_directory"}
    assert {u["sam"] for u in correct["users"]} == expected
    assert all(o.endswith("DC=corp,DC=orvessa,DC=internal") for o in correct["organizational_units"])
    assert correct["organizational_units"][0] == "OU=Orvessa,DC=corp,DC=orvessa,DC=internal"


def test_sc01_service_accounts_with_an_spn_get_a_weak_password_that_never_expires(correct):
    with_spn = [s for s in correct["services"] if s["spn"]]
    assert len(with_spn) == 7
    assert all(s["password"] == "weak" and s["never_expires"] for s in with_spn)
    assert all(s["password"] == "random" and not s["never_expires"] for s in correct["services"] if not s["spn"])


def test_sc03_the_helpdesk_holds_generic_all_over_a_group_nested_into_domain_admins(plan, correct):
    assert {"group": "Domain Admins", "member": manifest.TIER_ZERO} in correct["nested"]
    assert {"condition": "SC-03", "target": "AdminSDHolder", "principal": manifest.HELPDESK, "right": "GenericAll"} in correct["acl"]
    helpdesk = {m["member"] for m in correct["memberships"] if m["group"] == manifest.HELPDESK}
    directory, people = plan
    expected = {a["account"] for a in directory["admin_accounts"] if a["entity"] == "orvessa" and a["hr_status"] == "Active" and people[a["employee_id"]]["department_code"] == "ITS"}
    assert helpdesk == expected and len(expected) > 10


def test_sc81_the_service_desk_can_create_any_object_in_the_servers_ou(correct):
    assert {"condition": "SC-81", "target": manifest.SERVERS_OU, "principal": manifest.SERVICE_DESK, "right": "CreateChild"} in correct["acl"]
    assert manifest.SERVICE_DESK not in {m["group"] for m in correct["nested"]}


def test_sc07_llmnr_and_netbios_are_left_on(correct):
    assert correct["llmnr_and_netbios_hardened"] is False


def test_tier_zero_is_four_active_infrastructure_leads_in_protected_users(correct):
    leads = {m["member"] for m in correct["memberships"] if m["group"] == manifest.TIER_ZERO}
    assert len(leads) == 4 and leads == set(correct["protected_users"])
    servers = {m["member"] for m in correct["memberships"] if m["group"] == manifest.SERVER_ADMINS}
    assert not leads & servers


def test_sc02_both_outcomes(correct, drawn):
    assert correct["no_preauth"] == []
    assert len(drawn["no_preauth"]) == 1 and drawn["no_preauth"][0] in {s["sam"] for s in drawn["services"] if not s["spn"]}


def test_sc12_both_outcomes(correct, drawn):
    leavers = [u for u in correct["users"] if u["left"]]
    assert len(leavers) == 201 and not any(u["enabled"] for u in leavers)
    assert all(u["enabled"] for u in drawn["users"] if u["left"])
    assert all(u["enabled"] for u in correct["users"] if not u["left"])


def test_the_two_outcomes_differ_only_in_the_drawn_conditions(correct, drawn):
    same = {key for key in correct if correct[key] == drawn[key]}
    assert set(correct) - same == {"no_preauth", "users", "admins"}


def test_the_manifest_is_the_same_for_the_same_plan(plan, tmp_path):
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    directory = tmp_path / "plan"
    directory.mkdir()
    subprocess.run([sys.executable, str(HERE.parent / "population" / "generate.py"), "--out", str(directory)], check=True, capture_output=True)
    selection = tmp_path / "selection.json"
    selection.write_text(json.dumps({"draw": 1, "zone": "A", "enabled": ["SC-02", "SC-99"]}), encoding="utf-8")
    for out in (first, second):
        assert manifest.main(["--plan", str(directory), "--variants", str(selection), "--out", str(out)]) == 0
    assert first.read_bytes() == second.read_bytes()
    assert json.loads(first.read_text(encoding="utf-8"))["no_preauth"]


def test_every_user_has_a_name_of_its_own_in_its_organizational_unit(correct):
    seen = [(u["ou"], u["cn"]) for u in correct["users"]]
    assert len(seen) == len(set(seen))
    assert any(u["cn"] != u["name"] for u in correct["users"])
