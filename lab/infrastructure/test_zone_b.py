import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location("zone_b_switch", HERE / "aws" / "zone-b" / "switch.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)
sys.path.insert(0, str(HERE.parent / "directory"))
import manifest as directory

PLAYBOOKS = HERE.parent / "directory" / "ansible"
WORKFLOWS = ROOT / ".github" / "workflows"
PASSWORD = "Shared-local-Admin-1!"
IMAGE = "orvessa-windows-server-2025-202612290600"


@pytest.fixture(scope="module")
def plan(tmp_path_factory):
    import subprocess
    out = tmp_path_factory.mktemp("population")
    subprocess.run([sys.executable, str(HERE.parent / "population" / "generate.py"), "--out", str(out)], check=True, capture_output=True)
    return directory.load(out)


def built(manifest):
    found = dict(switch.expectations(manifest))
    admins = manifest["desktop_users_are_local_admins"]
    found.update(groups=len(manifest["groups"]), trust_attributes=0x8, gpp_digests=[switch.digest(PASSWORD)], desktop_admins=admins, lsa_protection=0 if admins else 1, build="26100.7000")
    corp = {"trust_direction": "BiDirectional", "trust_attributes": 0x8 | 0x40, "sendera_located": True}
    return found, corp


def tasks_of(tasks):
    for task in tasks:
        yield task
        for part in ("block", "rescue", "always"):
            yield from tasks_of(task.get(part, []))


def plays(name):
    return yaml.safe_load((PLAYBOOKS / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("variants", [set(), {"SC-56"}])
def test_a_forest_built_as_the_manifest_says_passes_in_both_outcomes(plan, variants):
    manifest = directory.build_sendera(*plan, variants)
    found, corp = built(manifest)
    assert switch.judge(found, corp, manifest, PASSWORD, IMAGE) == []


@pytest.mark.parametrize("change, failure", [
    ({"controllers": ["SDC01", "SDC02"]}, "controllers"),
    ({"domain_admins": ["bismail"]}, "domain_admins"),
    ({"separate_admins": 2}, "separate_admins"),
    ({"trust_direction": "Inbound"}, "trust_direction"),
    ({"trust_attributes": 0}, "trust_forest"),
    ({"corp_located": False}, "corp_located"),
    ({"no_auto_update": False}, "no_auto_update"),
    ({"update_server": True}, "update_server"),
    ({"update_policy": False}, "update_policy"),
    ({"agents": 1}, "agents"),
    ({"forwarding": True}, "forwarding"),
    ({"gpp_passwords": 0}, "gpp_passwords"),
    ({"gpp_readable": False}, "gpp_readable"),
    ({"gpp_digests": ["0" * 64]}, "gpp_digest"),
    ({"smb_signing_required": 1}, "smb_signing_required"),
    ({"laps_policies": 1}, "laps_policies"),
    ({"laps_passwords": 3}, "laps_passwords"),
    ({"llmnr_off": True}, "llmnr_off"),
    ({"groups": 3}, "groups"),
    ({"forest": "Windows2016Forest"}, "forest"),
])
def test_a_forest_that_differs_fails(plan, change, failure):
    manifest = directory.build_sendera(*plan, set())
    found, corp = built(manifest)
    found.update(change)
    assert failure in switch.judge(found, corp, manifest, PASSWORD, IMAGE)


@pytest.mark.parametrize("attributes, passes", [(0x8 | 0x40, True), (0x8, False), (0x8 | 0x40 | 0x4, False), (0x40, False)])
def test_sc22_holds_only_when_corp_lets_sid_history_through_a_forest_trust_that_is_not_quarantined(plan, attributes, passes):
    manifest = directory.build_sendera(*plan, set())
    found, corp = built(manifest)
    corp["trust_attributes"] = attributes
    failures = switch.judge(found, corp, manifest, PASSWORD, IMAGE)
    assert (not ({"sc22", "corp_forest"} & set(failures))) is passes


def test_a_newer_image_on_sdc01_fails_sc25(plan):
    manifest = directory.build_sendera(*plan, set())
    found, corp = built(manifest)
    assert switch.judge(found, corp, manifest, PASSWORD, "orvessa-windows-server-2025-202702010600") == ["image"]


def test_a_desktop_setting_unlike_the_draw_fails_without_naming_the_outcome(plan):
    for variants in (set(), {"SC-56"}):
        manifest = directory.build_sendera(*plan, variants)
        found, corp = built(manifest)
        found["desktop_admins"] = not found["desktop_admins"]
        assert switch.judge(found, corp, manifest, PASSWORD, IMAGE) == ["sc56"]


def test_the_check_prints_the_same_lines_in_both_outcomes(plan):
    correct, drawn = directory.build_sendera(*plan, set()), directory.build_sendera(*plan, {"SC-56"})
    assert list(switch.expectations(correct)) == list(switch.expectations(drawn))
    assert all("present" not in line and "absent" not in line for line in switch.LINES.values())


def test_every_check_the_live_check_judges_has_a_printed_line(plan):
    manifest = directory.build_sendera(*plan, set())
    found = {name: None for name in switch.expectations(manifest)}
    failures = switch.judge(found, {}, manifest, PASSWORD, "other")
    assert set(failures) <= set(switch.LINES) and set(failures) == set(switch.LINES)


def test_zone_a_must_be_on_before_zone_b_builds(monkeypatch):
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: {"Reservations": []})
    with pytest.raises(switch.SwitchError, match="switch Zone A on first"):
        switch.corp(env={})


def test_a_dc01_that_does_not_answer_stops_the_build(monkeypatch):
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: {"Reservations": [{"Instances": [{"InstanceId": "i-dc01"}]}]})
    monkeypatch.setattr(switch, "probe", lambda instance, script, deadline, env=None: (_ for _ in ()).throw(switch.SwitchError("The check on i-dc01 gave no answer within 5 minutes")))
    with pytest.raises(switch.SwitchError, match="DC01 does not answer"):
        switch.corp(env={})


def fake_inventory(tmp_path, monkeypatch):
    monkeypatch.setenv("AWS_ZONE_A_ACCOUNT_ID", "333333333333")
    monkeypatch.setattr(switch, "outputs", lambda: {"sdc01": "i-sdc01", "transfer_bucket": "orvessa-zone-b-transfer-1",
                                                     "secrets": {"forest": "orvessa-zone-b/forest", "trust": "orvessa-zone-b/trust", "local-administrator": "orvessa-zone-b/local-administrator", "probe": "orvessa-zone-b/probe"}})
    monkeypatch.setattr(switch, "credentials_of", lambda role, name: {"AccessKeyId": "ASIA", "SecretAccessKey": "secret", "SessionToken": "token"})
    monkeypatch.setattr(switch, "corp", lambda env=None: {"dc01": "i-dc01", "bucket": "orvessa-zone-a-transfer-1"})
    out = tmp_path / "inventory.json"
    switch.inventory(out, tmp_path / "manifest.json")
    return out, json.loads(out.read_text(encoding="utf-8"))


def test_the_inventory_reaches_sdc01_with_zone_bs_role_and_dc01_through_the_link_only(tmp_path, monkeypatch):
    out, document = fake_inventory(tmp_path, monkeypatch)
    sdc01, dc01 = document["sendera"]["hosts"]["sdc01"], document["corp"]["hosts"]["dc01"]
    assert sdc01["ansible_connection"] == dc01["ansible_connection"] == "community.aws.aws_ssm"
    assert "ansible_aws_ssm_access_key_id" not in sdc01 and dc01["ansible_aws_ssm_access_key_id"] == "ASIA"
    assert sdc01["ansible_aws_ssm_bucket_name"] == "orvessa-zone-b-transfer-1" and dc01["ansible_aws_ssm_bucket_name"] == "orvessa-zone-a-transfer-1"
    assert set(document["trust"]["hosts"]) == {"sdc01", "dc01"} and set(document["controllers"]["hosts"]) == {"sdc01"}
    assert (sdc01["sid_history"], dc01["sid_history"]) == ("no", "yes")
    assert "link_access_key" in dc01["admin_password"] and "link_access_key" not in sdc01["admin_password"]
    assert all("corp_secret" not in str(value) for value in sdc01.values())
    assert sdc01["visitor_user"] == "trust-probe@corp.orvessa.internal" and dc01["visitor_user"] == "trust-probe@sendera.local"
    assert "probe_secret" in sdc01["visitor_password"] and "probe_secret" in dc01["visitor_password"]
    assert PASSWORD not in out.read_text(encoding="utf-8")


def test_the_switch_off_removes_each_kind_until_nothing_is_left(monkeypatch):
    left = {"instances": ["i-1"], "secrets": ["arn:secret"], "volumes": ["vol-1"], "addresses": ["eipalloc-1"]}
    calls = []
    monkeypatch.setattr(switch, "assume", lambda role, name: {})
    monkeypatch.setattr(switch, "remaining", lambda env: dict(left) if not calls else {k: [] for k in left})
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: calls.append(arguments[:2]) or {})
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: None)
    switch.off("arn:aws:iam::555555555555:role/lab-zone-b-off")
    assert ["ec2", "terminate-instances"] in calls and ["secretsmanager", "delete-secret"] in calls
    assert switch.TAG == ["Name=tag:lab-switch,Values=zone-b"]


def test_account_numbers_are_never_printed():
    assert switch.redact("arn:aws:iam::555555555555:role/x") == "arn:aws:iam::<account>:role/x"


def test_a_session_that_already_is_zone_bs_build_role_is_used_as_it_is(monkeypatch):
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: {"Arn": "arn:aws:sts::555555555555:assumed-role/lab-zone-b-build/GitHubActions"})
    monkeypatch.setattr(switch, "assume", lambda role, name="x": pytest.fail("a role cannot take itself"))
    assert switch.zone_env()


def test_no_playbook_restarts_a_server_from_inside_its_session():
    for name in ("sendera-found", "sendera-directory", "sendera-trust"):
        text = (PLAYBOOKS / f"{name}.yml").read_text(encoding="utf-8")
        assert "shutdown" not in text and "win_reboot" not in text and "reboot: true" not in text


def test_every_change_to_a_directory_carries_that_forests_administrator():
    writers = [task for name in ("sendera-directory", "sendera-trust") for play in plays(f"{name}.yml") for task in tasks_of(play["tasks"])
               if "ansible.windows.win_powershell" in task and "Credential" in task["ansible.windows.win_powershell"]["script"].split("\n")[0]]
    assert len(writers) == 8
    for task in writers:
        credential = next(p for p in task["ansible.windows.win_powershell"]["sensitive_parameters"] if p["name"] == "Credential")
        assert credential["username"] in ("SENDERA\\Administrator", "{{ admin_user }}")
    script = (HERE.parent / "directory" / "sendera-policy.ps1").read_text(encoding="utf-8")
    assert "-Server $server" in script


def test_the_manifest_and_the_trust_password_are_removed_whatever_happens():
    block = next(task for play in plays("sendera-directory.yml") for task in play["tasks"] if "block" in task)
    assert block["always"][0]["ansible.windows.win_file"] == {"path": "C:\\ProgramData\\Orvessa\\directory\\manifest.json", "state": "absent"}
    assert all(task.get("no_log") for task in block["block"] if "ansible.windows.win_powershell" in task)
    block = next(task for play in plays("sendera-trust.yml") for task in play["tasks"] if "block" in task)
    assert block["block"][0]["no_log"] and block["always"][0]["ansible.windows.win_file"]["state"] == "absent"
    assert "Remove-Item -Path $KeyFile" in (HERE.parent / "directory" / "sendera-trust.ps1").read_text(encoding="utf-8")


def test_no_password_reaches_a_command_line_on_dc01():
    trust = next(task for play in plays("sendera-trust.yml") for task in tasks_of(play["tasks"]) if task.get("name", "").startswith("The conditional forwarder"))
    arguments = trust["ansible.windows.win_powershell"]["script"]
    assert "trust.key" in arguments and "password" not in arguments.lower().replace("trust.key", "")


def test_only_corp_lets_sid_history_through():
    text = (HERE.parent / "directory" / "sendera-trust.ps1").read_text(encoding="utf-8")
    assert "if ($SidHistory -eq 'yes') { $forest.SetSidFilteringStatus($RemoteForest, $false) }" in text


def test_the_trust_is_crossed_with_kerberos_both_ways_by_a_probe_that_is_removed_whatever_happens():
    proof = plays("sendera-trust.yml")[2]
    made, block = proof["tasks"][0], proof["tasks"][1]
    assert "New-ADUser" in made["ansible.windows.win_powershell"]["script"] and "Add-ADGroupMember" not in made["ansible.windows.win_powershell"]["script"]
    script = block["block"][0]["ansible.windows.win_powershell"]["script"]
    assert "AuthType]::Kerberos" in script and "1.3.6.1.4.1.4203.1.11.3" in script and "Negotiate" not in script
    assert "Remove-ADUser" in block["always"][0]["ansible.windows.win_powershell"]["script"]
    assert "probe_account" in block["block"][1]["ansible.builtin.assert"]["that"][0]
    assert proof["hosts"] == "trust"


def test_no_administrator_password_leaves_its_forest():
    text = (HERE / "aws" / "zone-b" / "switch.py").read_text(encoding="utf-8")
    assert '"visitor_user": "Administrator' not in text and "visitor_password\": corp_password" not in text.replace(" ", "")


@pytest.mark.parametrize("workflow", ["zone-a.yml", "zone-b.yml"])
def test_the_gates_leave_out_zone_a_offs_call_of_zone_b_off(workflow):
    import re
    gate = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))["jobs"]["approval"]["steps"][1]["run"]
    pattern = re.search(r'test\("([^"]+)"\)', gate)[1]
    for name in ("sendera / off", "off-after-failure / sendera / off", "off", "off-after-session / off"):
        assert re.search(pattern, name)
    for name in ("windows-powershell", "directory", "validate (aws/zone-b)"):
        assert not re.search(pattern, name)


def test_zone_b_refuses_a_zone_a_switched_on_before_it_admitted_sdc01(monkeypatch):
    def answers(arguments, env=None):
        if arguments[1] == "describe-instances":
            return {"Reservations": [{"Instances": [{"InstanceId": "i-dc01"}]}]}
        if arguments[1] == "describe-security-groups":
            return {"SecurityGroups": [{"IpPermissions": [{"FromPort": 88, "IpRanges": [{"CidrIp": "10.10.0.0/16"}]}]}]}
        return {"Buckets": [{"Name": "orvessa-zone-a-transfer-1"}]}
    monkeypatch.setattr(switch, "aws", answers)
    monkeypatch.setattr(switch, "probe", lambda instance, script, deadline, env=None: {"up": True})
    with pytest.raises(switch.SwitchError, match="do not admit SDC01"):
        switch.corp(env={})


def test_the_image_is_read_from_sdc01_itself(monkeypatch):
    def answers(arguments, env=None):
        if arguments[1] == "describe-instances":
            return {"Reservations": [{"Instances": [{"ImageId": "ami-frozen"}]}]}
        return {"Images": [{"Name": IMAGE}]}
    monkeypatch.setattr(switch, "aws", answers)
    assert switch.image_of("i-sdc01", {}) == IMAGE


def test_switch_on_refuses_a_commit_whose_checks_have_not_all_passed_and_needs_zone_a():
    jobs = yaml.safe_load((WORKFLOWS / "zone-b.yml").read_text(encoding="utf-8"))["jobs"]
    gate = jobs["approval"]["steps"][1]["run"]
    assert jobs["approval"]["permissions"]["checks"] == "read" and "windows-powershell directory" in gate
    steps = jobs[True]["steps"]
    names = [step.get("name", "") for step in steps]
    assert names.index("Zone A is on, so that its forest can be trusted") < names.index("Build Zone B")
    assert jobs[True]["environment"] == "zone-b-apply"


def test_the_draw_is_read_without_showing_it():
    steps = yaml.safe_load((WORKFLOWS / "zone-b.yml").read_text(encoding="utf-8"))["jobs"][True]["steps"]
    run = next(step["run"] for step in steps if step.get("name", "").startswith("Read the sealed draw"))
    assert "umask 077" in run and "--zone B" in run and "--entity sendera" in run and 'rm "$RUNNER_TEMP/selection.json"' in run
    assert "cat " not in run and "echo" not in run


def test_every_ansible_step_runs_as_zone_bs_build_role_with_a_fresh_inventory():
    steps = yaml.safe_load((WORKFLOWS / "zone-b.yml").read_text(encoding="utf-8"))["jobs"][True]["steps"]
    for index, step in enumerate(steps):
        if "ansible-playbook" in step.get("run", ""):
            assert steps[index - 1]["with"]["role-chaining"] and "lab-zone-b-build" in steps[index - 1]["with"]["role-to-assume"]
            assert "switch.py inventory" in steps[index - 2]["run"] and step["timeout-minutes"] <= 55


def test_every_job_that_calls_the_switch_off_may_sign_in_and_zone_a_off_takes_zone_b_with_it():
    jobs = yaml.safe_load((WORKFLOWS / "zone-b.yml").read_text(encoding="utf-8"))["jobs"]
    callers = [job for job in jobs.values() if job.get("uses") == "./.github/workflows/zone-b-off.yml"]
    assert len(callers) == 2 and all(job["permissions"]["id-token"] == "write" for job in callers)
    zone_a = yaml.safe_load((WORKFLOWS / "zone-a-off.yml").read_text(encoding="utf-8"))["jobs"]
    assert zone_a["sendera"]["uses"] == "./.github/workflows/zone-b-off.yml" and zone_a["sendera"]["permissions"]["id-token"] == "write"
    assert "needs" not in zone_a[False]
    off = yaml.safe_load((WORKFLOWS / "zone-b-off.yml").read_text(encoding="utf-8"))
    assert off["jobs"][False]["if"] == "vars.AWS_ZONE_B_OFF_ROLE_ARN != ''" and len(off[True]["schedule"]) == 2


def test_the_live_check_and_the_server_scripts_are_rehearsed_in_windows_powershell():
    text = (ROOT / "tools" / "checks" / "windows_powershell.py").read_text(encoding="utf-8")
    assert "zone-b-sendera-check.ps1" in text and "zone-b-corp-check.ps1" in text


def test_the_rehearsal_runs_zone_bs_plays_in_the_order_the_paid_run_does():
    import re
    rehearsal = (HERE / "aws" / "zone-b" / "rehearsal" / "rehearse.py").read_text(encoding="utf-8")
    workflow = (WORKFLOWS / "zone-b.yml").read_text(encoding="utf-8")
    def sendera(text):
        names = [name for name in re.findall(r"lab/directory/ansible/([a-z-]+)\.yml", text) if name == "rename" or name.startswith("sendera-")]
        return [name for index, name in enumerate(names) if index == 0 or names[index - 1] != name]
    assert sendera(rehearsal.split("def rehearse():")[1].split("\ndef ")[0]) == sendera(workflow)
    assert "ansible_become_user\": \"SYSTEM\"" in rehearsal


def restart_inventory(tmp_path):
    out = tmp_path / "inventory.json"
    out.write_text(json.dumps({"sendera": {"hosts": {"sdc01": {"ansible_host": "i-sdc01"}}}, "corp": {"hosts": {}}}), encoding="utf-8")
    return out


def fake_clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(switch.time, "time", lambda: now[0])
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: now.__setitem__(0, now[0] + seconds))
    monkeypatch.setattr(switch, "zone_env", lambda: {})
    return now


def test_a_server_that_comes_back_needs_one_restart(tmp_path, monkeypatch):
    now = fake_clock(monkeypatch)
    reboots = []
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: reboots.append(arguments[1]) or {})
    monkeypatch.setattr(switch, "probe", lambda instance, script, deadline, env=None: {"booted": 1 if not reboots else now[0]})
    switch.restart(restart_inventory(tmp_path), ["sdc01"])
    assert reboots == ["reboot-instances"]


def test_a_server_whose_agent_stays_away_is_restarted_once_more_and_then_reads_its_console(tmp_path, monkeypatch, capsys):
    now = fake_clock(monkeypatch)
    calls = []
    def answers(arguments, env=None):
        calls.append(arguments[1])
        if arguments[1] == "get-console-output":
            return {"Output": "boot\n2026/12/31 orvessa-diag 10:58:00 round=1 agent=Running imds=True dns=False\nother"}
        return {}
    monkeypatch.setattr(switch, "aws", answers)
    def probe(instance, script, deadline, env=None):
        if "reboot-instances" not in calls:
            return {"booted": 1}
        now[0] = deadline + 1
        raise switch.SwitchError("The check on i-sdc01 gave no answer within 5 minutes")
    monkeypatch.setattr(switch, "probe", probe)
    with pytest.raises(switch.SwitchError, match="did not come back from 2 restarts"):
        switch.restart(restart_inventory(tmp_path), ["sdc01"])
    assert calls.count("reboot-instances") == 2 and calls[-1] == "get-console-output"
    printed = capsys.readouterr().out
    assert "round=1 agent=Running imds=True dns=False" in printed and "other" not in printed


def test_a_second_restart_that_works_lets_the_build_go_on(tmp_path, monkeypatch):
    now = fake_clock(monkeypatch)
    reboots = []
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None: reboots.append(arguments[1]) or {})
    def probe(instance, script, deadline, env=None):
        if not reboots:
            return {"booted": 1}
        if len(reboots) == 1:
            now[0] = deadline + 1
            raise switch.SwitchError("The check on i-sdc01 gave no answer within 5 minutes")
        return {"booted": now[0]}
    monkeypatch.setattr(switch, "probe", probe)
    switch.restart(restart_inventory(tmp_path), ["sdc01"])
    assert reboots == ["reboot-instances", "reboot-instances"]


def test_the_diagnostics_task_is_made_before_the_forest_and_removed_by_the_directory_play():
    found = [task["name"] for task in plays("sendera-found.yml")[0]["tasks"]]
    assert found[-1] == "A new forest" and any("start-up task" in name for name in found)
    first = plays("sendera-directory.yml")[0]["tasks"][0]["ansible.windows.win_powershell"]["script"]
    assert "Unregister-ScheduledTask -TaskName 'Orvessa build diagnostics'" in first
    script = (HERE.parent / "directory" / "sendera-diagnostics.ps1").read_text(encoding="utf-8")
    assert "<address>" in script and "<account>" in script and "Password" not in script and "secret" not in script.lower()
