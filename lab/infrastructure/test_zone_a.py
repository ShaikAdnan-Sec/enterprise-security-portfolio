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
    found.update(groups=len(manifest["groups"]), users_on_dc02=found["users"], protected_users=list(reversed(manifest["protected_users"])),
                 helpdesk_on_adminsdholder=["GenericAll"], helpdesk_on_leads=["GenericAll"], service_desk_on_servers=["CreateChild"])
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
    ({"helpdesk_on_leads": ["ReadProperty"]}, "SC-03 GenericAll of the helpdesk (leads)"),
    ({"helpdesk_on_adminsdholder": []}, "SC-03 GenericAll of the helpdesk (adminsdholder)"),
    ({"service_desk_on_servers": []}, "SC-81 CreateChild of the service desk"),
    ({"forest": "Windows2016Forest"}, "forest"),
    ({"users_on_dc02": 12}, "replicated to DC02"),
    ({"protected_users": ["adm-someone.else"]}, "protected_users"),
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


def test_init_finds_the_state_backend_from_the_account_and_needs_no_local_file(monkeypatch):
    asked, ran = [], []
    answers = {"sts": {"Account": "111111111111"}, "kms": {"KeyMetadata": {"Arn": "arn:aws:kms:ap-southeast-5:111111111111:key/k"}}, "s3api": {}}
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: asked.append(arguments[0]) or answers[arguments[0]])
    monkeypatch.setattr(switch, "terraform", lambda arguments: ran.append(arguments))
    switch.init()
    assert "-backend-config=bucket=orvessa-lab-tfstate-111111111111" in ran[0] and "-backend-config=use_lockfile=true" in ran[0]
    assert not any("backend.hcl" in part for part in ran[0])


def test_only_an_old_lock_is_cleared():
    assert switch.stale({"Created": "2026-01-01T00:00:00Z"}, now=time_of("2026-01-01T04:00:00"))
    assert not switch.stale({"Created": "2026-01-01T00:00:00Z"}, now=time_of("2026-01-01T01:00:00"))
    assert not switch.stale({})


def time_of(text):
    import time
    return time.mktime(time.strptime(text, "%Y-%m-%dT%H:%M:%S")) - time.timezone


def test_the_build_waits_until_each_new_controller_answers_a_command(monkeypatch):
    asked = []
    monkeypatch.setattr(switch, "run_on", lambda instance, script, minutes=10: asked.append(instance) or {"up": True})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    switch.registered(["i-1", "i-2"])
    assert asked == ["i-1", "i-2"]


def test_long_steps_over_session_manager_have_an_hour(tmp_path, monkeypatch):
    monkeypatch.setattr(switch, "outputs", lambda: {"controllers": {"dc01": "i-1", "dc02": "i-2"}, "transfer_bucket": "b", "forest_secret": "s"})
    out = tmp_path / "inventory.json"
    switch.inventory(out, tmp_path / "manifest.json")
    assert json.loads(out.read_text(encoding="utf-8"))["controllers"]["vars"]["ansible_aws_ssm_timeout"] == 3600


def test_every_job_that_calls_the_switch_off_may_sign_in_to_aws():
    import yaml
    jobs = yaml.safe_load((HERE.parents[1] / ".github" / "workflows" / "zone-a.yml").read_text(encoding="utf-8"))["jobs"]
    callers = [job for job in jobs.values() if job.get("uses") == "./.github/workflows/zone-a-off.yml"]
    assert len(callers) == 2 and all(job["permissions"]["id-token"] == "write" for job in callers)
    chained = [step for step in jobs[True]["steps"] if step.get("with", {}).get("role-chaining")]
    assert len(chained) == 7 and all(step["with"]["role-skip-session-tagging"] for step in chained)
    steps = jobs[True]["steps"]
    for index, step in enumerate(steps):
        if "switch.py restart" in step.get("run", "") or "ansible-playbook" in step.get("run", ""):
            assert steps[index - 1].get("with", {}).get("role-chaining") and step["timeout-minutes"] <= 55


def test_the_wait_tries_again_while_a_new_server_has_not_registered_yet(monkeypatch):
    answers = [switch.SwitchError("aws ssm failed: (InvalidInstanceId) Instances not in a valid state"), {"up": True}, {"up": True}]
    def run_on(instance, script, minutes=10):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(switch, "run_on", run_on)
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    switch.registered(["i-1", "i-2"])
    assert answers == []


def test_the_wait_stops_on_any_other_error(monkeypatch):
    monkeypatch.setattr(switch, "run_on", lambda instance, script, minutes=10: (_ for _ in ()).throw(switch.SwitchError("AccessDenied")))
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    with pytest.raises(switch.SwitchError, match="AccessDenied"):
        switch.registered(["i-1"])


def restart_inventory(tmp_path):
    out = tmp_path / "inventory.json"
    out.write_text(json.dumps({"controllers": {"hosts": {"dc01": {"ansible_host": "i-1"}, "dc02": {"ansible_host": "i-2"}}}}), encoding="utf-8")
    return out


def test_a_restart_comes_from_ec2_and_waits_until_each_server_has_booted_again(tmp_path, monkeypatch):
    now = [10_000.0]
    boots = {"i-1": [1_000, 1_000, switch.SwitchError("The check on i-1 ended Failed: "), 10_050], "i-2": [2_000, 10_100]}
    rebooted = []
    def run_on(instance, script, minutes=10):
        answer = boots[instance].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return {"booted": answer}
    monkeypatch.setattr(switch, "run_on", run_on)
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: rebooted.append(arguments) or {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(switch.time, "time", lambda: now[0])
    switch.restart(restart_inventory(tmp_path), ["dc01", "dc02"])
    assert rebooted == [["ec2", "reboot-instances", "--instance-ids", "i-1", "i-2"]]
    assert boots == {"i-1": [], "i-2": []}


def test_a_restart_restarts_only_the_servers_named(tmp_path, monkeypatch):
    boots = {"i-2": [1_000, 10_100]}
    rebooted = []
    monkeypatch.setattr(switch, "run_on", lambda instance, script, minutes=10: {"booted": boots[instance].pop(0)})
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: rebooted.append(arguments) or {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(switch.time, "time", lambda: 10_000.0)
    switch.restart(restart_inventory(tmp_path), ["dc02"])
    assert rebooted == [["ec2", "reboot-instances", "--instance-ids", "i-2"]]


def test_a_clock_that_moves_back_is_not_taken_for_a_restart(tmp_path, monkeypatch):
    clock = iter(range(10_000, 10**7, 300))
    monkeypatch.setattr(switch, "run_on", lambda instance, script, minutes=10: {"booted": 900})
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(switch.time, "time", lambda: next(clock))
    with pytest.raises(switch.SwitchError, match="did not come back from its restart"):
        switch.restart(restart_inventory(tmp_path), ["dc01"])


def test_a_restart_stops_at_once_when_the_credentials_fail(tmp_path, monkeypatch):
    answers = [{"booted": 1_000}, switch.SwitchError("aws ssm send-command failed: (ExpiredToken) The security token included in the request is expired")]
    def run_on(instance, script, minutes=10):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(switch, "run_on", run_on)
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    with pytest.raises(switch.SwitchError, match="ExpiredToken"):
        switch.restart(restart_inventory(tmp_path), ["dc01"])


def test_a_server_that_never_boots_again_fails_the_build(tmp_path, monkeypatch):
    clock = iter(range(0, 10**6, 600))
    monkeypatch.setattr(switch, "run_on", lambda instance, script, minutes=10: {"booted": 1})
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(switch.time, "time", lambda: next(clock))
    with pytest.raises(switch.SwitchError, match="did not come back from its restart"):
        switch.restart(restart_inventory(tmp_path), ["dc01"])


def test_no_playbook_restarts_a_server_from_inside_its_session():
    playbooks = HERE.parent / "directory" / "ansible"
    for name in ("rename", "found", "sites", "join", "directory"):
        text = (playbooks / f"{name}.yml").read_text(encoding="utf-8")
        assert "shutdown" not in text and "win_reboot" not in text and "reboot: true" not in text


def test_every_change_to_the_directory_runs_as_the_forest_administrator_not_as_the_domain_controller():
    import yaml
    playbooks = HERE.parent / "directory" / "ansible"
    def tasks_of(tasks):
        for task in tasks:
            yield task
            for part in ("block", "rescue", "always"):
                yield from tasks_of(task.get(part, []))
    writers = [task for name in ("sites", "directory") for play in yaml.safe_load((playbooks / f"{name}.yml").read_text(encoding="utf-8")) if play["hosts"] == "dc01" for task in tasks_of(play["tasks"]) if "ansible.windows.win_powershell" in task]
    assert len(writers) == 3
    for task in writers:
        module = task["ansible.windows.win_powershell"]
        assert module["sensitive_parameters"] == [{"name": "Credential", "username": "ORVESSA\\Administrator", "password": "{{ forest_password }}"}]
        assert module["script"].startswith("param([pscredential] $Credential)")
    script = (HERE.parent / "directory" / "apply-manifest.ps1").read_text(encoding="utf-8")
    assert "[Parameter(Mandatory)] [pscredential] $Credential" in script
    assert "$PSDefaultParameterValues['*-AD*:Credential'] = $Credential" in script
    assert "-Credential $Credential" in script and "dsacls" not in script and "[ADSI]" not in script


def test_the_import_runs_on_windows_powershell_and_its_passwords_cannot_contain_part_of_a_name():
    script = (HERE.parent / "directory" / "apply-manifest.ps1").read_text(encoding="utf-8")
    assert "::Fill(" not in script and "::GetInt32(" not in script and "::GetString(" not in script
    assert "$alphabet = '0123456789!#$%&*+-=?@^_~'.ToCharArray()" in script
    assert "$characters.AddRange([char[]] 'Aa')" in script


def test_the_live_check_has_time_to_wait_for_sdprop(tmp_path, monkeypatch):
    asked = []
    inventory = restart_inventory(tmp_path)
    monkeypatch.setattr(switch, "run_on", lambda instance, script, minutes=10: asked.append(minutes) or {})
    monkeypatch.setattr(switch, "judge", lambda found, manifest: [])
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"users": [], "services": [], "no_preauth": [], "acl": [], "protected_users": []}), encoding="utf-8")
    monkeypatch.setattr(switch, "expectations", lambda manifest: {})
    switch.check(manifest, inventory)
    assert asked == [30]


def test_every_check_the_live_check_judges_has_a_printed_line(plan):
    built = directory.build(*plan, set())
    found = {name: value for name, value in switch.expectations(built).items()}
    found.update(groups=0, users_on_dc02=-1, protected_users=[], helpdesk_on_adminsdholder=[], helpdesk_on_leads=[], service_desk_on_servers=[])
    failures = switch.judge(found, built)
    assert sorted(failures) == sorted(switch.EXTRA_CHECKS)


def test_a_lost_first_command_is_asked_again_within_the_wait(monkeypatch):
    answers = [switch.SwitchError("The check on i-1 gave no answer within 5 minutes"), {"up": True}]
    def run_on(instance, script, minutes=10):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(switch, "run_on", run_on)
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    switch.registered(["i-1"])
    assert answers == []


def test_a_probe_never_waits_longer_than_five_minutes_for_one_answer(monkeypatch):
    asked = []
    monkeypatch.setattr(switch, "run_on", lambda instance, script, minutes=10: asked.append(minutes) or {"up": True})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    switch.registered(["i-1", "i-2"])
    assert asked and all(minutes <= 5 for minutes in asked)


def test_the_manifest_is_removed_from_dc01_even_when_the_import_fails():
    import yaml
    plays = yaml.safe_load((HERE.parent / "directory" / "ansible" / "directory.yml").read_text(encoding="utf-8"))
    block = next(task for play in plays for task in play["tasks"] if "block" in task)
    assert [task["name"] for task in block["block"]] == ["The manifest and the script that applies it", "Apply the manifest"]
    assert block["always"][0]["ansible.windows.win_file"]["state"] == "absent"


def test_switch_on_refuses_a_commit_whose_checks_have_not_all_passed():
    import yaml
    approval = yaml.safe_load((HERE.parents[1] / ".github" / "workflows" / "zone-a.yml").read_text(encoding="utf-8"))["jobs"]["approval"]
    assert approval["permissions"]["checks"] == "read"
    gate = approval["steps"][1]["run"]
    assert "check-runs" in gate and "windows-powershell directory" in gate


def test_the_audit_policy_covers_what_detection_on_a_domain_controller_needs():
    policy = switch.audit_policy()
    assert len(policy) == 24 and all(guid.startswith("{0cce92") and guid.endswith("-69ae-11d9-bed3-505054503030}") for guid in policy)
    assert policy["{0cce9240-69ae-11d9-bed3-505054503030}"] == "Success and Failure"
    assert policy["{0cce923c-69ae-11d9-bed3-505054503030}"] == "Success"
    assert policy["{0cce9227-69ae-11d9-bed3-505054503030}"] == "Success and Failure"


def test_a_domain_controller_audits_as_the_policy_says_only_when_every_subcategory_and_both_settings_match():
    policy = switch.audit_policy()
    found = {"subcategories": dict(policy), "subcategories_win": True, "command_lines": True}
    assert switch.audit_gaps(found, policy) == []
    found["subcategories"]["{0cce923c-69ae-11d9-bed3-505054503030}"] = "No Auditing"
    found["command_lines"] = False
    assert switch.audit_gaps(found, policy) == ["{0cce923c-69ae-11d9-bed3-505054503030}", "command_lines"]


def test_the_audit_check_waits_for_the_policy_to_reach_dc02(tmp_path, monkeypatch, capsys):
    policy = switch.audit_policy()
    answers = {"i-1": [{"subcategories": policy, "subcategories_win": True, "command_lines": True}], "i-2": [{"subcategories": {}}, {"subcategories": policy, "subcategories_win": True, "command_lines": True}]}
    monkeypatch.setattr(switch, "probe", lambda instance, script, deadline: answers[instance].pop(0))
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    switch.audited(restart_inventory(tmp_path))
    assert answers == {"i-1": [], "i-2": []} and "pass  dc02 audits as the policy says" in capsys.readouterr().out


def test_the_approval_job_reads_no_secret_because_environment_secrets_never_reach_it():
    import yaml

    workflow = yaml.safe_load((HERE.parents[1] / ".github" / "workflows" / "zone-a.yml").read_text(encoding="utf-8"))
    assert "environment" not in workflow["jobs"]["approval"]
    assert "secrets." not in json.dumps(workflow["jobs"]["approval"])
    assert workflow["jobs"][True]["environment"] == "zone-a-apply"
