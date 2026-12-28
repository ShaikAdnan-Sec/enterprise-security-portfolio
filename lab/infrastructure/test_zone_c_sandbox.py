import csv
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
SANDBOX = HERE / "aws" / "zone-c-sandbox"
REPOSITORY = HERE.parents[1]
WORKFLOW = REPOSITORY / ".github" / "workflows" / "zone-c-sandbox.yml"

spec = importlib.util.spec_from_file_location("zone_c_sandbox", SANDBOX / "build.py")
sandbox = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sandbox)
switch = sandbox.switch


def text_of(path):
    return path.read_text(encoding="utf-8")


def terraform_files():
    return {path.name: text_of(path) for path in sorted(SANDBOX.glob("*.tf"))}


def selection(folder, enabled):
    path = folder / "selection.json"
    path.write_text(json.dumps({"draw": 1, "zone": "C", "enabled": enabled}), encoding="utf-8")
    return path


class Terraform:
    def __init__(self, fail=None, plan=()):
        self.fail, self.plan, self.calls = fail, list(plan), []

    def shown(self, arguments, what):
        self.calls.append(f"shown {arguments[0]}")
        assert all(target in sandbox.shared() for target in arguments if target.startswith("-target=")) and any(target.startswith("-target=") for target in arguments) or arguments[0] == "apply"
        if self.fail == f"shown {arguments[0]}":
            raise switch.SwitchError(f"{what} failed")
        print(f"terraform {arguments[0]} of what both outcomes share")

    def run(self, command, cwd=None, **options):
        self.calls.append(command[1])
        code = 1 if command[1] == self.fail else 0
        return subprocess.CompletedProcess(command, code, stdout=f"aws_cloudtrail.this aws_iam_user.forgotten {command[1]}", stderr="Error: aws_iam_access_key.forgotten")

    def call(self, command, cwd=None, env=None):
        changes = [{"address": address, "type": kind, "change": {"actions": ["create"], "after": {}}} for address, kind in self.plan]
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps({"resource_changes": changes}), stderr="")


@pytest.fixture
def terraform(monkeypatch):
    monkeypatch.setattr(switch, "terraform", switch.terraform)

    def make(**options):
        fake = Terraform(**options)
        monkeypatch.setattr(sandbox.subprocess, "run", fake.run)
        monkeypatch.setattr(sandbox, "shown", fake.shown)
        monkeypatch.setattr(switch, "call", fake.call)
        monkeypatch.setattr(switch, "aws", lambda arguments, env=None, region=None: {"Account": "111111111111"} if arguments[0] == "sts" else {"KeyMetadata": {"Arn": "arn:aws:kms:ap-southeast-5:111111111111:key/mock"}})
        monkeypatch.setattr(switch, "clear_stale_lock", lambda bucket: None)
        return fake

    return make


def variables(folder, forgotten):
    path = folder / f"sandbox-{forgotten}.tfvars.json"
    path.write_text(json.dumps({"forgotten": forgotten}), encoding="utf-8")
    return path


@pytest.mark.parametrize("enabled,forgotten", [(["SC-32"], True), ([], False), (["SC-61", "SC-63"], False), (["SC-61", "SC-32"], True)])
def test_the_variables_follow_the_draw_and_read_the_same_either_way(tmp_path, capsys, enabled, forgotten):
    out = tmp_path / "sandbox.tfvars.json"
    assert sandbox.main(["variables", "--variants", str(selection(tmp_path, enabled)), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8")) == {"forgotten": forgotten}
    assert capsys.readouterr() == ("Variables written\n", "")


def test_the_variables_are_never_written_inside_the_repository(tmp_path, capsys):
    out = SANDBOX / "sandbox.tfvars.json"
    assert sandbox.main(["variables", "--variants", str(selection(tmp_path, ["SC-32"])), "--out", str(out)]) == 1
    assert not out.exists() and "outside the repository" in capsys.readouterr().err


def test_both_outcomes_are_built_with_the_same_words(terraform, tmp_path, capsys):
    said = []
    for forgotten in (True, False):
        fake = terraform()
        assert sandbox.main(["apply", "--variables", str(variables(tmp_path, forgotten))]) == 0
        assert fake.calls == ["init", "shown plan", "shown apply", "plan", "apply"]
        said.append(capsys.readouterr())
    assert said[0] == said[1] == ("terraform plan of what both outcomes share\nterraform apply of what both outcomes share\nWhat both outcomes share is built\nNothing in the plan is charged by the hour\nThe sandbox is built\n", "")


def test_only_what_both_outcomes_share_is_ever_shown():
    resources = {f"{kind}.{name}": body for kind, name, body in sandbox.RESOURCE.findall(text_of(SANDBOX / "main.tf"))}
    outcome = {address for address, body in resources.items() if "var.forgotten" in body}
    assert outcome == {"aws_cloudtrail.this", "aws_iam_policy.outside_the_scenario", "aws_iam_user.forgotten", "aws_iam_user_policy_attachment.forgotten", "aws_iam_access_key.forgotten"}
    assert sandbox.shared() == ["-target=module.archive", *(f"-target={address}" for address in resources if address not in outcome)]
    assert len(resources) == len(re.findall(r'(?m)^resource "', text_of(SANDBOX / "main.tf"))) and "var.forgotten" not in text_of(HERE / "aws" / "modules" / "log-archive" / "main.tf")


@pytest.mark.parametrize("step", ["init", "plan", "apply"])
def test_a_failure_shows_nothing_of_what_terraform_said(terraform, tmp_path, capsys, step):
    terraform(fail=step)
    assert sandbox.main(["apply", "--variables", str(variables(tmp_path, True))]) == 1
    out, err = capsys.readouterr()
    assert "aws_" not in out + err and "forgotten" not in out + err
    assert err.startswith("error: ") and sandbox.SILENT in err


@pytest.mark.parametrize("reference", ["aws_iam_user.forgotten[0].arn", "local.trail_or_not", "aws_cloudtrail.this[0].arn"])
def test_a_resource_that_leans_on_the_outcome_is_never_shown(reference):
    text = text_of(SANDBOX / "main.tf").replace("locals {\n", "locals {\n  trail_or_not = var.forgotten ? \"none\" : \"sandbox\"\n", 1)
    text += f'\nresource "aws_s3_object" "note" {{\n  bucket  = aws_s3_bucket.experiment.id\n  key     = "note"\n  content = {reference}\n}}\n'
    assert "-target=aws_s3_object.note" not in sandbox.shared(text) and "-target=aws_s3_bucket.experiment" in sandbox.shared(text)


def test_a_plan_with_something_charged_is_refused_without_naming_it(terraform, tmp_path, capsys):
    fake = terraform(plan=[("aws_instance.experiment", "aws_instance")])
    assert sandbox.main(["apply", "--variables", str(variables(tmp_path, False))]) == 1
    out, err = capsys.readouterr()
    assert fake.calls == ["init", "shown plan"] and "aws_instance" not in out + err and "charged by the hour" in err


def test_a_failure_in_what_both_outcomes_share_says_where_and_builds_nothing_more(terraform, tmp_path, capsys):
    fake = terraform(fail="shown apply")
    assert sandbox.main(["apply", "--variables", str(variables(tmp_path, True))]) == 1
    assert fake.calls == ["init", "shown plan", "shown apply"] and "Building what both outcomes share failed" in capsys.readouterr().err


@pytest.mark.parametrize("unsaved", [False, True])
def test_a_state_terraform_could_not_save_is_saved_without_a_word_of_it(terraform, monkeypatch, tmp_path, capsys, unsaved):
    fake = terraform()
    monkeypatch.setattr(switch, "HERE", tmp_path)
    if unsaved:
        (tmp_path / "errored.tfstate").write_text("{}", encoding="utf-8")
    assert sandbox.main(["save-state"]) == 0
    assert fake.calls == (["init", "state"] if unsaved else []) and not (tmp_path / "errored.tfstate").exists()
    assert capsys.readouterr() == ("The state was saved on the second attempt\n" if unsaved else "Terraform saved its state itself\n", "")


def test_nothing_charged_by_the_hour_is_declared_and_no_value_leaves_the_state():
    files = terraform_files()
    declared = {kind for text in files.values() for kind, _ in switch.DECLARED.findall(text)}
    assert declared and not declared & switch.CHARGED
    assert not any('output "' in text for text in files.values())
    assert "#" not in "".join(files.values()).replace("${", "")


def test_the_sandbox_has_its_own_state_and_roles():
    versions = terraform_files()["versions.tf"]
    bootstrap = text_of(HERE / "aws" / "bootstrap" / "main.tf")
    identity = text_of(HERE / "aws" / "zone-c-identity" / "main.tf")
    state = re.search(r'key = "([^"]+)"', versions)[1]
    assert state == switch.STATE == "aws/zone-c-sandbox.tfstate" and state in json.loads(re.search(r"zone_c_states = (\[.+\])", bootstrap)[1])
    assert versions.count("role/lab-zone-c-sandbox-build") == 2 and '"zone-c-sandbox"]' in bootstrap
    modules = {name: body for name, body in re.findall(r'module "(\w+)" \{(.*?)\n\}', identity, re.DOTALL)}
    assert 'zone              = "zone-c-sandbox"' in modules["sandbox"] and 'user_path         = "/engineers/"' in modules["sandbox"] and "aws.sandbox" in modules["sandbox"]
    assert 'zone               = "zone-c-sandbox"' in modules["security_sandbox"] and "manages_identities = false" in modules["security_sandbox"] and "aws.security" in modules["security_sandbox"]
    assert not any("user_path" in body or "manages_identities" in body for name, body in modules.items() if name not in ("sandbox", "security_sandbox"))


def test_the_forgotten_user_sits_where_its_build_role_may_manage_it():
    main = terraform_files()["main.tf"]
    owner = re.search(r'owner  = "([^"]+)"', main)[1]
    user = re.search(r'resource "aws_iam_user" "forgotten" \{(.*?)\n\}', main, re.DOTALL)[1]
    assert "name                 = local.owner" in user and 'path                 = "/engineers/"' in user
    assert 'name        = "sandbox-outside-the-scenario"' in main and re.fullmatch(r"[a-z]+\.[a-z]+", owner)


def test_the_owner_of_the_forgotten_key_is_an_engineer_of_orvessapay_who_still_works_there(tmp_path):
    owner = re.search(r'owner  = "([^"]+)"', terraform_files()["main.tf"])[1]
    subprocess.run([sys.executable, str(REPOSITORY / "lab" / "population" / "generate.py"), "--out", str(tmp_path), "--summary", str(tmp_path / "SUMMARY.md")], check=True, capture_output=True)
    accounts = json.loads((tmp_path / "directory_plan.json").read_text(encoding="utf-8"))["accounts"]
    number = next(account["employee_id"] for account in accounts if account["mail"] == f"{owner}@orvessa.example")
    with open(tmp_path / "hr_employees.csv", encoding="utf-8", newline="") as f:
        person = next(row for row in csv.DictReader(f) if row["employee_id"] == number)
    readme = text_of(SANDBOX / "files" / "README.txt")
    assert person["department_code"] == "ENW" and person["status"] == "Active" and person["hire_date"] < "2026-12-01"
    assert f"Owner: {person['display_name']}, {person['team']}" in readme


def test_the_experiments_samples_add_up():
    with open(SANDBOX / "files" / "samples" / "settlement-2026-12-01.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows
    for row in rows:
        gross, fees, refunds, net = (round(float(row[name]) * 100) for name in ("gross_myr", "fees_myr", "refunds_myr", "net_myr"))
        assert gross - fees - refunds == net and abs(gross * 15 - fees * 1000) <= 500


def test_the_workflow_reads_the_draw_without_showing_it():
    flow = yaml.load(text_of(WORKFLOW), Loader=yaml.BaseLoader)
    jobs = flow["jobs"]
    assert list(flow["on"]) == ["workflow_dispatch"] and jobs["approval"]["if"] == "github.ref == 'refs/heads/main'"
    assert jobs["build"]["environment"] == "zone-c-apply" and jobs["build"]["needs"] == "approval"
    runs = [step.get("run", "") for step in jobs["build"]["steps"]]
    reading = next(run for run in runs if "seed.py select" in run)
    assert reading.index("seed.py select") < reading.index("build.py variables") < reading.index('rm -f "$RUNNER_TEMP/selection.json"')
    assert not any(re.search(r"\b(cat|jq|head|tail|less|echo \$|printf)\b.*(selection|tfvars)", run) for run in runs)
    assert not any(re.search(r"(?m)^\s*terraform ", run) for run in runs)
    cleanup = next(step for step in jobs["build"]["steps"] if "Remove the private files" == step.get("name"))
    assert cleanup["if"] == "always()" and "selection.json" in cleanup["run"] and "sandbox.tfvars.json" in cleanup["run"]
    saving = next(step for step in jobs["build"]["steps"] if step.get("name") == "Save the state if Terraform could not")
    assert saving["if"] == "failure() || cancelled()" and "build.py save-state" in saving["run"]


def test_the_workflow_never_says_what_was_built():
    summary = next(step["run"] for step in yaml.load(text_of(WORKFLOW), Loader=yaml.BaseLoader)["jobs"]["build"]["steps"] if step.get("name") == "Say what was built")
    assert "trail" not in summary.lower() and "key" not in summary.lower() and "SC-32" not in summary
