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
        assert fake.calls == ["init", "plan", "apply"]
        said.append(capsys.readouterr())
    assert said[0] == said[1] == ("Nothing in the plan is charged by the hour\nThe sandbox is built\n", "")


@pytest.mark.parametrize("step", ["init", "plan", "apply"])
def test_a_failure_shows_nothing_of_what_terraform_said(terraform, tmp_path, capsys, step):
    terraform(fail=step)
    assert sandbox.main(["apply", "--variables", str(variables(tmp_path, True))]) == 1
    out, err = capsys.readouterr()
    assert "aws_" not in out + err and "forgotten" not in out + err
    assert err.startswith("error: ") and sandbox.SILENT in err


def test_a_plan_with_something_charged_is_refused_without_naming_it(terraform, tmp_path, capsys):
    fake = terraform(plan=[("aws_instance.experiment", "aws_instance")])
    assert sandbox.main(["apply", "--variables", str(variables(tmp_path, False))]) == 1
    out, err = capsys.readouterr()
    assert fake.calls == ["init", "plan"] and "aws_instance" not in out + err and "charged by the hour" in err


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
    assert 'zone              = "zone-c-sandbox"' in modules["sandbox"] and "manages_users     = true" in modules["sandbox"] and "aws.sandbox" in modules["sandbox"]
    assert 'zone              = "zone-c-sandbox"' in modules["security_sandbox"] and "aws.security" in modules["security_sandbox"]
    assert not any("manages_users" in body for name, body in modules.items() if name != "sandbox")


def test_the_forgotten_user_carries_the_prefix_its_build_role_may_manage():
    main = terraform_files()["main.tf"]
    owner = re.search(r'owner  = "([^"]+)"', main)[1]
    assert 'name                 = "sandbox-${local.owner}"' in main and 'name        = "sandbox-outside-the-scenario"' in main
    assert re.fullmatch(r"[a-z]+\.[a-z]+", owner)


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


def test_the_workflow_never_says_what_was_built():
    summary = next(step["run"] for step in yaml.load(text_of(WORKFLOW), Loader=yaml.BaseLoader)["jobs"]["build"]["steps"] if step.get("name") == "Say what was built")
    assert "trail" not in summary.lower() and "key" not in summary.lower() and "SC-32" not in summary
