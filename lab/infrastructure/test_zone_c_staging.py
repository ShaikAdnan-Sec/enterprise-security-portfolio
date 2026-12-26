import importlib.util
import json
import re
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
STAGING = HERE / "aws" / "zone-c-staging"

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
                 "describe-vpc-endpoints": "VpcEndpoints", "describe-instances": "Reservations", "describe-volumes": "Volumes", "describe-addresses": "Addresses"}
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
    assert {name for name, block in blocks.items() if "manages_users     = true" in block} == {"staging"}


def test_the_names_the_company_repository_needs_are_the_ones_staging_gives():
    template = (HERE.parent / "delivery" / "company" / "config" / "staging.env.template").read_text(encoding="utf-8")
    outputs = (STAGING / "outputs.tf").read_text(encoding="utf-8")
    committed = re.search(r'output "committed" \{.*?value = \{(.*?)\n  \}', outputs, re.DOTALL)[1]
    assert set(re.findall(r"\{\{(\w+)\}\}", template)) == set(re.findall(r"(\w+)\s+= ", committed))
