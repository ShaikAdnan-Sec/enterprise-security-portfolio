import base64
import datetime
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]
ZONE_C = HERE / "aws" / "zone-c"
WORKFLOW = REPOSITORY / ".github" / "workflows" / "zone-c.yml"
OFF_WORKFLOW = WORKFLOW.with_name("zone-c-off.yml")
SESSION_WORKFLOW = WORKFLOW.with_name("zone-c-session.yml")
APPLICATION_WORKFLOW = WORKFLOW.with_name("orvessapay.yml")
PLATFORM = HERE / "aws" / "modules" / "orvessapay"

spec = importlib.util.spec_from_file_location("zone_c_switch", ZONE_C / "switch.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)
FILES = [path for folder in switch.PARTS for path in sorted(folder.glob("*.tf"))]


def answer(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, stdout=out if isinstance(out, str) else json.dumps(out), stderr=err)


def workflow(path=WORKFLOW):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def steps(job="on"):
    return workflow()["jobs"][job]["steps"]


def text_of(path):
    return path.read_text(encoding="utf-8")


@pytest.fixture
def clock(monkeypatch):
    now = {"t": 0.0}
    monkeypatch.setattr(switch.time, "monotonic", lambda: now["t"])
    monkeypatch.setattr(switch.time, "sleep", lambda seconds: now.__setitem__("t", now["t"] + seconds))
    return now


def test_the_variables_hold_the_addresses_and_the_output_does_not(tmp_path, capsys):
    out = tmp_path / "zone-c.tfvars.json"
    switch.write_variables(out, "8.8.8.8, 1.1.1.1/32\n8.8.8.8", "9.9.9.9")
    assert json.loads(out.read_text()) == {"allowlist": ["1.1.1.1/32", "8.8.8.8/32"], "runner": ["9.9.9.9/32"]}
    switch.write_variables(out, "8.8.8.8", "")
    assert json.loads(out.read_text())["runner"] == []
    assert "." not in capsys.readouterr().out


def test_private_files_never_land_in_the_repository():
    with pytest.raises(switch.SwitchError, match="outside the repository"):
        switch.private_file(ZONE_C / "zone-c.tfvars.json", {})


@pytest.mark.parametrize("value", ["", "0.0.0.0/0", "8.8.8.0/24", "10.0.0.1", "::1", "not-an-address"])
def test_an_unusable_allowlist_is_refused_without_repeating_it(value):
    with pytest.raises(switch.SwitchError) as refusal:
        switch.addresses(value)
    assert not value or value not in str(refusal.value)


def test_terraforms_output_is_shown_without_addresses_and_account_numbers():
    shown = switch.redact('creating rule for ["8.8.8.8/32"] in arn:aws:iam::123456789012:role/x, port 443, 10.50.16.0/20')
    key = "AK" + "IA" + "EXAMPLEEXAM" + "PL7Q2"
    assert switch.redact(f"aws_iam_access_key.x: Refreshing state... [id={key}]") == "aws_iam_access_key.x: Refreshing state... [id=KEY-L7Q2]"
    assert "8.8.8.8" not in shown and "123456789012" not in shown and "10.50.16.0/20" in shown and "443" in shown


@pytest.fixture
def runs(monkeypatch):
    done = []

    def prepare(fail_at=None):
        def terraform(arguments, what):
            done.append(arguments)
            if fail_at == len(done):
                raise switch.SwitchError("failed")

        monkeypatch.setattr(switch, "init", lambda: None)
        monkeypatch.setattr(switch, "terraform", terraform)
        monkeypatch.setattr(switch, "refuse_what_is_charged", lambda plan: None)
        return done

    return prepare


@pytest.mark.parametrize("state,renames", [
    (answer(out="aws_vpc.production\ndata.aws_partition.current\n"), True),
    (answer(out='aws_subnet.production["public-1"]\n'), True),
    (answer(out='module.platform.aws_vpc.this\naws_vpc.security\ntls_private_key.siem\n'), False),
    (answer(code=1, err="No state file was found!\n"), False)])
def test_renames_are_recorded_only_while_old_names_remain(runs, monkeypatch, state, renames):
    done = runs()
    monkeypatch.setattr(switch, "call", lambda command, cwd=None, env=None: state)
    switch.apply("x.json")
    assert ["-refresh-only" in arguments for arguments in done] == ([True] if renames else []) + [False, False, False]
    assert [arguments[0] for arguments in done][-3:] == ["plan", "apply", "apply"]


def test_a_state_that_cannot_be_read_stops_the_build_before_it_starts(runs, monkeypatch):
    done = runs()
    monkeypatch.setattr(switch, "call", lambda command, cwd=None, env=None: answer(code=1, err="timeout"))
    assert switch.main(["apply", "--variables", "x.json"]) == 1 and not done


def test_nothing_is_charged_until_the_free_part_stands(runs, monkeypatch):
    done = runs(fail_at=2)
    monkeypatch.setattr(switch, "old_names_remain", lambda: True)
    assert switch.main(["apply", "--variables", "x.json"]) == 1
    assert len(done) == 2
    assert "-refresh-only" in done[0] and not any(part.startswith("-target=") for part in done[0])
    targets = {part.removeprefix("-target=") for part in done[1] if part.startswith("-target=")}
    paid = {f"{prefix}{kind}.{name}" for folder, prefix in switch.PARTS.items() if (folder / "running.tf").exists() for kind, name in switch.DECLARED.findall(text_of(folder / "running.tf"))}
    assert {"module.platform.aws_vpc.this", "module.platform.aws_s3_bucket.kyc", "module.platform.aws_cloudtrail.this", "module.platform.aws_iam_role.pod", "module.archive.aws_s3_bucket.this", "aws_ssm_parameter.sources"} <= targets
    assert "module.platform.aws_eks_cluster.this" in paid and "aws_instance.siem" not in paid | targets
    assert paid and not paid & targets


@pytest.mark.parametrize("kind,actions,refused", [("aws_eks_cluster", ["create"], True), ("aws_instance", ["delete", "create"], True), ("aws_eks_cluster", ["no-op"], False), ("aws_vpc", ["create"], False),
                                                  ("aws_vpc_endpoint", ["create"], True)])
def test_the_free_part_is_refused_when_its_plan_holds_something_charged(monkeypatch, tmp_path, kind, actions, refused):
    done = []
    monkeypatch.setattr(switch, "HERE", tmp_path)
    monkeypatch.setattr(switch, "free_resources", lambda: ["-target=aws_vpc.x"])
    monkeypatch.setattr(switch, "terraform", lambda arguments, what: done.append(arguments[0]))
    monkeypatch.setattr(switch, "call", lambda command, cwd=None, env=None: answer(out={"resource_changes": [{"address": f"{kind}.x", "type": kind, "change": {"actions": actions}}]}))
    if refused:
        with pytest.raises(switch.SwitchError, match=f"charged by the hour: {kind}.x"):
            switch.build_free_part("x.json")
    else:
        switch.build_free_part("x.json")
    assert done == (["plan"] if refused else ["plan", "apply"])


def test_the_free_endpoint_to_storage_is_not_taken_for_a_charged_one(monkeypatch):
    change = {"address": "x", "type": "aws_vpc_endpoint", "change": {"actions": ["create"], "after": {"vpc_endpoint_type": "Gateway"}}}
    monkeypatch.setattr(switch, "call", lambda command, cwd=None, env=None: answer(out={"resource_changes": [change]}))
    switch.refuse_what_is_charged("plan")


def test_everything_the_switch_off_removes_is_known_as_charged():
    declared = {kind for path in FILES for kind, _ in switch.DECLARED.findall(text_of(path)) if path.name == switch.HOURLY}
    assert {"aws_instance", "aws_eks_cluster", "aws_eks_node_group", "aws_db_instance", "aws_lb", "aws_wafv2_web_acl"} == declared & switch.CHARGED


def test_nothing_charged_by_the_hour_is_declared_outside_the_hourly_file():
    hourly = switch.CHARGED
    for path in FILES:
        if path.name != switch.HOURLY:
            assert not hourly & {kind for kind, _ in switch.DECLARED.findall(text_of(path))}, path.name
            assert '"Interface"' not in text_of(path)


def test_every_firewall_description_uses_only_what_aws_accepts():
    groups = ("aws_security_group", "aws_security_group_rule", "aws_vpc_security_group_ingress_rule", "aws_vpc_security_group_egress_rule")
    accepted = re.compile(r"[a-zA-Z0-9. _\-:/()#,@\[\]+=&;{}!$*]{0,255}")
    found = []
    for path in sorted((HERE / "aws").rglob("*.tf")):
        for block in text_of(path).split('\nresource "')[1:]:
            if block.split('"', 1)[0] in groups:
                found += [(path.name, block.split("\n", 1)[0], text) for text in re.findall(r'\bdescription\s*=\s*"([^"]*)"', block)]
    assert len(found) > 10
    assert [one for one in found if not accepted.fullmatch(one[2])] == []


@pytest.mark.parametrize("found,changed,code", [(None, False, 0), ("CREATING", False, 0), ("ACTIVE", True, 0), ("CLOSED", False, 0), ("STUCK", True, 1), ("SILENT", True, 0)])
def test_closing_access_never_builds_anything_charged_by_the_hour(runs, clock, monkeypatch, tmp_path, found, changed, code):
    done, asked, polls = runs(), [], []
    cluster = {"status": "ACTIVE" if found in ("CLOSED", "STUCK", "SILENT") else found, "resourcesVpcConfig": {"publicAccessCidrs": ["8.8.8.8/32"] if found == "CLOSED" else ["8.8.8.8/32", "9.9.9.9/32"]}}

    def eks(command, cwd=None, env=None):
        assert env == {"ROLE": "build"} and command[1] == "eks" and command[command.index("--name") + 1] == "orvessapay-prod"
        if command[2] == "describe-cluster":
            return answer(254, err="An error occurred (ResourceNotFoundException)") if found is None else answer(out={"cluster": cluster})
        if command[2] == "describe-update":
            polls.append(command[command.index("--update-id") + 1])
            if found == "SILENT" and len(polls) == 2:
                return answer(255, err="Could not connect to the endpoint URL")
            return answer(out={"update": {"status": "Successful" if found != "STUCK" and len(polls) > 3 else "InProgress"}})
        asked.append(json.loads(command[command.index("--resources-vpc-config") + 1]))
        cluster["resourcesVpcConfig"] = asked[-1]
        return answer(out={"update": {"id": "u-1"}})

    monkeypatch.setenv("TF_VAR_production_account_id", "111111111111")
    monkeypatch.setattr(switch, "assume", lambda account, role: {"ROLE": role})
    monkeypatch.setattr(switch, "call", eks)
    variables = tmp_path / "closed.json"
    variables.write_text(json.dumps({"allowlist": ["8.8.8.8/32"], "runner": []}))
    assert switch.main(["lock-down", "--variables", str(variables)]) == code
    targets = {part.removeprefix("-target=") for part in done[0] if part.startswith("-target=")}
    assert len(done) == 1 and targets == {"aws_vpc_security_group_ingress_rule.runner", "module.platform.aws_security_group_rule.balancer", "module.platform.aws_s3_bucket_policy.kyc"}
    assert asked == ([{"publicAccessCidrs": ["8.8.8.8/32"]}] if changed else [])
    assert set(polls) == ({"u-1"} if changed else set()) and (not changed or len(polls) > 3)
    assert f'name      = "{switch.CLUSTER}"' in text_of(ZONE_C / "main.tf")


def test_closing_access_covers_everything_that_names_the_build_machine():
    using = sorted((path.parent.name, path.name) for path in FILES if path.name != "variables.tf" for _ in re.findall(r"= (?:local|var)\.reachable|var\.runner\b", text_of(path)))
    assert using == [("orvessapay", "network.tf"), ("orvessapay", "running.tf"), ("orvessapay", "storage.tf"), ("zone-c", "main.tf"), ("zone-c", "main.tf"), ("zone-c", "monitoring.tf"), ("zone-c", "monitoring.tf")]


def test_access_is_not_closed_with_variables_that_still_name_the_build_machine(runs, tmp_path):
    done = runs()
    variables = tmp_path / "building.json"
    variables.write_text(json.dumps({"allowlist": ["8.8.8.8/32"], "runner": ["9.9.9.9/32"]}))
    assert switch.main(["lock-down", "--variables", str(variables)]) == 1 and not done


def test_the_settings_need_every_image_pinned_by_digest(monkeypatch, tmp_path):
    built = {"database": {"host": "db", "master": "m", "secret_arn": "arn", "range": "10.77.8.0/23"}, "documents": {"documents": "a", "exports": "b"}, "authority": "ca", "gateway_certificate": "c", "gateway_key": "k"}
    monkeypatch.setenv("TF_VAR_production_account_id", "111111111111")
    monkeypatch.setattr(switch, "outputs", lambda: built)
    monkeypatch.setattr(switch, "assume", lambda account, role: {})
    monkeypatch.setattr(switch, "aws", lambda arguments, env=None, region=None: {"SecretString": json.dumps({"password": "hidden-value"})})
    monkeypatch.setattr(switch, "download", lambda url: "bundle")
    images = tmp_path / "images.json"
    pinned = {name: f"ghcr.io/owner/orvessapay@sha256:{'0' * 64}" for name in switch.SERVICES}
    for bad in ({**pinned, "ledger": "ghcr.io/owner/orvessapay:ledger"}, {name: image for name, image in pinned.items() if name != "ledger"}):
        images.write_text(json.dumps(bad))
        with pytest.raises(switch.SwitchError, match="pinned by digest"):
            switch.settings(tmp_path / "settings.json", images)
    images.write_text(json.dumps(pinned))
    switch.settings(tmp_path / "settings.json", images)
    written = json.loads((tmp_path / "settings.json").read_text())
    assert written["images"]["orvessapay-ledger:latest"] == pinned["ledger"] and written["database_password"] == "hidden-value" and written["database_range"] == "10.77.8.0/23"


@pytest.mark.parametrize("lock,at,expected", [
    ({"Who": "runner@other", "Created": "2026-12-22T03:00:00.5Z"}, "2026-12-22T06:04:00+00:00", False),
    ({"Who": "runner@other", "Created": "2026-12-22T03:00:00.5Z"}, "2026-12-22T06:06:00+00:00", True),
    ({"Who": "owner@laptop"}, "2026-12-22T06:06:00+00:00", False)])
def test_a_lock_is_abandoned_only_after_the_longest_build(lock, at, expected):
    assert switch.abandoned(lock, datetime.datetime.fromisoformat(at)) is expected
    assert switch.LOCK_MINUTES > int(workflow()["jobs"]["on"]["timeout-minutes"])


TAG = [{"Key": "lab-switch", "Value": "zone-c"}]


class Cloud:
    def __init__(self, stuck=(), extra_in_security=False, gateway=False, stranger=False, silent=0):
        self.stranger, self.silent, self.vanishing, self.polls = stranger, silent, None, 0
        self.nodegroups, self.clusters, self.databases, self.balancers, self.firewalls = ["group"], ["cluster"], ["database"], ["balancer"], ["firewall"]
        self.production = {"i-node": [*TAG, {"Key": "eks:cluster-name", "Value": "cluster"}], "i-egress": TAG}
        self.security = {"i-elastic": TAG} | ({"i-other": []} if extra_in_security else {})
        self.volumes, self.nat, self.stuck, self.deleted = {"production": ["vol-left"], "security": []}, ["nat"] if gateway else [], set(stuck), []

    def __call__(self, command, cwd=None, env=None):
        action, account = command[2], env["ACCOUNT"]
        self.polls += 1
        if self.polls <= self.silent:
            return answer(255, err="Could not connect to the endpoint URL")
        if self.vanishing == action:
            self.vanishing, self.nodegroups = None, []
            self.production.pop("i-node", None)
            if action == "describe-cluster":
                self.clusters = []
            return answer(254, err="An error occurred (ResourceNotFoundException) when calling the operation")
        if command[command.index("--region") + 1] != switch.REGION:
            assert account == "production" and action.startswith(("list", "describe"))
            return self.abroad(action, command)
        instances = self.production if account == "production" else self.security
        named = command[command.index("--region") - 1]
        if action.startswith(("delete", "terminate", "release")):
            return self.delete(action, command, instances, account)
        replies = {
            "list-clusters": {"clusters": self.clusters}, "list-nodegroups": {"nodegroups": self.nodegroups}, "describe-nodegroup": {"nodegroup": {"status": "ACTIVE"}},
            "describe-cluster": {"cluster": {"status": "ACTIVE"}}, "describe-db-instances": {"DBInstances": [{"DBInstanceIdentifier": name, "DBInstanceStatus": "available"} for name in self.databases]},
            "describe-load-balancers": {"LoadBalancers": [{"LoadBalancerName": name, "LoadBalancerArn": f"arn/{name}"} for name in self.balancers]},
            "describe-nat-gateways": {"NatGateways": [{"NatGatewayId": name} for name in self.nat]}, "describe-vpc-endpoints": {"VpcEndpoints": []},
            "describe-instances": {"Reservations": [{"Instances": [{"InstanceId": name, "State": {"Name": "running"}, "Tags": tags}]} for name, tags in instances.items()]},
            "describe-volumes": {"Volumes": [{"VolumeId": name, "State": "available", "Tags": TAG} for name in self.volumes[account]]}, "describe-addresses": {"Addresses": []},
            "list-web-acls": {"WebACLs": [{"Name": name, "Id": f"id-{name}", "LockToken": "token"} for name in self.firewalls]},
        }
        assert action in replies, (action, named)
        return answer(out=replies[action])

    def abroad(self, action, command):
        instances = [{"Instances": [{"InstanceId": "i-abroad", "State": {"Name": "running"}}]}] if self.stranger and "us-east-1" in command else []
        kinds = {"list-clusters": "clusters", "describe-db-instances": "DBInstances", "describe-load-balancers": "LoadBalancers", "describe-nat-gateways": "NatGateways",
                 "describe-vpc-endpoints": "VpcEndpoints", "describe-volumes": "Volumes", "describe-addresses": "Addresses", "list-web-acls": "WebACLs"}
        return answer(out={"Reservations": instances} if action == "describe-instances" else {kinds[action]: []})

    def delete(self, action, command, instances, account):
        named = command[command.index("--region") - 1]
        name = {"delete-db-instance": "database", "delete-load-balancer": "balancer"}.get(action, named)
        if action == "delete-web-acl":
            name = command[command.index("--name") + 1]
            assert command[command.index("--lock-token") + 1] == "token" and command[command.index("--id") + 1] == f"id-{name}"
        self.deleted.append((account, name))
        if name in self.stuck:
            return answer(1, err="An error occurred (InvalidState): try again")
        if action == "delete-web-acl" and self.balancers:
            return answer(1, err="An error occurred (WAFAssociatedItemException) when calling the DeleteWebACL operation")
        if action == "delete-cluster" and self.nodegroups:
            return answer(1, err="ResourceInUseException")
        if action == "delete-nodegroup":
            self.nodegroups = []
            self.production.pop("i-node", None)
        for held in (self.clusters, self.databases, self.balancers, self.firewalls, self.volumes[account]):
            if name in held:
                held.remove(name)
        instances.pop(name, None)
        return answer()


def switch_off(monkeypatch, cloud):
    for name in ("production", "security"):
        monkeypatch.setenv(f"TF_VAR_{name}_account_id", name)
    monkeypatch.setattr(switch, "assume", lambda account, role: {"ACCOUNT": account, "ROLE": role})
    monkeypatch.setattr(switch, "call", cloud)
    return switch.main(["off"])


def test_off_empties_both_accounts_in_an_order_aws_accepts(monkeypatch, clock, capsys):
    cloud = Cloud()
    assert switch_off(monkeypatch, cloud) == 0
    assert not (cloud.clusters or cloud.nodegroups or cloud.databases or cloud.balancers or cloud.firewalls or cloud.production or cloud.security or cloud.volumes["production"])
    order = [name for _, name in cloud.deleted]
    assert order.index("group") < order.index("cluster") and order.count("cluster") == 1
    assert order.index("balancer") < order.index("firewall") and order.count("firewall") == 1
    assert "i-node" not in order
    assert "Zone C is off." in capsys.readouterr().out


@pytest.mark.parametrize("call_that_misses", ["list-nodegroups", "describe-nodegroup", "describe-cluster"])
def test_off_goes_on_when_something_disappears_while_it_is_looked_at(monkeypatch, clock, call_that_misses):
    cloud = Cloud()
    cloud.vanishing = call_that_misses
    assert switch_off(monkeypatch, cloud) == 0
    assert cloud.vanishing is None and not (cloud.clusters or cloud.databases or cloud.balancers or cloud.production or cloud.security)


def test_off_asks_again_when_aws_does_not_answer_for_a_while(monkeypatch, clock, capsys):
    cloud = Cloud(silent=7)
    assert switch_off(monkeypatch, cloud) == 0
    assert not cloud.clusters and capsys.readouterr().out.count("asking again") == 7


def test_off_signs_in_again_when_aws_refuses_at_first(monkeypatch, clock):
    cloud, refused = Cloud(), []

    def assume(account, role):
        if len(refused) < 3:
            refused.append(account)
            raise switch.SwitchError("ServiceUnavailable")
        return {"ACCOUNT": account, "ROLE": role}

    for name in ("production", "security"):
        monkeypatch.setenv(f"TF_VAR_{name}_account_id", name)
    monkeypatch.setattr(switch, "assume", assume)
    monkeypatch.setattr(switch, "call", cloud)
    assert switch.main(["off"]) == 0 and len(refused) == 3 and not cloud.clusters


def test_the_collector_does_not_read_the_cluster_logs_of_earlier_sessions():
    inputs = yaml.safe_load(text_of(REPOSITORY / "lab" / "monitoring" / "collector.yaml"))["inputs"]
    assert next(item for item in inputs if item["id"] == "cluster")["streams"][0]["start_position"] == "end"


def test_off_says_when_production_is_charged_in_another_region(monkeypatch, clock, capsys):
    cloud = Cloud(stranger=True)
    assert switch_off(monkeypatch, cloud) == 1
    assert not cloud.clusters and "server i-abroad in us-east-1" in capsys.readouterr().err
    allowed = re.search(r'variable "allowed_regions" \{[^}]*default\s+= \[([^\]]+)\]', text_of(HERE / "aws" / "organization" / "variables.tf"))[1]
    assert set(re.findall(r'"([\w-]+)"', allowed)) == {switch.REGION, *switch.OTHER_REGIONS}


def test_off_leaves_other_tools_in_the_security_account_alone(monkeypatch, clock):
    cloud = Cloud(extra_in_security=True)
    assert switch_off(monkeypatch, cloud) == 0
    assert list(cloud.security) == ["i-other"] and ("security", "i-other") not in cloud.deleted


def test_off_asks_again_and_then_fails_loudly_when_something_stays(monkeypatch, clock, capsys):
    cloud = Cloud(stuck={"database"})
    assert switch_off(monkeypatch, cloud) == 1
    assert sum(name == "database" for _, name in cloud.deleted) > 5
    shown = capsys.readouterr()
    assert "still there: database database" in shown.err and "Zone C is off." not in shown.out


def test_off_names_what_it_has_no_rule_for_after_removing_the_rest(monkeypatch, clock, capsys):
    cloud = Cloud(gateway=True)
    assert switch_off(monkeypatch, cloud) == 1
    assert not cloud.clusters and "NAT gateway nat" in capsys.readouterr().err


def test_off_fails_when_aws_cannot_be_asked(monkeypatch, clock):
    assert switch_off(monkeypatch, lambda command, cwd=None, env=None: answer(1, err="AccessDenied")) == 1


def test_off_uses_the_off_role_only(monkeypatch, clock):
    used = []
    monkeypatch.setattr(switch, "remaining", lambda production, security: used.extend([production["ROLE"], security["ROLE"]]) or [])
    assert switch_off(monkeypatch, Cloud()) == 0 and used == ["off", "off"]


def test_the_off_role_can_delete_only_what_carries_the_tag():
    role = text_of(HERE / "aws" / "modules" / "zone-roles" / "main.tf")
    policy = role[role.index('data "aws_iam_policy_document" "off"'):role.index('resource "aws_iam_role_policy" "off"')]
    cut = policy.rindex('dynamic "statement"', 0, policy.index('for_each = var.deletes_secrets'))
    secrets, policy = policy[cut:], policy[:cut]
    assert secrets.count("for_each = var.deletes_secrets ? [1] : []") == 2 and re.findall(r'"(secretsmanager:\w+)"', secrets) == ["secretsmanager:ListSecrets", "secretsmanager:DeleteSecret"]
    assert 'variable = "aws:ResourceTag/lab-switch"' in secrets[secrets.index("secretsmanager:DeleteSecret"):] and "values   = [var.zone]" in secrets
    seeing, deleting = policy.split('sid = "DeleteWhatTheZoneIsChargedForByTheHour"')
    deleting, keys = deleting.split('dynamic "statement"')
    assert re.findall(r'"(iam:\w+)"', policy) == ["iam:DeleteAccessKey", "iam:ListAccessKeys"] and "${local.iam}:user/${statement.value}" in keys and "var.session_user" in keys
    assert all(re.search(r":(Describe|List)", action) for action in re.findall(r'"(\w+:\w+)"', seeing))
    assert all(re.search(r":(Delete|Release|Terminate)", action) for action in re.findall(r'"(\w+:[A-Z]\w+)"', deleting) if not action.startswith("aws:"))
    assert 'variable = "aws:ResourceTag/lab-switch"' in deleting and "values   = [var.zone]" in deleting
    used = set(re.findall(r'"(delete-[\w-]+|terminate-[\w-]+|release-[\w-]+)"', text_of(ZONE_C / "switch.py")))
    allowed = {re.sub(r"(?<!^)([A-Z])", r"-\1", action.partition(":")[2]).lower().replace("d-b-", "db-").replace("a-c-l", "acl") for action in re.findall(r'"(\w+:[A-Z]\w+)"', deleting)}
    assert used == allowed


def firewall_as_aws_reports_it():
    managed = lambda name, priority, group, overrides=(): {"Name": name, "Priority": priority, "OverrideAction": {"None": {}},
        "Statement": {"ManagedRuleGroupStatement": {"VendorName": "AWS", "Name": group, **({"RuleActionOverrides": [{"Name": rule, "ActionToUse": {"Count": {}}} for rule in overrides]} if overrides else {})}}}
    own = {"Name": "large-bodies-outside-document-uploads", "Priority": 15, "Action": {"Block": {}}, "Statement": {"AndStatement": {"Statements": [
        {"LabelMatchStatement": {"Scope": "LABEL", "Key": "awswaf:managed:aws:core-rule-set:SizeRestrictions_Body"}},
        {"NotStatement": {"Statement": {"ByteMatchStatement": {"SearchString": "/v1/kyc/documents", "FieldToMatch": {"UriPath": {}}, "PositionalConstraint": "EXACTLY"}}}}]}}}
    return {"ARN": "arn:aws:wafv2:ap-southeast-5:111111111111:regional/webacl/orvessapay-prod/id", "Rules": [
        managed("common", 10, "AWSManagedRulesCommonRuleSet", ["SizeRestrictions_BODY"]), own,
        managed("known-bad-inputs", 20, "AWSManagedRulesKnownBadInputsRuleSet"), managed("sql-injection", 30, "AWSManagedRulesSQLiRuleSet")]}


@pytest.mark.parametrize("change,passes", [(None, True), ("own rule counts", False), ("rate rule", False), ("no sql rules", False)])
def test_the_live_check_of_the_firewall_reads_every_kind_of_rule(monkeypatch, change, passes):
    reported = firewall_as_aws_reports_it()
    if change == "own rule counts":
        reported["Rules"][1]["Action"] = {"Count": {}}
    elif change == "rate rule":
        reported["Rules"].append({"Name": "rate", "Priority": 40, "Action": {"Block": {}}, "Statement": {"RateBasedStatement": {"Limit": 100}}})
    elif change == "no sql rules":
        reported["Rules"].pop()
    shared = type(sys)("shared")
    shared.BUILT, shared.PRODUCTION, shared.SECURITY = {"cluster_name": "orvessapay-prod", "firewall": {"arn": reported["ARN"]}}, "production", "security"
    shared.aws = lambda account, *arguments: {"LoadBalancers": [{"LoadBalancerArn": "arn/balancer"}]} if arguments[0] == "elbv2" else {"WebACL": reported}
    for name in ("anonymous", "bucket", "gateway", "multipart", "pdf", "png"):
        setattr(shared, name, None)
    monkeypatch.setitem(sys.modules, "shared", shared)
    spec = importlib.util.spec_from_file_location("zone_c_live_open", ZONE_C / "live" / "check_open.py")
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    if passes:
        live.test_the_firewall_in_front_of_the_load_balancer_has_the_managed_rules_and_no_rate_limit()
    else:
        with pytest.raises(AssertionError):
            live.test_the_firewall_in_front_of_the_load_balancer_has_the_managed_rules_and_no_rate_limit()


def test_the_off_role_may_ask_everything_the_switch_off_asks():
    source = text_of(ZONE_C / "switch.py")
    asked = set()
    for function in ("servers", "platform"):
        body = source[source.index(f"def {function}("):source.index("\ndef ", source.index(f"def {function}(") + 1)]
        asked |= set(re.findall(r'(?:aws|unless_gone)\(\["([\w-]+)", "((?:describe|list)-[\w-]+)"', body))
    names = {"elbv2": "elasticloadbalancing"}
    words = {"db": "DB", "acls": "ACLs"}
    wanted = {f"{names.get(service, service)}:" + "".join(words.get(word, word.capitalize()) for word in command.split("-")) for service, command in asked}
    role = text_of(HERE / "aws" / "modules" / "zone-roles" / "main.tf")
    seeing = role[role.index('sid = "SeeWhatIsRunning"'):role.index('sid = "DeleteWhatTheZoneIsChargedForByTheHour"')]
    assert len(asked) >= 10 and wanted <= set(re.findall(r'"(\w+:\w+)"', seeing)), wanted - set(re.findall(r'"(\w+:\w+)"', seeing))


def test_the_build_role_manages_only_the_zones_own_identities():
    role = text_of(HERE / "aws" / "modules" / "zone-roles" / "main.tf")
    build = role[role.index('data "aws_iam_policy_document" "build"'):role.index('resource "aws_iam_role_policy" "build"')]
    managed = build[build.index("for_each = var.manages_identities ? [var.resource_prefix] : []"):build.index('sid       = "LetServicesCreateTheirRoles"')]
    assert 'sid     = "ManageTheZonesOwnIdentities"' in managed and managed.count("${statement.value}-*") == 3 and "local.users" in managed
    assert all("${statement.value}-*" in line for line in managed.splitlines() if "local.iam" in line)
    users = re.search(r"users = (.+)", role)[1]
    assert users == 'concat(var.session_user == null ? [] : ["${local.iam}:user/${var.resource_prefix}-*"], var.user_path == null ? [] : ["${local.iam}:user${var.user_path}*"])'
    assert 'can(regex("^/[a-z]+/$", var.user_path))' in text_of(HERE / "aws" / "modules" / "zone-roles" / "variables.tf")
    assert "AdministratorAccess" not in role and "PowerUserAccess" in role
    prefixes = re.findall(r'resource_prefix\s+= "([\w-]+)"', text_of(HERE / "aws" / "zone-c-identity" / "main.tf"))
    assert prefixes == ["orvessapay", "orvessa-monitoring", "orvessapay", "orvessa-staging", "sandbox", "orvessa-sandbox"] and not any(prefix.startswith("lab") for prefix in prefixes)
    names = [name for path in FILES for name in re.findall(r'resource "aws_iam_(?:role|instance_profile)" "\w+" \{\n(?:.*\n)*?\s+name\s+= "([^"]+)"', text_of(path))]
    assert len(names) == 4 and all(name.startswith(("orvessapay-", "orvessa-monitoring-")) for name in names)


def test_the_plan_role_cannot_read_the_state_that_holds_the_certificate_key():
    bootstrap = text_of(HERE / "aws" / "bootstrap" / "main.tf")
    states = json.loads(re.search(r"zone_c_states = (\[.+\])", bootstrap)[1])
    assert "local.zone_c_states)" in re.search(r"sealed_states = .+", bootstrap)[0]
    assert f'key = "{switch.STATE}"' in text_of(ZONE_C / "versions.tf")
    staging, sandbox = (re.search(r'key = "([^"]+)"', text_of(HERE / "aws" / name / "versions.tf"))[1] for name in ("zone-c-staging", "zone-c-sandbox"))
    assert states == [switch.STATE, staging, sandbox] and len(set(states)) == 3


def test_staging_differs_from_production_only_in_its_settings():
    production, staging = (text_of(HERE / "aws" / name / "main.tf") for name in ("zone-c", "zone-c-staging"))
    blocks = [text[text.index('module "archive"'):] for text in (production, staging)]
    assert blocks[0].replace("production_account_id", "staging_account_id").replace("10.50.0.0", "10.51.0.0").replace("count = 2", "count = 1").replace("  firewall           = true\n", "") == blocks[1]
    assert not switch.DECLARED.findall(staging)


def test_the_build_waits_for_every_log_source_the_platform_collects():
    collected = set(re.findall(r"dataset: ([\w.]+)", text_of(REPOSITORY / "lab" / "monitoring" / "collector.yaml") + text_of(REPOSITORY / "lab" / "applications" / "orvessapay" / "kubernetes" / "monitoring" / "agent.yaml")))
    command = next(step["run"] for step in steps() if "lab/monitoring/check.py" in step.get("run", ""))
    assert collected == set(re.findall(r"(?:aws|kubernetes)\.\w+", command)) and len(collected) == 6


def test_only_logs_of_this_session_count_as_arrived():
    building = next(step["run"] for step in steps() if step.get("name") == "Build Zone C")
    waiting = next(step["run"] for step in steps() if "lab/monitoring/check.py" in step.get("run", ""))
    assert building.index("ZONE_C_BUILT_FROM=") < building.index("switch.py apply") and '--since "$ZONE_C_BUILT_FROM"' in waiting
    check = text_of(REPOSITORY / "lab" / "monitoring" / "check.py")
    assert "match_all" not in check and '"range": {"@timestamp": {"gte": moment}}' in check
    assert "args.minutes" in check[:check.index("for dataset in args.datasets")]


def test_the_load_balancer_has_served_requests_before_its_log_is_awaited():
    commands = [step.get("run", "") for step in steps()]
    serving = next(number for number, command in enumerate(commands) if "live/check_open.py" in command)
    waiting = next(number for number, command in enumerate(commands) if "aws.elb_logs" in command)
    assert serving < waiting and "gateway(" in (HERE / "aws" / "zone-c" / "live" / "check_open.py").read_text(encoding="utf-8")


def test_the_file_aws_writes_to_try_the_bucket_is_not_collected_as_a_load_balancer_log():
    inputs = yaml.safe_load(text_of(REPOSITORY / "lab" / "monitoring" / "collector.yaml"))["inputs"]
    selectors = next(item for item in inputs if item["id"] == "balancer")["streams"][0]["file_selectors"]
    collected = lambda key: any(re.search(selector["regex"], key) for selector in selectors)
    assert collected("balancer/AWSLogs/123456789012/elasticloadbalancing/ap-southeast-5/2026/12/22/123456789012_elasticloadbalancing_ap-southeast-5_app.log.gz")
    assert not collected("balancer/AWSLogs/123456789012/ELBAccessLogTestFile")


def test_a_build_and_a_switch_off_use_different_identities():
    on, off = workflow()["jobs"], workflow(OFF_WORKFLOW)["jobs"]
    assert on["on"]["environment"] == "zone-c-apply" and "approval" in on["on"]["needs"] and off["off"]["environment"] == "aws-off"
    assert "AWS_ZONE_C_OFF_ROLE_ARN" in json.dumps(off) and "AWS_ZONE_C_ROLE_ARN" not in json.dumps(off)
    variables = text_of(HERE / "aws" / "bootstrap" / "variables.tf")
    assert re.search(r'variable "zone_c_environment" \{[^}]*default\s+= "zone-c-apply"', variables) and re.search(r'variable "zone_c_off_environment" \{[^}]*default\s+= "aws-off"', variables)


def test_a_zone_c_job_cannot_take_the_administrator_role_of_the_management_account():
    variables = text_of(HERE / "aws" / "bootstrap" / "variables.tf")
    administrator = re.search(r'variable "apply_environment" \{[^}]*default\s+= "([\w-]+)"', variables)[1]
    used = {job.get("environment") for path in (WORKFLOW, OFF_WORKFLOW, SESSION_WORKFLOW) for job in workflow(path)["jobs"].values()}
    assert administrator == "aws-apply" and administrator not in used and "var.zone_c_environment != var.apply_environment" in variables


def test_only_the_owner_changes_the_labs_own_roles():
    guardrails = text_of(HERE / "aws" / "organization" / "main.tf")
    statement = guardrails[guardrails.index('sid    = "DenyChangesToLabRoles"'):guardrails.index('sid    = "DenyLongTermCommitments"')]
    assert 'effect = "Deny"' in statement and '"arn:aws:iam::*:role/lab-*"' in statement
    assert {"iam:AttachRolePolicy", "iam:DeleteRole", "iam:DeleteRolePolicy", "iam:DetachRolePolicy", "iam:PutRolePolicy", "iam:UpdateAssumeRolePolicy"} <= set(re.findall(r'"(iam:\w+)"', statement))
    assert 'test     = "ArnNotLike"' in statement and statement.rstrip().count("OrganizationAccountAccessRole") == 2


def test_the_workflow_never_prints_the_draw():
    commands = "\n".join(step.get("run", "") for step in steps())
    assert not re.search(r"^\s*terraform ", commands, re.MULTILINE)
    for line in commands.splitlines():
        if "selection" in line or "tfvars" in line or "settings.json" in line:
            assert not re.search(r"\b(cat|jq|tee|echo|head|less)\b", line), line
    assert "upload-artifact" not in text_of(WORKFLOW) and not re.search(r"SC-\d", text_of(WORKFLOW))
    assert commands.index("::add-mask::$address") < commands.index("switch.py variables")


def test_the_live_tests_do_not_look_at_what_the_draw_decided():
    for path in (ZONE_C / "live").glob("*.py"):
        assert "SC-33" not in text_of(path) and "sc33" not in text_of(path).lower() and "clusterrolebinding" not in text_of(path).lower()


def test_the_build_machine_loses_its_access_even_after_a_failure():
    names = [step.get("name") for step in steps()]
    closing = steps()[names.index("Take the runner's access away")]
    assert closing["if"] == "always()" and "switch.py lock-down" in closing["run"]
    signing_in = steps()[names.index("Take the runner's access away") - 1]
    assert signing_in["if"] == "always()" and signing_in["uses"].startswith("aws-actions/configure-aws-credentials@")
    assert names.index("Take the runner's access away") < names.index("An address outside the allowlist is refused")
    assert steps()[names.index("Remove the private files")]["if"] == "always()"


def test_zone_c_goes_off_every_night_whatever_waits_for_approval():
    on, off = workflow(), workflow(OFF_WORKFLOW)
    assert len(off["on"]["schedule"]) == 2 and off["on"]["workflow_call"]["inputs"]["session_of"]["default"] == ""
    assert off["concurrency"]["group"] != on["concurrency"]["group"]
    names = [step.get("name") for step in off["jobs"]["off"]["steps"]]
    assert "switch.py wait off" in off["jobs"]["off"]["steps"][names.index(switch.WAITING_STEP)]["run"]


def test_every_session_ends_by_itself():
    session = workflow(SESSION_WORKFLOW)
    assert session["on"]["workflow_run"] == {"workflows": [workflow()["name"]], "types": ["completed"]}
    assert session["jobs"]["time-is-up"]["environment"] == "zone-c-session" and "conclusion == 'success'" in session["jobs"]["time-is-up"]["if"]
    assert session["jobs"]["off"]["uses"] == "./.github/workflows/zone-c-off.yml" and session["jobs"]["off"]["with"] == {"session_of": "${{ github.event.workflow_run.id }}"}
    assert "|| github.run_id }}" in session["concurrency"]["group"]


def test_a_failed_or_cancelled_build_is_switched_off():
    job, asking = workflow()["jobs"]["off"], workflow()["jobs"]["started"]
    assert job["uses"] == "./.github/workflows/zone-c-off.yml" and job["needs"] == "started" and "always()" in job["if"]
    assert asking["needs"] == "on" and all(word in asking["if"] for word in ("always()", "failure", "cancelled"))
    assert "needs.started.result != 'skipped'" in job["if"] and "needs.started.outputs.on != 'false'" in job["if"]


def test_the_zone_runs_the_images_the_application_workflow_signs():
    published = {item["service"] for item in workflow(APPLICATION_WORKFLOW)["jobs"]["publish"]["strategy"]["matrix"]["include"]}
    pinned = next(step["run"] for step in steps() if "attestation verify" in step.get("run", ""))
    assert published == set(switch.SERVICES) == set(re.search(r"for service in (.*); do", pinned)[1].split())
    assert "orvessapay.yml" in pinned and "--source-ref refs/heads/main" in pinned


def test_the_local_cluster_and_the_zone_run_the_same_kubernetes():
    cluster = yaml.safe_load(text_of(REPOSITORY / "lab" / "applications" / "orvessapay" / "kubernetes" / "kind" / "cluster.yaml"))
    version = re.search(r'variable "kubernetes_version" \{[^}]*default\s+= "([\d.]+)"', text_of(ZONE_C / "variables.tf"))[1]
    assert re.search(r"node:v([\d.]+)@sha256", cluster["nodes"][0]["image"])[1].startswith(version + ".")
    assert cluster["networking"]["serviceSubnet"] in text_of(PLATFORM / "running.tf")


def later_runs(*items):
    return lambda command, cwd=None, env=None: answer(out={"workflow_runs": [{"id": run, "status": status, "conclusion": conclusion} for run, status, conclusion in items]})


@pytest.mark.parametrize("items,kept", [
    ([(9, "completed", "success")], False), ([(11, "completed", "success")], True), ([(11, "waiting", None)], False), ([(11, "completed", "failure")], False),
    ([(12, "waiting", None), (11, "completed", "success")], True)])
def test_a_session_ends_unless_a_later_switch_on_built_the_zone_again(monkeypatch, clock, tmp_path, items, kept):
    removed, summary = [], tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/name")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(switch, "call", later_runs(*items))
    monkeypatch.setattr(switch, "switch_off", lambda: removed.append(True))
    assert switch.main(["off", "--session-of", "10"]) == 0
    assert bool(removed) != kept and ("nothing was removed" in summary.read_text(encoding="utf-8")) == kept


@pytest.mark.parametrize("status,waits", [("waiting", False), ("queued", False), ("in_progress", True)])
def test_off_waits_only_for_a_build_that_is_running(monkeypatch, clock, status, waits):
    def github(command, cwd=None, env=None):
        if "/jobs" in command[2]:
            return answer(out={"jobs": [{"name": "on", "status": status, "steps": []}]})
        return answer(out={"workflow_runs": [{"id": 1, "status": "in_progress"}]})

    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/name")
    monkeypatch.setattr(switch, "call", github)
    assert switch.main(["wait", "off"]) == 0 and (clock["t"] > 0) == waits


def test_the_shared_modules_know_nothing_of_one_environment():
    for folder in ("orvessapay", "log-archive"):
        for path in (HERE / "aws" / "modules" / folder).glob("*.tf*"):
            found = re.search(r"\b10\.\d+\.\d+\.\d+/\d+|\bprod(uction)?\b|\bstaging\b|zone-c", text_of(path).replace('service_ipv4_cidr = "10.96.0.0/16"', ""))
            assert not found, f"{path.name}: {found[0]}"


def test_the_assistants_live_tests_ask_only_the_model_in_staging_from_an_environment_of_their_own():
    bootstrap = text_of(HERE / "aws" / "bootstrap" / "main.tf")
    role = bootstrap[bootstrap.index("    assistant = {"):]
    role = role[:role.index("}")]
    assert 'zones       = ["zone-c-staging"]' in role and "var.assistant_environment" in role
    assert "for zone in each.value.zones" in bootstrap and 'default     = "assistant-live"' in text_of(HERE / "aws" / "bootstrap" / "variables.tf")
    identity = text_of(HERE / "aws" / "zone-c-identity" / "main.tf")
    policy = identity[identity.index('data "aws_iam_policy_document" "assistant_model"'):]
    policy = policy[:policy.index("\n}\n")]
    assert policy.count("statement {") == 1 and 'actions   = ["bedrock:InvokeModel"]' in policy and policy.rstrip().endswith('foundation-model/anthropic.claude-sonnet-5"]\n  }')
    trust = identity[identity.index('data "aws_iam_policy_document" "assistant_trust"'):]
    trust = trust[:trust.index("\n}\n")]
    assert 'actions = ["sts:AssumeRole"]' in trust and "data.aws_iam_role.assistant_tests.arn" in trust
    live = workflow(WORKFLOW.with_name("support-assistant-live.yml"))
    job = live["jobs"]["live"]
    assert list(live["on"]) == ["workflow_dispatch"] and job["environment"] == "assistant-live" and job["if"] == "github.ref == 'refs/heads/main'"
    assert "role/lab-zone-c-staging-assistant" in json.dumps(job["steps"]) and 'ASSISTANT_BUDGET_USD: "0.50"' in text_of(REPOSITORY / "lab" / "applications" / "orvessapay" / "tests" / "model-live.yaml")


@pytest.mark.parametrize("held_right", [True, False])
def test_the_released_app_is_checked_against_what_the_bucket_holds(monkeypatch, tmp_path, held_right):
    apk = tmp_path / "app-release.apk"
    apk.write_bytes(b"signed app")
    calls = []

    def aws(arguments, env=None, region=None):
        calls.append(arguments)
        if arguments[1] == "head-object":
            digest = hashlib.sha256(b"signed app" if held_right else b"other").digest()
            return {"ChecksumSHA256": base64.b64encode(digest).decode(), "VersionId": "v1"}
        return {}

    monkeypatch.setenv("TF_VAR_production_account_id", "111111111111")
    monkeypatch.setattr(switch, "outputs", lambda: {"releases": "orvessapay-app-releases-x"})
    monkeypatch.setattr(switch, "assume", lambda account, role: {"ROLE": role})
    monkeypatch.setattr(switch, "aws", aws)
    assert switch.main(["release", str(apk)]) == (0 if held_right else 1)
    put = calls[0]
    assert put[:2] == ["s3api", "put-object"] and put[put.index("--bucket") + 1] == "orvessapay-app-releases-x"
    assert put[put.index("--key") + 1] == switch.RELEASED_APP and put[put.index("--checksum-algorithm") + 1] == "SHA256"


def test_the_switch_on_ships_the_app_the_draw_decides_without_saying_which():
    names = [step.get("name") for step in steps()]
    warming = steps()[names.index("Build the Android build environment and compile the app before anything is charged")]
    starting = steps()[names.index("Start OrvessaPay on the cluster")]["run"].splitlines()
    shipping = steps()[names.index("Build the Android app this zone ships, sign it and put it in the release bucket")]
    assert steps()[names.index("Build the Android build environment and compile the app before anything is charged") - 1]["uses"].startswith("gradle/actions/wrapper-validation@")
    assert names.index("Build the Android build environment and compile the app before anything is charged") < names.index("Build Zone C")
    assert names.index("Start OrvessaPay on the cluster") < names.index("Build the Android app this zone ships, sign it and put it in the release bucket") < names.index("Remove the private files")
    settings = next(i for i, line in enumerate(starting) if "release-settings" in line)
    assert next(i for i, line in enumerate(starting) if " up --variants" in line) < settings < next(i for i, line in enumerate(starting) if line.strip().startswith("rm -f") and "selection.json" in line)
    assert '-Porvessa.lookupKey="$(openssl rand -hex 32)"' in warming["run"] and "--no-build-cache" in shipping["run"]
    assert "-Porvessa.lookupKey" not in shipping["run"] and "switch.py signing-key" in shipping["run"] and "switch.py release" in shipping["run"]
    for run in (warming["run"], shipping["run"]):
        assert "orvessapay-android-build" in run and "AWS_" not in run and "ACTIONS_ID_TOKEN" not in run and "--env-file" not in run
    assert shipping["run"].index('rm -rf "$RUNNER_TEMP/gradle/gradle.properties" "$RUNNER_TEMP/signing"') < shipping["run"].index("switch.py release")
    cleaning = steps()[names.index("Remove the private files")]
    assert cleaning["if"] == "always()" and "gradle.properties" in cleaning["run"] and '"$RUNNER_TEMP/signing"' in cleaning["run"]
    assert not any(step.get("uses", "").startswith(("actions/cache@", "actions/upload-artifact@")) for step in steps())


def test_a_missing_app_is_reported_without_touching_the_bucket(monkeypatch, tmp_path):
    monkeypatch.setattr(switch, "aws", lambda *arguments, **kwargs: pytest.fail("the bucket was asked"))
    assert switch.main(["release", str(tmp_path / "app-release.apk")]) == 1


@pytest.mark.parametrize("kept", [True, False])
def test_every_release_is_signed_with_one_key_made_once_and_kept(monkeypatch, tmp_path, kept):
    stored = {"keystore": base64.b64encode(b"keystore bytes").decode(), "password": "kept-password"}
    calls = []

    def aws(arguments, env=None, region=None):
        calls.append(arguments)
        if arguments[1] == "get-parameter":
            if kept:
                return {"Parameter": {"Value": json.dumps(stored)}}
            raise switch.Gone("ParameterNotFound")
        if arguments[1] == "put-parameter":
            value = Path(arguments[arguments.index("--value") + 1].removeprefix("file://"))
            calls.append(json.loads(value.read_text()))
        return {}

    def keytool(command, cwd=None, env=None):
        Path(command[command.index("-keystore") + 1]).write_bytes(b"new keystore")
        assert "-storepass:env" in command and env["SIGNING_PASSWORD"] not in command
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setenv("TF_VAR_production_account_id", "111111111111")
    monkeypatch.setattr(switch, "assume", lambda account, role: {"ROLE": role})
    monkeypatch.setattr(switch, "aws", aws)
    monkeypatch.setattr(switch, "call", keytool)
    folder = tmp_path / "signing"
    assert switch.main(["signing-key", "--out", str(folder)]) == 0
    written = (folder / "release.keystore").read_bytes()
    if kept:
        assert written == b"keystore bytes" and (folder / "password").read_text() == "kept-password"
        assert [c[1] for c in calls] == ["get-parameter"]
    else:
        put = next(c for c in calls if isinstance(c, list) and c[1] == "put-parameter")
        assert written == b"new keystore" and "--no-overwrite" in put and put[put.index("--type") + 1] == "SecureString"
        assert calls[-1]["password"] == (folder / "password").read_text() and not (folder / "parameter.json").exists()
    assert sorted(path.name for path in folder.iterdir()) == ["password", "release.keystore"]
    if os.name == "posix":
        assert all(path.stat().st_mode & 0o777 == 0o600 for path in folder.iterdir())
