import importlib.util
import io
import json
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("monitoring_switch", HERE / "aws" / "monitoring" / "switch.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)


@pytest.fixture
def github(monkeypatch):
    runs = {}

    def urlopen(request, timeout=None):
        workflow = request.full_url.split("/workflows/")[1].split("/")[0]
        return io.BytesIO(json.dumps({"workflow_runs": runs.get(workflow, [])}).encode())

    monkeypatch.setattr(switch.urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("GH_TOKEN", "token")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repository")
    monkeypatch.setenv("GITHUB_RUN_ID", "7")
    monkeypatch.setenv("AWS_SECURITY_ACCOUNT_ID", "444444444444")
    return runs


def test_the_platform_stays_on_while_another_zone_has_a_run_under_way(github, monkeypatch, capsys):
    github["zone-c-session.yml"] = [{"id": 9, "status": "waiting"}]
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setattr(switch, "assume", lambda kind: pytest.fail("nothing may be switched off"))
    switch.off(["zone-c.yml", "zone-c-session.yml"])
    assert "zone-c-session.yml still has a run under way" in capsys.readouterr().out


def test_the_run_that_asks_does_not_keep_the_platform_on_itself(github, monkeypatch):
    github["zone-a.yml"] = [{"id": 7, "status": "in_progress"}, {"id": 5, "status": "completed"}]
    assert switch.still_on(["zone-a.yml"], "token", "owner/repository", "7") is None


def test_the_nightly_sweep_switches_the_platform_off_whatever_runs(github, monkeypatch):
    github["zone-a.yml"] = [{"id": 9, "status": "in_progress"}]
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    asked = []
    monkeypatch.setattr(switch, "assume", lambda kind: asked.append(kind) or {})
    monkeypatch.setattr(switch, "remaining", lambda env: {"instances": [], "volumes": []})
    switch.off(["zone-a.yml"])
    assert asked == ["off"]


def test_the_switch_off_removes_the_server_and_its_disks_until_nothing_is_left(github, monkeypatch):
    left = [{"instances": ["i-1"], "volumes": ["vol-1"]}, {"instances": [], "volumes": []}]
    calls = []
    monkeypatch.setattr(switch, "assume", lambda kind: {})
    monkeypatch.setattr(switch, "remaining", lambda env: left.pop(0))
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: calls.append(arguments[:2]) or {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    switch.off()
    assert calls == [["ec2", "terminate-instances"], ["ec2", "wait"], ["ec2", "delete-volume"]]


def test_the_switch_off_fails_when_something_stays(github, monkeypatch):
    monkeypatch.setattr(switch, "assume", lambda kind: {})
    monkeypatch.setattr(switch, "remaining", lambda env: {"instances": ["i-1"], "volumes": []})
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    with pytest.raises(switch.SwitchError, match="Still left"):
        switch.off(minutes=0)


def test_the_build_waits_until_elastic_has_finished_its_first_set_up(github, monkeypatch):
    answers = ["starting", "", "ready"]
    monkeypatch.setattr(switch, "assume", lambda kind: {})
    monkeypatch.setattr(switch, "server", lambda env: "i-1")
    monkeypatch.setattr(switch, "answer", lambda instance, script, env, minutes=5: answers.pop(0))
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    switch.wait()
    assert answers == []


def test_the_wait_gives_up_after_its_time(github, monkeypatch):
    clock = iter(range(0, 10**6, 600))
    monkeypatch.setattr(switch, "assume", lambda kind: {})
    monkeypatch.setattr(switch, "server", lambda env: "i-1")
    monkeypatch.setattr(switch, "answer", lambda instance, script, env, minutes=5: "starting")
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(switch.time, "time", lambda: next(clock))
    with pytest.raises(switch.SwitchError, match="not set up within"):
        switch.wait()


def test_the_readiness_check_asks_for_the_set_up_to_have_finished_cleanly():
    assert "orvessa-monitoring-setup-1" in switch.READY and "'exited 0'" in switch.READY


def test_the_variables_hold_the_allowlist_as_single_addresses(github, monkeypatch, tmp_path):
    monkeypatch.setenv("LAB_ALLOWLIST", "203.0.113.10, 203.0.113.11/32")
    out = tmp_path / "monitoring.tfvars.json"
    switch.variables(out)
    assert json.loads(out.read_text(encoding="utf-8")) == {"security_account_id": "444444444444", "allowlist": ["203.0.113.10/32", "203.0.113.11/32"]}


def test_account_numbers_are_never_printed():
    assert switch.redact("arn:aws:iam::444444444444:role/x") == "arn:aws:iam::<account>:role/x"
