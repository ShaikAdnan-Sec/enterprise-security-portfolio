import datetime
import importlib.util
import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]
ZONE_D = HERE / "azure" / "zone-d"
WORKFLOW = REPOSITORY / ".github" / "workflows" / "zone-d.yml"
OFF_WORKFLOW = WORKFLOW.with_name("zone-d-off.yml")
SESSION_WORKFLOW = WORKFLOW.with_name("zone-d-session.yml")

spec = importlib.util.spec_from_file_location("zone_d_switch", ZONE_D / "switch.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)


def answer(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, stdout=out, stderr=err)


@pytest.fixture
def selection(tmp_path):
    def write(enabled, zone="D"):
        path = tmp_path / "selection.json"
        path.write_text(json.dumps({"draw": 1, "zone": zone, "enabled": enabled}))
        return path

    return write


@pytest.mark.parametrize("enabled", [[], ["SC-74"]])
def test_the_variables_hold_the_draw_and_the_output_does_not(selection, tmp_path, capsys, enabled):
    out = tmp_path / "zone-d.tfvars.json"
    switch.write_variables(selection(enabled), out, "8.8.8.8, 1.1.1.1/32\n8.8.8.8")
    assert json.loads(out.read_text()) == {"allowlist": ["1.1.1.1/32", "8.8.8.8/32"], "enabled_variants": enabled}
    shown = capsys.readouterr()
    assert shown.out == "Variables written; the selection is not shown\n" and shown.err == ""


def test_the_variables_never_land_in_the_repository_or_replace_a_file(selection, tmp_path):
    with pytest.raises(switch.SwitchError, match="outside the repository"):
        switch.write_variables(selection([]), ZONE_D / "draw.tfvars.json", "8.8.8.8")
    out = tmp_path / "once.json"
    switch.write_variables(selection([]), out, "8.8.8.8")
    with pytest.raises(FileExistsError):
        switch.write_variables(selection([]), out, "8.8.8.8")


def test_a_selection_for_another_zone_is_refused(selection, tmp_path):
    with pytest.raises(switch.SwitchError, match="another zone"):
        switch.write_variables(selection([], zone="A"), tmp_path / "x.json", "8.8.8.8")


@pytest.mark.parametrize("value", ["", "0.0.0.0/0", "8.8.8.0/24", "10.0.0.1", "::1", "not-an-address"])
def test_an_unusable_allowlist_is_refused_without_repeating_it(value):
    with pytest.raises(switch.SwitchError) as refusal:
        switch.addresses(value)
    assert not value or value not in str(refusal.value)


FAILED_APPLY = """\x1b[31m
azurerm_network_security_rule.remote_desktop: Modifying...
  ~ source_address_prefixes = ["10.40.0.0/26"] -> ["8.8.8.8/32"]
╷
│ Error: creating Security Rule (Subscription: "s" Network Security Group Name: "nsg-orvessa-europe-management" Security Rule Name: "remote-desktop-in"): performing CreateOrUpdate: unexpected status 400 (400 Bad Request) with error: SecurityRuleInvalidAddressPrefix: Security rule has invalid Address prefix. Value provided: 8.8.8.8/32
│
│   with azurerm_network_security_rule.remote_desktop,
│   on network.tf line 1, in resource "azurerm_network_security_rule" "remote_desktop":
│
│ unexpected status 400 for 8.8.8.8/32 SC-74
╵
"""


def test_a_failed_build_shows_headlines_only(monkeypatch, capsys):
    monkeypatch.setattr(switch, "init", lambda: None)
    monkeypatch.setattr(switch, "adopt_audit_setting", lambda variables: False)
    monkeypatch.setattr(switch, "call", lambda command, cwd=None: answer(1, FAILED_APPLY, ""))
    assert switch.main(["apply", "--variables", "x.json"]) == 1
    shown = capsys.readouterr()
    assert shown.out == ""
    assert "failed: 400 SecurityRuleInvalidAddressPrefix, in a resource of type azurerm_network_security_rule" in shown.err
    for hidden in ("remote", "management", "Subscription", "8.8.8.8", "SC-74", "10.40.0.0", "source_address_prefixes", "Modifying"):
        assert hidden not in shown.err


def test_an_unknown_error_is_counted_but_not_repeated():
    assert switch.explain("Error: something about 8.8.8.8\nError: Invalid value for variable") == ["failed: no known reason", "failed: Invalid value for variable"]


def test_nothing_is_charged_until_the_free_part_stands(monkeypatch):
    commands = []
    monkeypatch.setattr(switch, "init", lambda: None)
    monkeypatch.setattr(switch, "adopt_audit_setting", lambda variables: False)
    monkeypatch.setattr(switch, "call", lambda command, cwd=None: commands.append(command) or answer(1))
    assert switch.main(["apply", "--variables", "x.json"]) == 1
    assert len(commands) == 1
    targets = {part.removeprefix("-target=") for part in commands[0] if part.startswith("-target=")}
    assert {"azapi_resource.database", "azurerm_monitor_diagnostic_setting.storage", "azurerm_subnet.applications"} <= targets
    paid = {f"{kind}.{name}" for kind, name in switch.DECLARED.findall((ZONE_D / "running.tf").read_text(encoding="utf-8"))}
    assert paid and not paid & targets


SUBSCRIPTION = "11111111-1111-1111-1111-111111111111"
CONFLICT = "unexpected status 409 (409 Conflict) with error: InvalidAuthenticationToken: hidden-value"


def audit_event(message=CONFLICT, address=switch.AUDIT_SETTING, started=False):
    events = [{"type": "apply_start"}] if started else []
    events.append({"type": "diagnostic", "diagnostic": {"severity": "error", "address": address, "summary": message}})
    return "\n".join(json.dumps(event) for event in events)


def audit_response(workspace="log-orvessa-europe", enabled=True):
    return answer(out=json.dumps({"name": "audit-to-sentinel", "properties": {
        "workspaceId": f"/subscriptions/{SUBSCRIPTION}/resourcegroups/{switch.PLATFORM_GROUP}/providers/microsoft.operationalinsights/workspaces/{workspace}",
        "logs": [{"category": "SQLSecurityAuditEvents", "enabled": enabled}]}}))


def run_audit(monkeypatch, results):
    commands = []
    replies = iter(results)

    def run(command, cwd=None):
        commands.append(command[1])
        if command[1] == "apply":
            assert "-json" in command
        return next(replies)

    monkeypatch.setenv("TF_VAR_subscription_id", SUBSCRIPTION)
    monkeypatch.setattr(switch, "init", lambda: None)
    monkeypatch.setattr(switch, "call", run)
    code = switch.main(["apply", "--variables", "x.json"])
    assert next(replies, None) is None
    return code, commands


READ_CONFLICT = answer(1, err='ERROR: Conflict({"error":{"code":"InvalidAuthenticationToken","message":"hidden-value"}})')
ABSENT = answer(1, err='ERROR: Not Found({"error":{"code":"ResourceNotFound"}})')
TRACKED = answer(out=switch.AUDIT_SETTING)
READ_SETTING = 'retrieving Monitor Diagnostics Setting "audit-to-sentinel" for Resource "/test/databases/master": '
IMPORT_CONFLICT = answer(1, err="Error: " + READ_SETTING + CONFLICT)


def test_read_import_and_both_refreshes_recover(monkeypatch, clock, capsys):
    refresh = answer(1, audit_event())
    code, commands = run_audit(monkeypatch, [answer(), READ_CONFLICT, READ_CONFLICT, audit_response(), IMPORT_CONFLICT, answer(),
                                             answer(), refresh, answer(), refresh, answer()])
    assert code == 0 and clock["t"] == 12
    assert commands == ["state", "rest", "rest", "rest", "import", "state", "import", "apply", "apply", "apply", "apply"]
    shown = capsys.readouterr()
    assert "hidden-value" not in shown.out + shown.err


def test_provider_409_without_an_inner_code_or_address(monkeypatch, clock):
    message = READ_SETTING + "unexpected status 409 (409 Conflict)"
    results = [answer(), audit_response(), answer(1, err="Error: " + message), answer(), answer(),
               answer(1, audit_event(message, address=None)), answer(), answer()]
    assert run_audit(monkeypatch, results)[0] == 0
    assert clock["t"] == 4


@pytest.mark.parametrize("failure", [
    "Error: unexpected status 409", "Error: " + READ_SETTING + "unexpected status 409 with error: DifferentConflict: denied",
    "Error: " + READ_SETTING + CONFLICT + "\nError: state lock failure"])
def test_import_does_not_retry_other_failures(monkeypatch, clock, failure):
    assert run_audit(monkeypatch, [answer(), audit_response(), answer(1, err=failure)]) == (1, ["state", "rest", "import"])
    assert clock["t"] == 0


def test_json_failure_keeps_only_the_resource_type_and_reason(monkeypatch, capsys):
    failure = audit_event("unexpected status 403 with error: AuthorizationFailed: hidden-value")
    assert run_audit(monkeypatch, [TRACKED, answer(1, failure)])[0] == 1
    shown = capsys.readouterr()
    assert "403 AuthorizationFailed, in a resource of type azurerm_monitor_diagnostic_setting" in shown.err
    assert "hidden-value" not in shown.err + shown.out


def test_import_conflict_checks_for_saved_state_before_retry(monkeypatch, clock):
    code, commands = run_audit(monkeypatch, [answer(), audit_response(), IMPORT_CONFLICT, TRACKED, answer(), answer()])
    assert code == 0 and commands.count("import") == 1


@pytest.mark.parametrize("failure", [
    answer(1, err='Forbidden({"code":"AuthorizationFailed"})'), answer(1, err='Conflict({"code":"AnotherConflict"})'),
    answer(1, err='Unauthorized({"code":"InvalidAuthenticationToken"})'), answer(1, err="unexpected hidden-value"),
    answer(out="not json"), audit_response("other"), audit_response(enabled=False)])
def test_unverified_audit_never_starts_a_build(monkeypatch, clock, failure, capsys):
    assert run_audit(monkeypatch, [answer(), failure]) == (1, ["state", "rest"])
    assert clock["t"] == 0 and "hidden-value" not in capsys.readouterr().err


def test_backend_failure_is_not_an_empty_state(monkeypatch):
    assert run_audit(monkeypatch, [answer(1, err="Access denied")]) == (1, ["state"])


def test_first_build_without_any_state(monkeypatch):
    assert run_audit(monkeypatch, [answer(1, err="No state file was found!"), ABSENT, answer(), answer()])[0] == 0


@pytest.mark.parametrize("prefix,attempt", [
    ([answer()], [READ_CONFLICT]), ([answer(), audit_response()], [IMPORT_CONFLICT, answer()]),
    ([TRACKED], [answer(1, audit_event())]), ([TRACKED, answer()], [answer(1, audit_event())])])
def test_persistent_conflict_is_bounded(monkeypatch, clock, capsys, prefix, attempt):
    results = prefix + attempt * len(switch.AUDIT_DELAYS) + [attempt[0]]
    code, commands = run_audit(monkeypatch, results)
    assert code == 1 and clock["t"] == sum(switch.AUDIT_DELAYS)
    shown = capsys.readouterr()
    assert "hidden-value" not in shown.out + shown.err


@pytest.mark.parametrize("failure", [
    audit_event(address="azurerm_monitor_diagnostic_setting.storage"), audit_event("unexpected status 403"),
    audit_event("unexpected status 409 with error: UnrelatedConflict: other"), audit_event("unexpected status 409", address=None),
    audit_event() + "\n" + audit_event("state failure"), audit_event(started=True), "broken json"])
def test_no_paid_replay_after_writes_or_unrelated_errors(monkeypatch, clock, failure):
    assert run_audit(monkeypatch, [TRACKED, answer(), answer(1, failure)]) == (1, ["state", "apply", "apply"])
    assert clock["t"] == 0


class Audit:
    def __init__(self, recorded, exists, build_works):
        self.recorded, self.exists, self.build_works, self.done = recorded, exists, list(build_works), []

    def __call__(self, command, cwd=None):
        self.done.append(command[1])
        if command[1] == "state":
            return answer(out=switch.AUDIT_SETTING if self.recorded else "")
        if command[0] == "az":
            return audit_response() if self.exists else ABSENT
        if command[1] == "import":
            assert command[-1].endswith("/databases/master|audit-to-sentinel") and "-var-file" in command[4]
            self.recorded = True
            return answer()
        if any(part.startswith("-target=") for part in command):
            self.exists = True
            return answer() if self.build_works.pop(0) else answer(1, audit_event(started=True))
        return answer()


@pytest.mark.parametrize("recorded,exists,works,result,imports", [
    (False, True, [True], 0, 1), (False, False, [False, True], 0, 1), (True, True, [True], 0, 0), (True, True, [False], 1, 0), (False, False, [True], 0, 0)])
def test_an_audit_setting_azure_created_but_reported_as_failed_is_adopted(monkeypatch, recorded, exists, works, result, imports):
    cloud = Audit(recorded, exists, works)
    monkeypatch.setenv("TF_VAR_subscription_id", SUBSCRIPTION)
    monkeypatch.setattr(switch, "init", lambda: None)
    monkeypatch.setattr(switch, "call", cloud)
    assert switch.main(["apply", "--variables", "x.json"]) == result
    assert cloud.done.count("import") == imports


def test_the_error_code_under_a_headline_is_shown_without_its_text():
    azapi = """Error: Failed to create/update resource
  with azapi_resource.database,
RESPONSE 202: 202 Accepted
ERROR CODE: ProvisioningDisabled
{"message": "Only default value is allowed from 8.8.8.8"}"""
    assert switch.explain(azapi) == ["failed: ProvisioningDisabled, in a resource of type azapi_resource"]


def test_a_resource_that_already_exists_is_named_as_such():
    azurerm = 'Error: a resource with the ID "/subscriptions/s/x" already exists - to be managed via Terraform this resource needs to be imported'
    assert switch.explain(f"{azurerm}\n  with azurerm_storage_account.bank,") == ["failed: already exists, in a resource of type azurerm_storage_account"]


def test_a_state_that_could_not_be_saved_is_pushed_later_with_fresh_credentials(monkeypatch, tmp_path):
    commands = []
    monkeypatch.setattr(switch, "HERE", tmp_path)
    monkeypatch.setattr(switch, "init", lambda: commands.append("init"))
    monkeypatch.setattr(switch, "call", lambda command, cwd=None: commands.append(command[1:3]) or answer())
    assert switch.main(["save-state"]) == 0 and commands == []
    (tmp_path / "errored.tfstate").write_text("{}")
    assert switch.main(["save-state"]) == 0
    assert commands == ["init", ["state", "push"]] and not (tmp_path / "errored.tfstate").exists()


class Runs:
    def __init__(self, jobs, broken=0):
        self.jobs, self.broken, self.asked = jobs, broken, 0

    def __call__(self, command, cwd=None):
        self.asked += 1
        if self.asked <= self.broken:
            return answer(1)
        if "/jobs" in command[2]:
            return answer(out=json.dumps({"jobs": self.jobs}))
        return answer(out=json.dumps({"workflow_runs": [{"id": 1, "status": "in_progress"}, {"id": 2, "status": "completed"}]}))


def job(name, status, *steps):
    return {"name": name, "status": status, "steps": [{"name": step, "status": state} for step, state in steps]}


@pytest.fixture
def repository(monkeypatch, clock):
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/name")


@pytest.mark.parametrize("status,waits", [("waiting", False), ("queued", False), ("in_progress", True)])
def test_off_waits_only_for_a_build_that_is_running(monkeypatch, repository, clock, status, waits):
    monkeypatch.setattr(switch, "call", Runs([job("on", status)]))
    assert switch.main(["wait", "off"]) == 0
    assert (clock["t"] > 0) == waits


def test_the_two_workflows_never_wait_for_each_other(monkeypatch, repository, clock):
    monkeypatch.setattr(switch, "call", Runs([job("off", "in_progress", (switch.WAITING_STEP, "in_progress"))]))
    assert switch.main(["wait", "on"]) == 0 and clock["t"] == 0
    monkeypatch.setattr(switch, "call", Runs([job("off / off", "in_progress", (switch.WAITING_STEP, "completed"))]))
    assert switch.main(["wait", "on"]) == 1 and clock["t"] >= 3600


@pytest.mark.parametrize("workflow", switch.OFF_WORKFLOWS)
def test_a_switch_on_waits_for_every_workflow_that_switches_off(monkeypatch, repository, clock, workflow):
    def run(command, cwd=None):
        if "/jobs" in command[2]:
            removing = f"runs/{workflow}/jobs" in command[2]
            return answer(out=json.dumps({"jobs": [job("off / off", "in_progress", (switch.WAITING_STEP, "completed"))] if removing else []}))
        listed = re.search(r"workflows/([\w.-]+)/runs", command[2])[1]
        return answer(out=json.dumps({"workflow_runs": [{"id": listed, "status": "in_progress"}]}))

    monkeypatch.setattr(switch, "call", run)
    assert switch.main(["wait", "on"]) == 1 and clock["t"] >= 3600


def later_runs(*runs):
    return lambda command, cwd=None: answer(out=json.dumps({"workflow_runs": [{"id": run, "status": status, "conclusion": conclusion} for run, status, conclusion in runs]}))


@pytest.mark.parametrize("runs,kept", [
    ([(9, "completed", "success")], False), ([(11, "completed", "failure"), (9, "completed", "success")], False),
    ([(11, "completed", "success")], True), ([(12, "waiting", None), (11, "completed", "success")], True),
    ([(11, "waiting", None)], False), ([(11, "queued", None)], False), ([(11, "in_progress", None)], False),
    ([(11, "completed", "failure")], False), ([(11, "completed", "cancelled")], False)])
def test_a_session_ends_unless_a_later_switch_on_built_the_zone_again(monkeypatch, repository, tmp_path, runs, kept):
    removed, summary = [], tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(switch, "call", later_runs(*runs))
    monkeypatch.setattr(switch, "off", lambda: removed.append(True))
    assert switch.main(["off", "--session-of", "10"]) == 0
    assert bool(removed) != kept
    written = summary.read_text(encoding="utf-8")
    assert ("nothing was removed" in written) == kept and ("Zone D is off." in written) != kept


def test_the_off_workflow_reports_only_what_the_switch_did():
    removal = workflow(WORKFLOW.parent / "zone-d-off.yml")
    assert not any("Zone D is off" in step.get("run", "") for step in removal["jobs"]["off"]["steps"])


def test_a_session_ends_when_github_cannot_say_whether_a_later_one_began(monkeypatch, repository):
    removed = []
    monkeypatch.setattr(switch, "call", lambda command, cwd=None: answer(1))
    monkeypatch.setattr(switch, "off", lambda: removed.append(True))
    assert switch.main(["off", "--session-of", "10"]) == 0 and removed


def test_only_the_session_names_the_run_it_ends():
    assert workflow(WORKFLOW.parent / "zone-d-session.yml")["jobs"]["off"]["with"] == {"session_of": "${{ github.event.workflow_run.id }}"}
    assert "with" not in workflow()["jobs"]["off"]
    removal = workflow(WORKFLOW.parent / "zone-d-off.yml")
    assert removal["on"]["workflow_call"]["inputs"]["session_of"]["default"] == ""
    step = next(step for step in removal["jobs"]["off"]["steps"] if "switch.py off" in step.get("run", ""))
    assert step["env"]["SESSION_OF"] == "${{ inputs.session_of }}" and "${{" not in step["run"]


def test_off_goes_ahead_when_github_does_not_answer(monkeypatch, repository, clock):
    monkeypatch.setattr(switch, "call", Runs([job("on", "waiting")], broken=3))
    assert switch.main(["wait", "off"]) == 0 and clock["t"] == 180
    monkeypatch.setattr(switch, "call", Runs([], broken=10**6))
    assert switch.main(["wait", "off"]) == 0


@pytest.mark.parametrize("jobs,broken,expected", [([job("on", "completed")], 0, "on=false"), ([job("on", "completed", ("Set up job", "completed"))], 0, "on=true"), ([], 1, "on=true")])
def test_a_rejected_build_is_not_mistaken_for_a_failed_one(monkeypatch, repository, capsys, jobs, broken, expected):
    monkeypatch.setattr(switch, "call", Runs(jobs, broken))
    assert switch.main(["started", "--run", "1"]) == 0
    assert capsys.readouterr().out.strip() == expected


@pytest.mark.parametrize("present,lock,removed", [
    (False, {}, False), (True, {"Created": "2020-01-01T00:00:00.123456789Z"}, True),
    (True, {"Who": "runner@this-runner", "Created": "2999-01-01T00:00:00Z"}, True)])
def test_the_lock_of_an_interrupted_build_is_removed(monkeypatch, present, lock, removed):
    commands = []

    def cloud(command, cwd=None):
        commands.append(command)
        if "list-objects-v2" in command:
            return answer(out="1\n" if present else "0\n")
        return answer(out=json.dumps({"ID": "abc", **lock}))

    monkeypatch.setattr(switch, "call", cloud)
    monkeypatch.setattr(switch.socket, "gethostname", lambda: "this-runner")
    switch.clear_stale_lock("bucket")
    assert (["terraform", "force-unlock", "-force", "abc"] in commands) == removed


@pytest.mark.parametrize("lock", [{"Who": "owner@laptop", "Created": "2999-01-01T00:00:00Z"}, {"Who": "owner@laptop"}, {"Created": "not a time"}])
def test_a_lock_another_build_holds_is_left_alone(monkeypatch, lock):
    commands = []

    def cloud(command, cwd=None):
        commands.append(command)
        return answer(out="1\n") if "list-objects-v2" in command else answer(out=json.dumps({"ID": "abc", **lock}))

    monkeypatch.setattr(switch, "call", cloud)
    monkeypatch.setattr(switch.socket, "gethostname", lambda: "this-runner")
    with pytest.raises(switch.SwitchError):
        switch.clear_stale_lock("bucket")
    assert not any(command[:2] == ["terraform", "force-unlock"] for command in commands)


def test_a_lock_is_abandoned_only_after_the_longest_build():
    lock = {"Who": "runner@other", "Created": "2026-12-18T03:00:00.5Z"}
    at = datetime.datetime(2026, 12, 18, 5, 4, tzinfo=datetime.timezone.utc)
    assert not switch.abandoned(lock, at)
    assert switch.abandoned(lock, at + datetime.timedelta(minutes=2))


def test_a_successful_build_shows_nothing_of_the_plan(monkeypatch, capsys):
    monkeypatch.setattr(switch, "init", lambda: None)
    monkeypatch.setattr(switch, "adopt_audit_setting", lambda variables: False)
    monkeypatch.setattr(switch, "call", lambda command, cwd=None: answer(0, FAILED_APPLY))
    assert switch.main(["apply", "--variables", "x.json"]) == 0
    shown = capsys.readouterr().out
    assert shown.splitlines()[-1] == "Zone D is built"
    assert not any(word in shown for word in ("8.8.8.8", "SC-74", "remote", "source_address"))


def resource(kind, name):
    return {"id": f"/subscriptions/s/resourceGroups/{switch.RUNNING_GROUP}/providers/{kind}/{name}", "type": kind, "name": name}


class Cloud:
    def __init__(self, resources, stuck=()):
        self.resources, self.stuck, self.deleted = list(resources), set(stuck), []

    def __call__(self, command, cwd=None):
        if command[1:3] == ["resource", "list"]:
            assert command[command.index("--resource-group") + 1] == switch.RUNNING_GROUP
            return answer(out=json.dumps(self.resources))
        assert command[1:4] == ["rest", "--method", "delete"]
        url = command[command.index("--url") + 1]
        self.deleted.append(url)
        target = url.removeprefix(switch.MANAGEMENT).partition("?")[0]
        plan = next((r for r in self.resources if r["type"] == "Microsoft.Web/serverFarms"), None)
        if plan and target == plan["id"] and any(r["type"] == "Microsoft.Web/sites" for r in self.resources):
            return answer(1, err="ERROR: Conflict")
        if "diagnosticSettings" in target:
            return answer(1, err="ERROR: Not Found ResourceNotFound")
        self.resources = [r for r in self.resources if r["id"] != target or r["name"] in self.stuck]
        return answer()


@pytest.fixture
def clock(monkeypatch):
    now = {"t": 0.0}
    monkeypatch.setattr(switch.time, "monotonic", lambda: now["t"])
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: now.__setitem__("t", now["t"] + seconds))
    return now


EVERYTHING = [
    resource("Microsoft.Web/serverFarms", "plan"), resource("Microsoft.Web/sites", "settlement"), resource("Microsoft.Compute/virtualMachines", "vm"),
    resource("Microsoft.Compute/virtualMachines/extensions", "vm/login"), resource("Microsoft.Compute/disks", "disk"), resource("Microsoft.Network/bastionHosts", "bastion"),
    resource("Microsoft.Network/privateEndpoints", "endpoint"), resource("Microsoft.Network/networkInterfaces", "card"), resource("Microsoft.Network/publicIPAddresses", "address"),
    resource("Microsoft.Network/privateDnsZones", "zone"), resource("Microsoft.Network/privateDnsZones/virtualNetworkLinks", "zone/link"),
]


def test_off_empties_the_group_in_an_order_azure_accepts(monkeypatch, clock, capsys):
    cloud = Cloud(EVERYTHING)
    monkeypatch.setattr(switch, "call", cloud)
    assert switch.main(["off"]) == 0
    assert [r["name"] for r in cloud.resources] == ["vm/login"]
    order = [url.partition("?")[0].rpartition("/")[2] for url in cloud.deleted]
    assert order.index("settlement") < order.index("plan") and order.index("vm") < order.index("disk") and order.index("link") < order.index("zone")
    assert order.index("logs-to-sentinel") < order.index("settlement")
    assert "is empty" in capsys.readouterr().out


def test_off_on_an_empty_group_changes_nothing(monkeypatch, clock):
    cloud = Cloud([])
    monkeypatch.setattr(switch, "call", cloud)
    assert switch.main(["off"]) == 0 and cloud.deleted == []


def test_off_asks_again_and_then_fails_loudly_when_something_stays(monkeypatch, clock, capsys):
    cloud = Cloud(EVERYTHING, stuck={"bastion"})
    monkeypatch.setattr(switch, "call", cloud)
    assert switch.main(["off"]) == 1
    assert sum("bastionHosts" in url for url in cloud.deleted) > 5
    assert "still there" in capsys.readouterr().err


def test_off_names_a_resource_it_does_not_know_after_removing_the_rest(monkeypatch, clock, capsys):
    cloud = Cloud([*EVERYTHING, resource("Microsoft.Cache/redis", "surprise")])
    monkeypatch.setattr(switch, "call", cloud)
    assert switch.main(["off"]) == 1
    assert {r["name"] for r in cloud.resources} == {"vm/login", "surprise"}
    assert "Microsoft.Cache/redis surprise" in capsys.readouterr().err


def test_off_fails_when_azure_cannot_be_asked(monkeypatch, clock):
    monkeypatch.setattr(switch, "call", lambda command, cwd=None: answer(1, err="AuthorizationFailed"))
    assert switch.main(["off"]) == 1


def test_names_match_what_terraform_builds():
    named = switch.names(SUBSCRIPTION)
    running, main = ((ZONE_D / name).read_text(encoding="utf-8") for name in ("running.tf", "main.tf"))
    assert 'suffix    = substr(sha256(var.subscription_id), 0, 8)' in main
    assert '"app-orvessa-${key}-${local.suffix}"' in running and '"storvessaeu${local.suffix}"' in main
    assert named["bank"] == f"app-orvessa-bank-{switch.suffix(SUBSCRIPTION)}" and len(named["storage"]) <= 24


class Access:
    def __init__(self, refuses_removal=False):
        self.refuses_removal = refuses_removal
        self.named = switch.names(SUBSCRIPTION)
        self.rules = {name: {"203.0.113.10"} for name in self.named.values()}

    def __call__(self, command, cwd=None):
        line = " ".join(command)
        if "account list" in line:
            return answer(out=json.dumps([self.named["storage"]]))
        if "webapp list" in line:
            return answer(out=json.dumps([self.named[app] for app in ("settlement", "installer", "bank")]))
        name = command[command.index("--account-name" if "storage" in line else "--name") + 1]
        rule = command[command.index("--ip-address") + 1] if "--ip-address" in command else switch.RUNNER_RULE
        if " add " in line:
            self.rules[name].add(rule if "storage" in line else switch.RUNNER_RULE)
        elif " remove " in line and not self.refuses_removal:
            self.rules[name].discard(rule)
        return answer(out=json.dumps(sorted(self.rules[name])))


def test_a_similar_address_in_the_allowlist_is_not_mistaken_for_the_runner(monkeypatch):
    cloud = Access()
    cloud.rules[cloud.named["storage"]].add("8.8.8.88")
    monkeypatch.setattr(switch, "call", cloud)
    switch.open_access(SUBSCRIPTION, "8.8.8.8")
    switch.close_access(SUBSCRIPTION, "8.8.8.8")
    assert "8.8.8.88" in cloud.rules[cloud.named["storage"]]


def test_the_runner_gets_in_and_is_taken_out_again(monkeypatch):
    cloud = Access()
    before = {name: set(rules) for name, rules in cloud.rules.items()}
    monkeypatch.setattr(switch, "call", cloud)
    switch.open_access(SUBSCRIPTION, "8.8.8.8")
    assert all(len(rules) == 2 for rules in cloud.rules.values())
    switch.close_access(SUBSCRIPTION, "8.8.8.8")
    assert cloud.rules == before


def test_runner_access_that_stays_open_fails_the_job(monkeypatch):
    cloud = Access(refuses_removal=True)
    monkeypatch.setattr(switch, "call", cloud)
    switch.open_access(SUBSCRIPTION, "8.8.8.8")
    with pytest.raises(switch.SwitchError, match="can still reach"):
        switch.close_access(SUBSCRIPTION, "8.8.8.8")


@pytest.fixture
def installer(monkeypatch, clock):
    def play(stages, exists=False):
        calls, answers = [], iter(stages)
        monkeypatch.setattr(switch, "stage", lambda url: (200, next(answers)))

        def cloud(command, cwd=None):
            calls.append(" ".join(command))
            return answer(out=json.dumps({"exists": exists}))

        monkeypatch.setattr(switch, "call", cloud)
        return calls

    return play


def test_loading_marks_the_history_complete_last(installer, tmp_path):
    calls = installer(["no answer", "waiting for the onboarding files", "loading", "ready"])
    switch.load(SUBSCRIPTION, tmp_path)
    changes = [line for line in calls if "blob upload" in line or "delete-batch" in line]
    assert ["delete-batch" in line for line in changes] == [True, False, True, False, False]
    assert "--name published" in changes[-1]
    assert calls.index(next(line for line in calls if "webapp start" in line)) > calls.index(changes[-1])
    assert "webapp stop" in calls[-1]


def test_a_second_build_keeps_the_history_it_has(installer):
    calls = installer(["ready"], exists=True)
    switch.load(SUBSCRIPTION, "data")
    assert not any("upload" in line or "delete" in line for line in calls)
    assert any("webapp start" in line for line in calls)


def test_a_failed_installer_is_restarted_once(installer):
    calls = installer(["failed", "loading", "ready"], exists=True)
    switch.load(SUBSCRIPTION, "data")
    assert sum("webapp restart" in line for line in calls) == 1
    installer(["failed", "failed"], exists=True)
    with pytest.raises(switch.SwitchError, match="failed twice"):
        switch.load(SUBSCRIPTION, "data")


def hcl_block(path, opening):
    text = path.read_text(encoding="utf-8")
    start = text.index(opening)
    return text[start:text.index("\n}\n", start)]


def test_every_hourly_resource_type_has_a_rule_that_removes_it():
    running = (ZONE_D / "running.tf").read_text(encoding="utf-8")
    removable = {
        "azurerm_private_dns_zone": "microsoft.network/privatednszones", "azurerm_private_dns_zone_virtual_network_link": "microsoft.network/privatednszones/virtualnetworklinks",
        "azurerm_private_endpoint": "microsoft.network/privateendpoints", "azurerm_service_plan": "microsoft.web/serverfarms", "azurerm_linux_web_app": "microsoft.web/sites",
        "azurerm_public_ip": "microsoft.network/publicipaddresses", "azurerm_bastion_host": "microsoft.network/bastionhosts",
        "azurerm_network_interface": "microsoft.network/networkinterfaces", "azurerm_windows_virtual_machine": "microsoft.compute/virtualmachines",
    }
    without_a_resource = {"azurerm_monitor_diagnostic_setting", "random_password", "azurerm_virtual_machine_extension", "azurerm_monitor_data_collection_rule_association"}
    declared = set(re.findall(r'^resource "(\w+)"', running, re.MULTILINE))
    assert declared == set(removable) | without_a_resource
    assert set(removable.values()) <= {kind for tier in switch.ORDER for kind in tier}
    assert "azurerm_resource_group.platform" not in running


def test_the_switch_off_identity_can_only_read_and_delete_in_the_running_group():
    role = hcl_block(HERE / "azure" / "foundation" / "main.tf", 'resource "azurerm_role_definition" "switch_off"')
    actions = re.search(r"\n    actions = \[(.*?)\]", role, re.DOTALL)[1]
    assert re.findall(r'"([^"]+)"', actions) == ["*/read", "*/delete"]
    assert role.count("azurerm_resource_group.running.id") == 2


def test_the_pipeline_cannot_hand_out_owner():
    main = HERE / "azure" / "foundation" / "main.tf"
    text = main.read_text(encoding="utf-8")
    roles = set(re.findall(r'role_definition_name\s*=\s*"([^"]+)"', text))
    assert roles == {"Reader", "Contributor", "Role Based Access Control Administrator"}
    limited = hcl_block(main, 'resource "azurerm_role_assignment" "apply_limited_access_administrator"')
    assert "azurerm_resource_group.platform.id" in limited and "condition_version" in limited
    assert limited.count("ForAnyOfAnyValues:GuidEquals {${local.assignable_role_ids}}") == 2
    assert limited.count("StringEqualsIgnoreCase 'ServicePrincipal'") == 2
    allowed = re.search(r"assignable_roles = \{(.*?)\}", text, re.DOTALL)[1]
    assert set(re.findall(r'"([0-9a-f-]{36})"', allowed)) == {"12338af0-0e69-4776-bea7-57ae8d297424", "21090545-7ca7-4776-b22c-e363652d74d2", "ba92f5b4-2d11-453d-a403-e96b0029c9fe", "2a2b9908-6ea1-4ae2-8e65-a410df84e7d1"}


def test_the_plan_role_is_denied_the_states_that_hold_the_draw_and_passwords():
    bootstrap = (HERE / "aws" / "bootstrap" / "main.tf").read_text(encoding="utf-8")
    assert 'zone_d_state  = "azure/zone-d.tfstate"' in bootstrap and re.search(r'sealed_states = concat\(\[local\.zone_d_state, "azure/europe-identity\.tfstate"', bootstrap)
    denied = bootstrap[bootstrap.index('"NeverReadSealedState"'):]
    denied = denied[:denied.index("}\n")]
    assert '"Deny"' in denied and '"s3:GetObject"' in denied and '"s3:GetObjectVersion"' in denied and "local.sealed_states" in denied
    for stack, key in (("zone-d", "azure/zone-d.tfstate"), ("europe-identity", "azure/europe-identity.tfstate")):
        assert f'key = "{key}"' in (HERE / "azure" / stack / "versions.tf").read_text(encoding="utf-8")


def test_sc75_no_stack_sends_entra_logs_to_sentinel():
    for path in HERE.rglob("*.tf"):
        if ".terraform" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        assert "azurerm_monitor_aad_diagnostic_setting" not in text and "microsoft.aadiam" not in text.lower(), path


def workflow(path=WORKFLOW):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def steps(job):
    return workflow()["jobs"][job]["steps"]


def test_the_workflow_builds_only_through_the_switch_and_never_prints_the_draw():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert not re.search(r"^\s*(- run: |run: |)terraform ", text, re.MULTILINE)
    commands = "\n".join(step.get("run", "") for step in steps("on"))
    assert "switch.py apply" in commands and "switch.py variables" in commands and "seed.py select" in commands
    for line in commands.splitlines():
        if "selection" in line or "tfvars" in line:
            assert not re.search(r"\b(cat|jq|tee|echo|head|less)\b", line), line
    assert "remote-desktop" not in text and "nsg" not in text.lower() and "SC-74" not in text
    assert "upload-artifact" not in text


def test_switching_on_needs_a_reviewer_and_switching_off_does_not():
    on, off = workflow()["jobs"], workflow(OFF_WORKFLOW)["jobs"]
    assert on["on"]["environment"] == "azure-apply" and "approval" in on["on"]["needs"]
    assert off["off"]["environment"] == "azure-off"
    assert "AZURE_OFF_CLIENT_ID" in json.dumps(off) and "AZURE_APPLY_CLIENT_ID" not in json.dumps(off)


def test_zone_d_goes_off_every_night_whatever_waits_for_approval():
    on, off = workflow(), workflow(OFF_WORKFLOW)
    assert len(off["on"]["schedule"]) == 2 and "workflow_call" in off["on"]
    assert off["concurrency"]["group"] != on["concurrency"]["group"]
    names = [step.get("name") for step in off["jobs"]["off"]["steps"]]
    assert switch.WAITING_STEP in names
    assert "switch.py wait off" in off["jobs"]["off"]["steps"][names.index(switch.WAITING_STEP)]["run"]


def test_every_session_ends_by_itself_even_when_the_nightly_run_is_late():
    session = workflow(SESSION_WORKFLOW)
    assert session["on"]["workflow_run"] == {"workflows": [workflow()["name"]], "types": ["completed"]}
    group = session["concurrency"]["group"]
    assert session["concurrency"]["cancel-in-progress"] == "true"
    assert "workflow_run.conclusion == 'success'" in group and "head_branch == 'main'" in group and "|| github.run_id }}" in group
    timer, off = session["jobs"]["time-is-up"], session["jobs"]["off"]
    assert timer["environment"] == "zone-d-session" and "conclusion == 'success'" in timer["if"]
    assert off["needs"] == "time-is-up" and off["uses"] == "./.github/workflows/zone-d-off.yml" and "if" not in off
    assert any("environments/zone-d-session" in step.get("run", "") for step in steps("approval"))


def test_a_failed_or_cancelled_build_is_switched_off():
    job = workflow()["jobs"]["off"]
    assert job["uses"] == "./.github/workflows/zone-d-off.yml" and job["needs"] == "started"
    assert "always()" in job["if"] and "needs.started.outputs.on == 'true'" in job["if"]
    asking = workflow()["jobs"]["started"]
    assert asking["needs"] == "on" and all(word in asking["if"] for word in ("always()", "failure", "cancelled"))


def test_the_runner_signs_in_again_before_its_access_is_removed():
    closing = [i for i, step in enumerate(steps("on")) if "access close" in step.get("run", "")]
    assert len(closing) == 1 and steps("on")[closing[0]]["if"] == "always()"
    before = steps("on")[closing[0] - 1]
    assert before["uses"].startswith("azure/login@") and before["if"] == "always()"


def test_the_state_is_saved_with_new_credentials_after_a_failed_build():
    saving = next(i for i, step in enumerate(steps("on")) if "save-state" in step.get("run", ""))
    assert steps("on")[saving]["if"] == "always()" and steps("on")[saving - 1]["if"] == "always()"
    assert steps("on")[saving - 1]["uses"].startswith("aws-actions/configure-aws-credentials@")


def test_every_allowlisted_address_is_masked_before_anything_uses_it():
    run = "\n".join(step.get("run", "") for step in steps("on"))
    assert run.index("::add-mask::$one") < run.index("switch.py variables") < run.index("switch.py apply")


def test_the_bank_reads_payments_and_writes_only_its_answers():
    main = (HERE / "azure" / "zone-d" / "main.tf").read_text(encoding="utf-8")
    storage = hcl_block(HERE / "azure" / "zone-d" / "main.tf", 'resource "azurerm_role_assignment" "storage"')
    assert 'toset(["installer"])' in storage
    files = hcl_block(HERE / "azure" / "zone-d" / "main.tf", 'resource "azurerm_role_assignment" "bank_files"')
    assert re.findall(r'^\s+([\w-]+)\s+= "(Storage Blob Data \w+)"', files, re.MULTILINE) == [("payments", "Storage Blob Data Reader"), ("bank-status", "Storage Blob Data Contributor")]
    assert "azurerm_storage_container.settlement[each.key].id" in files and 'workload["bank"]' in files
    assert main.count('workload["bank"].principal_id') == 2


def test_the_build_checks_both_environments_accept_main_only():
    steps = workflow()["jobs"]["approval"]["steps"]
    check = next(step for step in steps if "deployment-branch-policies" in step.get("run", ""))
    assert "for environment in azure-apply azure-off" in check["run"] and '"$branches" != main' in check["run"]
