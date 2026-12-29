import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("zone_a_switch", HERE / "aws" / "zone-a" / "switch.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)
sys.path.insert(0, str(HERE.parent / "directory"))
import manifest as directory


@pytest.fixture(scope="module")
def plan(tmp_path_factory):
    import subprocess
    out = tmp_path_factory.mktemp("population")
    subprocess.run([sys.executable, str(HERE.parent / "population" / "generate.py"), "--out", str(out)], check=True, capture_output=True)
    return directory.load(out)


def built(manifest):
    found = dict(switch.expectations(manifest))
    found.update(groups=len(manifest["groups"]), helpdesk_on_leads=["GenericAll"], service_desk_on_servers=["CreateChild"])
    return found


@pytest.mark.parametrize("variants", [set(), {"SC-02"}, {"SC-12"}, {"SC-02", "SC-12"}])
def test_a_forest_built_as_the_manifest_says_passes_in_every_outcome(plan, variants):
    manifest = directory.build(*plan, variants)
    assert switch.judge(built(manifest), manifest) == []


@pytest.mark.parametrize("change, failure", [
    ({"controllers": ["DC01"]}, "controllers"),
    ({"replication_failures": 2}, "replication_failures"),
    ({"llmnr_off": True}, "llmnr_off"),
    ({"spn_never_expires": 6}, "spn_never_expires"),
    ({"helpdesk_on_leads": ["ReadProperty"]}, "SC-03 GenericAll of the helpdesk"),
    ({"service_desk_on_servers": []}, "SC-81 CreateChild of the service desk"),
    ({"forest": "Windows2016Forest"}, "forest"),
])
def test_a_forest_that_differs_fails(plan, change, failure):
    manifest = directory.build(*plan, set())
    found = built(manifest)
    found.update(change)
    assert failure in switch.judge(found, manifest)


def test_a_drawn_condition_missing_from_the_forest_fails_without_naming_the_outcome(plan):
    manifest = directory.build(*plan, {"SC-02"})
    found = built(manifest)
    found["no_preauth"] = 0
    assert switch.judge(found, manifest) == ["no_preauth"]


def test_the_check_prints_the_same_lines_in_both_outcomes(plan):
    correct, drawn = directory.build(*plan, set()), directory.build(*plan, {"SC-02", "SC-12"})
    assert list(switch.expectations(correct)) == list(switch.expectations(drawn))


def test_the_inventory_reaches_both_controllers_through_session_manager_only(tmp_path, monkeypatch):
    monkeypatch.setattr(switch, "outputs", lambda: {"controllers": {"dc01": "i-1", "dc02": "i-2"}, "transfer_bucket": "bucket", "forest_secret": "orvessa-zone-a/forest-administrator"})
    out = tmp_path / "inventory.json"
    switch.inventory(out, tmp_path / "manifest.json")
    document = json.loads(out.read_text(encoding="utf-8"))["controllers"]
    assert document["vars"]["ansible_connection"] == "community.aws.aws_ssm" and document["vars"]["ansible_aws_ssm_bucket_name"] == "bucket"
    assert document["hosts"]["dc01"]["dns_order"] == ["10.10.20.10", "10.10.10.10"] and document["hosts"]["dc02"]["ansible_host"] == "i-2"


def test_the_switch_off_removes_each_kind_until_nothing_is_left(monkeypatch):
    left = {"instances": ["i-1"], "secrets": ["arn:secret"], "volumes": ["vol-1"], "addresses": ["eipalloc-1"]}
    calls = []
    monkeypatch.setattr(switch, "assume", lambda role, name: {})
    monkeypatch.setattr(switch, "remaining", lambda env: dict(left) if not calls else {k: [] for k in left})
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: calls.append(arguments[:2]) or {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    switch.off("arn:aws:iam::333333333333:role/lab-zone-a-off")
    assert ["ec2", "terminate-instances"] in calls and ["secretsmanager", "delete-secret"] in calls
    assert ["ec2", "delete-volume"] in calls and ["ec2", "release-address"] in calls


def test_the_switch_off_fails_when_something_stays(monkeypatch):
    monkeypatch.setattr(switch, "assume", lambda role, name: {})
    monkeypatch.setattr(switch, "remaining", lambda env: {"instances": ["i-1"], "secrets": [], "volumes": [], "addresses": []})
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    with pytest.raises(switch.SwitchError, match="1 instances"):
        switch.off("arn:aws:iam::333333333333:role/lab-zone-a-off", minutes=0)


def test_account_numbers_are_never_printed():
    assert switch.redact("arn:aws:iam::333333333333:role/x") == "arn:aws:iam::<account>:role/x"
