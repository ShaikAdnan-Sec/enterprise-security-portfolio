import importlib.util
import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
STAGING = HERE / "aws" / "zone-c-staging"
WORKFLOWS = HERE.parents[1] / ".github" / "workflows"

spec = importlib.util.spec_from_file_location("zone_c_staging", STAGING / "switch.py")
staging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(staging)
switch = staging.switch

spec = importlib.util.spec_from_file_location("zone_c_production", HERE / "aws" / "zone-c" / "switch.py")
production = importlib.util.module_from_spec(spec)
spec.loader.exec_module(production)


def answer(code=0, out=None, err=""):
    return subprocess.CompletedProcess([], code, stdout="" if out is None else json.dumps(out), stderr=err)


@pytest.fixture
def clock(monkeypatch):
    now = {"t": 0.0}
    monkeypatch.setattr(switch.time, "monotonic", lambda: now["t"])
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: now.__setitem__("t", now["t"] + seconds))


class Account:
    def __init__(self, keys=("AKIAEXAMPLE0001",), user=True, refuse=False):
        self.keys, self.user, self.refuse, self.clusters, self.commands, self.roles = list(keys), user, refuse, ["orvessapay-staging"], [], []

    def __call__(self, command, cwd=None, env=None):
        self.commands.append(command)
        service, action = command[1:3]
        if action == "assume-role":
            self.roles.append(command[command.index("--role-arn") + 1])
            return answer(out={"Credentials": {"AccessKeyId": "a", "SecretAccessKey": "b", "SessionToken": "c"}})
        if action == "list-access-keys":
            return answer(out={"AccessKeyMetadata": [{"AccessKeyId": key} for key in self.keys]}) if self.user else answer(254, err="An error occurred (NoSuchEntity)")
        if action == "delete-access-key":
            if self.refuse:
                return answer(254, err="An error occurred (AccessDenied)")
            self.keys.remove(command[command.index("--access-key-id") + 1])
            return answer()
        if action == "delete-cluster":
            self.clusters.clear()
            return answer(out={})
        if action == "list-clusters":
            return answer(out={"clusters": self.clusters if command[command.index("--region") + 1] == switch.REGION else []})
        if action == "describe-cluster":
            return answer(out={"cluster": {"status": "ACTIVE"}})
        empty = {"list-nodegroups": "nodegroups", "describe-db-instances": "DBInstances", "describe-load-balancers": "LoadBalancers", "describe-nat-gateways": "NatGateways",
                 "describe-vpc-endpoints": "VpcEndpoints", "describe-instances": "Reservations", "describe-volumes": "Volumes", "describe-addresses": "Addresses", "list-web-acls": "WebACLs"}
        return answer(out={empty[action]: []})


@pytest.fixture
def account(monkeypatch, clock):
    def prepare(**state):
        cloud = Account(**state)
        monkeypatch.setattr(switch, "call", cloud)
        monkeypatch.setenv("TF_VAR_staging_account_id", "333333333333")
        monkeypatch.setenv("TF_VAR_security_account_id", "222222222222")
        monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
        return cloud

    return prepare


def test_switching_off_removes_what_is_charged_and_the_pipelines_key(account, capsys):
    cloud = account()
    assert staging.main(["off"]) == 0
    assert not cloud.clusters and not cloud.keys
    assert cloud.roles == ["arn:aws:iam::333333333333:role/lab-zone-c-staging-off", "arn:aws:iam::222222222222:role/lab-zone-c-staging-off"]
    assert "Zone C staging is off." in capsys.readouterr().out


def test_a_key_is_never_shown_in_full(account, capsys):
    account()
    staging.main(["off"])
    assert "AKIAEXAMPLE0001" not in capsys.readouterr().out


def test_staging_counts_as_off_before_the_pipeline_ever_had_a_user(account):
    assert account(user=False) and staging.main(["off"]) == 0


def test_a_key_that_stays_fails_the_switch_off(account, capsys):
    account(refuse=True)
    assert staging.main(["off"]) == 1
    assert "pipeline key" in capsys.readouterr().err


def test_only_the_pipelines_user_loses_its_keys(account):
    cloud = account()
    staging.main(["off"])
    assert {command[command.index("--user-name") + 1] for command in cloud.commands if "--user-name" in command} == {"orvessapay-ci"}


def test_production_keeps_its_own_settings():
    assert (production.SWITCH, production.STATE, production.CLUSTER, production.ACCOUNT, production.ON_WORKFLOW) == ("zone-c", "aws/zone-c.tfstate", "orvessapay-prod", "production", "zone-c.yml")
    assert production.HERE.name == "zone-c" and production.remaining.__module__ == "zone_c_production" and "NoSuchEntity" not in production.GONE
    for setting in ("SWITCH", "STATE", "CLUSTER", "ACCOUNT", "ON_WORKFLOW", "TITLE", "HERE"):
        assert getattr(production, setting) != getattr(switch, setting), setting


def test_the_switch_and_terraform_name_the_same_things():
    main, versions, pipeline = ((STAGING / name).read_text(encoding="utf-8") for name in ("main.tf", "versions.tf", "pipeline.tf"))
    assert f'"{switch.CLUSTER}"' in main and f'lab-switch = "{switch.SWITCH}"' in main
    assert f'key = "{switch.STATE}"' in versions and f"role/lab-{switch.SWITCH}-build" in versions
    assert f'"{staging.PIPELINE_USER}"' in pipeline


def test_sc99_staging_and_its_pipeline_are_watched_by_nothing():
    terraform = "\n".join(path.read_text(encoding="utf-8") for path in sorted(STAGING.glob("*.tf")))
    on, production = ((WORKFLOWS / name).read_text(encoding="utf-8") for name in ("zone-c-staging.yml", "zone-c.yml"))
    company = HERE.parent / "delivery" / "company"
    shipping = ("lab/monitoring/check.py", "deploy.py monitor", "switch.py monitoring")
    assert all(step in production for step in shipping)
    assert not any(step in on for step in shipping)
    assert not any(f'resource "{kind}"' in terraform for kind in ("aws_sqs_queue", "aws_s3_bucket_notification", "aws_cloudwatch_log_subscription_filter"))
    assert "monitoring" not in terraform.lower()
    scripts = [path for folder in (company / ".github" / "workflows", company / "ci") for path in sorted(folder.iterdir())]
    assert len(scripts) >= 6
    assert not any(word in path.read_text(encoding="utf-8").lower() for path in scripts for word in ("elastic", "siem", "audit-log", "logs-"))


def test_the_free_part_holds_nothing_that_lives_for_a_session_only():
    targets = {target.removeprefix("-target=") for target in switch.free_resources()}
    assert {"module.platform.aws_vpc.this", "module.archive.aws_s3_bucket.this", "aws_iam_user.pipeline", "aws_iam_access_key.developer", "aws_ecr_repository.service"} <= targets
    assert not {"aws_iam_access_key.pipeline", "aws_eks_access_entry.pipeline", "module.platform.aws_eks_cluster.this"} & targets
    assert not any("siem" in target or "security" in target.split(".")[-1] for target in targets)


@pytest.mark.parametrize("command,name", [("committed", "committed"), ("pipeline-key", "pipeline_key")])
def test_secrets_are_handed_over_in_a_private_file_only(monkeypatch, tmp_path, capsys, command, name):
    monkeypatch.setattr(switch, "outputs", lambda: {name: {"value": "hidden-value"}})
    out = tmp_path / "values.json"
    assert staging.main([command, "--out", str(out)]) == 0
    assert json.loads(out.read_text()) == {"value": "hidden-value"} and "hidden-value" not in capsys.readouterr().out
    assert staging.main([command, "--out", str(STAGING / "values.json")]) == 1 and not (STAGING / "values.json").exists()


def test_only_staging_has_users_that_the_roles_manage():
    identity = (HERE / "aws" / "zone-c-identity" / "main.tf").read_text(encoding="utf-8")
    blocks = {name: block for name, block in re.findall(r'module "(\w+)" \{(.*?)\n\}', identity, re.DOTALL)}
    assert {name for name, block in blocks.items() if f'session_user      = "{staging.PIPELINE_USER}"' in block} == {"staging"} and identity.count("session_user") == 1


def test_the_names_the_company_repository_needs_are_the_ones_staging_gives():
    template = (HERE.parent / "delivery" / "company" / "config" / "staging.env.template").read_text(encoding="utf-8")
    outputs = (STAGING / "outputs.tf").read_text(encoding="utf-8")
    committed = re.search(r'output "committed" \{.*?value = \{(.*?)\n  \}', outputs, re.DOTALL)[1]
    assert set(re.findall(r"\{\{(\w+)\}\}", template)) == set(re.findall(r"(\w+)\s+= ", committed))


def staged(text):
    for ours, theirs in (("Zone C", "Zone C staging"), ("aws/zone-c/", "aws/zone-c-staging/"), ("zone-c-off", "zone-c-staging-off"), ("group: zone-c-session", "group: zone-c-staging-session"),
                         ("TF_VAR_production_account_id", "TF_VAR_staging_account_id"), ("AWS_PRODUCTION_ACCOUNT_ID", "AWS_STAGING_ACCOUNT_ID")):
        text = text.replace(ours, theirs)
    return text


def workflow(name):
    return yaml.load((WORKFLOWS / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def steps():
    return workflow("zone-c-staging.yml")["jobs"]["on"]["steps"]


@pytest.mark.parametrize("name", ["off", "session"])
def test_staging_ends_the_way_production_does(name):
    theirs, ours = ((WORKFLOWS / f"{zone}-{name}.yml").read_text(encoding="utf-8") for zone in ("zone-c", "zone-c-staging"))
    monitoring = "      - name: Switch the monitoring platform off, unless another run still uses it\n"
    assert (monitoring in theirs) == (name == "off") and monitoring not in ours
    theirs = theirs.split(monitoring)[0]
    without_times = lambda text: re.sub(r'- cron: ".*"', "- cron", text).replace(" && vars.AWS_STAGING_ACCOUNT_ID != ''", "")
    assert without_times(staged(theirs)) == without_times(ours)


def test_the_two_nightly_switch_offs_do_not_start_together():
    times = [entry["cron"] for name in ("zone-c-off.yml", "zone-c-staging-off.yml") for entry in workflow(name)["on"]["schedule"]]
    assert len(times) == len(set(times)) == 4


def test_the_workflows_the_switch_waits_for_exist():
    assert all((WORKFLOWS / name).exists() for name in (switch.ON_WORKFLOW, *switch.OFF_WORKFLOWS))
    assert workflow("zone-c-staging-session.yml")["on"]["workflow_run"]["workflows"] == [workflow(switch.ON_WORKFLOW)["name"]]


def test_staging_needs_the_owners_approval_and_goes_off_after_a_failure():
    jobs = workflow("zone-c-staging.yml")["jobs"]
    assert jobs["on"]["environment"] == "zone-c-apply" and jobs["on"]["needs"] == "approval"
    checks = json.dumps(jobs["approval"])
    assert "required_reviewers" in checks and "zone-c-session" in checks and "AWS_STAGING_ACCOUNT_ID" in checks
    assert jobs["off"]["uses"] == "./.github/workflows/zone-c-staging-off.yml" and "always()" in jobs["off"]["if"]


def test_the_company_gets_its_repository_and_key_only_when_staging_is_ready():
    commands = "\n".join(step.get("run", "") for step in steps())
    order = ["variable STAGING off", "switch.py apply --only-free", "repository.py publish", "switch.py apply --variables", "test tests", "check_staging_open.py", 'repository.py secret "$name"', "switch.py lock-down", "check_staging_closed.py", "variable STAGING on"]
    assert [commands.index(part) for part in order] == sorted(commands.index(part) for part in order)


def test_neither_the_draw_nor_a_secret_is_shown():
    commands = "\n".join(step.get("run", "") for step in steps())
    for line in commands.splitlines():
        if any(name in line for name in ("selection.json", "committed.json", "tfvars", "settings.json")):
            assert not re.search(r"\b(cat|jq|tee|echo|head|less)\b", line), line
        if "pipeline.json" in line and "jq" in line:
            assert line.rstrip().endswith('| python lab/delivery/repository.py secret "$name"')
    text = (WORKFLOWS / "zone-c-staging.yml").read_text(encoding="utf-8")
    assert not re.search(r"SC-\d", text) and "upload-artifact" not in text
    removing = next(step for step in steps() if step.get("name") == "Remove the private files")
    written = set(re.findall(r"\$RUNNER_TEMP/(\w+\.json)", commands)) - {"images.json", "next.json"}
    assert removing["if"] == "always()" and all(name in removing["run"] for name in written)


def test_a_failing_live_check_shows_no_key():
    text = (STAGING / "live" / "check_staging_open.py").read_text(encoding="utf-8")
    assert not re.search(r"assert .*(env|committed|pipeline)\b", text)
    assert "--tb=line" in next(step["run"] for step in steps() if "check_staging_open.py" in step.get("run", ""))


def test_the_live_checks_use_stagings_own_names(monkeypatch):
    names = (STAGING / "live" / "staging.py").read_text(encoding="utf-8")
    assert 'HERE.parent / "switch.py"' in names and 'sys.modules["switch"] = switch' in names
    assert 'f"TF_VAR_{switch.ACCOUNT}_account_id"' in (HERE / "aws" / "zone-c" / "live" / "shared.py").read_text(encoding="utf-8")
    for path in (STAGING / "live").glob("*.py"):
        assert "clusterrolebinding" not in path.read_text(encoding="utf-8").lower()


def test_a_first_build_starts_in_an_empty_account(monkeypatch):
    done = []
    monkeypatch.setattr(switch, "init", lambda: None)
    monkeypatch.setattr(switch, "call", lambda *arguments, **options: pytest.fail("Staging was never named differently, so nothing is looked up"))
    monkeypatch.setattr(switch, "terraform", lambda arguments, what: done.append(arguments))
    monkeypatch.setattr(switch, "refuse_what_is_charged", lambda plan: None)
    switch.apply("x.json")
    assert [arguments[0] for arguments in done] == ["plan", "apply", "apply"] and not any("-refresh-only" in arguments for arguments in done)


def test_the_free_part_can_be_built_alone(monkeypatch, capsys):
    done = []
    monkeypatch.setattr(switch, "init", lambda: None)
    monkeypatch.setattr(switch, "build_free_part", lambda variables: done.append("free"))
    monkeypatch.setattr(switch, "terraform", lambda arguments, what: done.append(what))
    assert staging.main(["apply", "--only-free", "--variables", "x.json"]) == 0
    assert done == ["free"] and "nothing charged by the hour was started" in capsys.readouterr().out


def test_nothing_in_the_free_part_reads_a_value_of_the_hourly_part():
    outputs = (HERE / "aws" / "modules" / "orvessapay" / "outputs.tf").read_text(encoding="utf-8")
    hourly = "|".join(f"{kind}\\.{name}" for kind, name in switch.DECLARED.findall((HERE / "aws" / "modules" / "orvessapay" / "running.tf").read_text(encoding="utf-8")))
    paid = {name for name, body in re.findall(r'output "(\w+)" \{(.*?)\n\}', outputs, re.DOTALL) if re.search(hourly, body)}
    assert {"access", "cluster_name", "database", "firewall"} <= paid and not {"document_store", "firewall_log"} & paid
    for folder in ("zone-c", "zone-c-staging"):
        for path in (HERE / "aws" / folder).glob("*.tf"):
            if path.name not in (switch.HOURLY, "outputs.tf"):
                used = set(re.findall(r"module\.platform\.(\w+)", path.read_text(encoding="utf-8")))
                assert not used & paid, f"{folder}/{path.name}: {used & paid}"


def test_staging_uses_the_provider_versions_production_was_proven_with():
    import re
    blocks = lambda text: dict(re.findall(r'(provider "[^"]+") \{(.*?)\n\}', text, re.S))
    production, staging = (blocks((HERE / "aws" / name / ".terraform.lock.hcl").read_text(encoding="utf-8")) for name in ("zone-c", "zone-c-staging"))
    assert production and all(staging.get(provider) == locked for provider, locked in production.items())


def test_a_measurement_never_ends_a_paid_session():
    for name in ("How full the one worker node is", "Nothing stops a change that nobody else has seen"):
        command = next(step["run"] for step in steps() if step.get("name") == name)
        assert '|| echo "::warning::' in command
