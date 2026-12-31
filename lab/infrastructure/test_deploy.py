import json
import os
import re
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import deploy

FAKE_TOOL = r'''
import json
import os
import sys
from pathlib import Path

name = Path(sys.argv[0]).name
args = sys.argv[1:]
log = Path(os.environ["FAKE_LOG"])
override = Path.cwd() / "first_run_override.tf"
with log.open("a") as handle:
    handle.write(json.dumps({"tool": name, "args": args, "cwd": str(Path.cwd()), "override": override.exists()}) + "\n")

if name == "terraform":
    if args[:2] == ["version", "-json"]:
        print(json.dumps({"terraform_version": os.environ.get("FAKE_TF_VERSION", "1.17.3")}))
    elif args[:3] == ["output", "-json", "contractor_ids"]:
        print(json.dumps({"owner": "guest-owner", "reader": "guest-reader"}))
    elif args[:3] == ["output", "-raw", "backend_config"]:
        sys.stdout.write('bucket       = "orvessa-lab-tfstate-111122223333"\nregion       = "ap-southeast-5"\nencrypt      = true\nkms_key_id   = "arn:aws:kms:ap-southeast-5:111122223333:key/abc"\nuse_lockfile = true\n')
    sys.exit(int(os.environ.get("FAKE_TF_EXIT", "0")) if args and args[0] == "apply" else 0)

if name == "aws":
    if args[:2] == ["sts", "get-caller-identity"]:
        arn = os.environ.get("FAKE_ARN", "arn:aws:iam::111122223333:user/lab-admin")
        print(json.dumps({"Account": "111122223333", "Arn": arn, "UserId": "AIDAEXAMPLE"}))
    elif args[:2] == ["account", "get-region-opt-status"]:
        state = Path(os.environ["FAKE_REGION_FILE"])
        print(state.read_text().strip())
    elif args[:2] == ["account", "enable-region"]:
        Path(os.environ["FAKE_REGION_FILE"]).write_text("ENABLED")
    elif args[:2] == ["s3api", "head-bucket"]:
        sys.exit(0 if os.environ.get("FAKE_BUCKET_EXISTS") == "1" else 254)
    elif args[:2] == ["kms", "describe-key"]:
        print("arn:aws:kms:ap-southeast-5:111122223333:key/recovered")
    sys.exit(0)

if name == "az":
    if args[:3] == ["rest", "--method", "get"] and "graph.microsoft.com" in args[4]:
        print(os.environ.get("FAKE_GUESTS_ENABLED", "false"))
        sys.exit(0)
    print(json.dumps({"id": "00000000-0000-0000-0000-000000000000", "name": "lab", "tenantId": "tenant"}))
    sys.exit(0)
'''


@pytest.fixture
def lab(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("terraform", "aws", "az"):
        path = bin_dir / tool
        path.write_text(f"#!{sys.executable}\n{FAKE_TOOL}")
        path.chmod(path.stat().st_mode | stat.S_IEXEC)

    stacks = {}
    for key in deploy.STACKS:
        stack = tmp_path / "stacks" / key
        stack.mkdir(parents=True)
        stacks[key] = stack

    region_file = tmp_path / "region"
    region_file.write_text("ENABLED_BY_DEFAULT")
    log = tmp_path / "calls.jsonl"

    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LOG", str(log))
    monkeypatch.setenv("FAKE_REGION_FILE", str(region_file))
    monkeypatch.setattr(deploy, "STACKS", stacks)
    monkeypatch.setattr(deploy, "BACKEND", tmp_path / "backend.hcl")
    monkeypatch.setattr(deploy.time, "sleep", lambda seconds: None)
    monkeypatch.setenv("TF_PLUGIN_CACHE_DIR", str(tmp_path / "plugin-cache"))

    def calls(tool=None):
        if not log.exists():
            return []
        entries = [json.loads(line) for line in log.read_text().splitlines()]
        return [entry for entry in entries if tool is None or entry["tool"] == tool]

    return {"stacks": stacks, "calls": calls, "region": region_file, "tmp": tmp_path}


def terraform_commands(lab):
    return [entry["args"] for entry in lab["calls"]("terraform") if entry["args"][:1] != ["version"]]


def test_first_bootstrap_runs_locally_then_migrates_state(lab):
    assert deploy.main(["aws-bootstrap", "--budget", "250", "--alert-email", "me@example.com"]) == 0
    commands = terraform_commands(lab)
    assert commands[0][:3] == ["init", "-input=false", "-reconfigure"]
    assert commands[1][0] == "apply"
    assert "monthly_budget_usd=250" in commands[1]
    assert commands[2] == ["output", "-raw", "backend_config"]
    assert "-migrate-state" in commands[3]
    assert any(arg.startswith("-backend-config=") for arg in commands[3])
    init_calls = [entry for entry in lab["calls"]("terraform") if entry["args"][0] == "init"]
    assert init_calls[0]["override"] is True
    assert init_calls[1]["override"] is False
    assert not (lab["stacks"]["aws-bootstrap"] / deploy.OVERRIDE_NAME).exists()
    assert "orvessa-lab-tfstate-111122223333" in deploy.BACKEND.read_text()


def test_bootstrap_rerun_uses_existing_backend(lab):
    deploy.BACKEND.write_text('bucket = "existing"\n')
    assert deploy.main(["aws-bootstrap", "--budget", "250", "--alert-email", "me@example.com"]) == 0
    commands = terraform_commands(lab)
    assert commands[0][0] == "init" and "-reconfigure" not in commands[0]
    assert "-migrate-state" in commands[0]
    assert any(arg.startswith("-backend-config=") for arg in commands[0])
    assert all(entry["override"] is False for entry in lab["calls"]("terraform"))


def test_lost_backend_file_is_rebuilt_from_existing_bucket(lab, monkeypatch):
    monkeypatch.setenv("FAKE_BUCKET_EXISTS", "1")
    assert deploy.main(["aws-bootstrap", "--budget", "250", "--alert-email", "me@example.com"]) == 0
    text = deploy.BACKEND.read_text()
    assert 'bucket       = "orvessa-lab-tfstate-111122223333"' in text
    assert "key/recovered" in text
    assert "use_lockfile = true" in text
    assert all(entry["override"] is False for entry in lab["calls"]("terraform"))


def test_rendered_backend_matches_bootstrap_output_format():
    output = Path(__file__).with_name("aws").joinpath("bootstrap", "outputs.tf").read_text()
    heredoc = output.split("<<-EOT\n", 1)[1].split("  EOT", 1)[0]
    expected = [line.strip().split("=", 1)[0] for line in heredoc.splitlines()]
    rendered = [line.split("=", 1)[0] for line in deploy.render_backend("BUCKET", "KEY").splitlines()]
    assert rendered == expected


def test_root_user_is_refused(lab, monkeypatch):
    monkeypatch.setenv("FAKE_ARN", "arn:aws:iam::111122223333:root")
    assert deploy.main(["aws-bootstrap", "--budget", "250", "--alert-email", "me@example.com"]) == 1
    assert terraform_commands(lab) == []


def test_old_terraform_is_refused(lab, monkeypatch):
    monkeypatch.setenv("FAKE_TF_VERSION", "1.9.8")
    assert deploy.main(["aws-bootstrap", "--budget", "250", "--alert-email", "me@example.com"]) == 1
    assert lab["calls"]("aws") == []


def test_disabled_home_region_is_enabled_first(lab):
    lab["region"].write_text("DISABLED")
    assert deploy.main(["aws-bootstrap", "--budget", "250", "--alert-email", "me@example.com"]) == 0
    aws_commands = [entry["args"][:2] for entry in lab["calls"]("aws")]
    assert ["account", "enable-region"] in aws_commands
    first_terraform = next(i for i, entry in enumerate(lab["calls"]()) if entry["tool"] == "terraform" and entry["args"][0] == "init")
    enable = next(i for i, entry in enumerate(lab["calls"]()) if entry["args"][:2] == ["account", "enable-region"])
    assert enable < first_terraform


def test_failed_apply_keeps_override_for_retry(lab, monkeypatch):
    monkeypatch.setenv("FAKE_TF_EXIT", "1")
    assert deploy.main(["aws-bootstrap", "--budget", "250", "--alert-email", "me@example.com"]) == 1
    assert (lab["stacks"]["aws-bootstrap"] / deploy.OVERRIDE_NAME).exists()
    assert not deploy.BACKEND.exists()


def test_plan_only_first_run_writes_no_backend(lab):
    assert deploy.main(["aws-bootstrap", "--budget", "250", "--alert-email", "me@example.com", "--plan-only"]) == 0
    commands = terraform_commands(lab)
    assert [command[0] for command in commands] == ["init", "plan"]
    assert not deploy.BACKEND.exists()


def test_organization_requires_bootstrap_first(lab):
    assert deploy.main(["aws-organization", "--owner-email", "me@example.com", "--alert-email", "me@example.com"]) == 1
    assert terraform_commands(lab) == []


def test_organization_and_azure_use_shared_backend(lab):
    deploy.BACKEND.write_text('bucket = "existing"\n')
    assert deploy.main(["aws-organization", "--owner-email", "me@example.com", "--alert-email", "me@example.com"]) == 0
    assert deploy.main([
        "azure-foundation", "--subscription-id", "00000000-0000-0000-0000-000000000000",
        "--budget", "100", "--alert-email", "me@example.com",
    ]) == 0
    applies = [entry for entry in lab["calls"]("terraform") if entry["args"][0] == "apply"]
    assert Path(applies[0]["cwd"]) == lab["stacks"]["aws-organization"]
    assert "owner_email=me@example.com" in applies[0]["args"]
    assert Path(applies[1]["cwd"]) == lab["stacks"]["azure-foundation"]
    assert "subscription_id=00000000-0000-0000-0000-000000000000" in applies[1]["args"]
    assert any(entry["args"][:2] == ["account", "show"] for entry in lab["calls"]("az"))


def test_seeding_finds_the_backend_and_applies_without_a_prompt_only_when_told(lab, monkeypatch):
    monkeypatch.setenv("FAKE_BUCKET_EXISTS", "1")
    assert deploy.main(["aws-seeding", "--auto-approve"]) == 0
    assert "key/recovered" in deploy.BACKEND.read_text()
    assert deploy.main(["aws-seeding"]) == 0
    applies = [command for command in terraform_commands(lab) if command[0] == "apply"]
    assert applies == [["apply", "-input=false", "-auto-approve"], ["apply", "-input=false"]]


def test_seeding_needs_the_state_bucket(lab):
    assert deploy.main(["aws-seeding", "--auto-approve"]) == 1
    assert terraform_commands(lab) == []


def test_stack_directories_exist():
    for key, path in deploy.STACKS.items():
        assert (path / "main.tf").exists(), key
        assert (path / "versions.tf").exists(), key


def test_every_stack_keeps_state_in_s3_under_its_own_key():
    keys = {}
    for name, path in deploy.STACKS.items():
        text = (path / "versions.tf").read_text()
        match = re.search(r'backend\s+"s3"\s*{\s*key\s*=\s*"([^"]+)"', text)
        assert match, f"{name} has no S3 backend block, so its state would stay on local disk"
        keys[name] = match.group(1)
    assert len(set(keys.values())) == len(keys)
    assert keys["aws-bootstrap"] == "aws/bootstrap.tfstate"


def test_one_shared_plugin_cache_is_used(tmp_path, monkeypatch):
    monkeypatch.delenv("TF_PLUGIN_CACHE_DIR", raising=False)
    monkeypatch.setattr(deploy.tempfile, "gettempdir", lambda: str(tmp_path))
    cache = deploy.use_shared_plugin_cache()
    assert Path(cache) == tmp_path / "terraform-plugin-cache"
    assert Path(cache).is_dir()
    assert os.environ["TF_PLUGIN_CACHE_DIR"] == cache


def test_existing_plugin_cache_setting_is_kept(tmp_path, monkeypatch):
    chosen = tmp_path / "my-cache"
    monkeypatch.setenv("TF_PLUGIN_CACHE_DIR", str(chosen))
    assert deploy.use_shared_plugin_cache() == str(chosen)
    assert chosen.is_dir()


def test_terraform_runs_with_the_cache_set(lab):
    deploy.BACKEND.write_text('bucket = "existing"\n')
    assert deploy.main(["aws-organization", "--owner-email", "me@example.com", "--alert-email", "me@example.com"]) == 0
    assert os.environ["TF_PLUGIN_CACHE_DIR"] == str(lab["tmp"] / "plugin-cache")


def test_accounts_waiting_for_the_limit_are_left_out_of_everything(lab):
    deploy.BACKEND.write_text('bucket = "existing"\n')
    assert deploy.main(["aws-organization", "--owner-email", "me@example.com", "--alert-email", "me@example.com", "--waiting", "shared-services", "zone-b-sendera"]) == 0
    applied = [entry for entry in lab["calls"]("terraform") if entry["args"][0] == "apply"][0]
    assert 'waiting_accounts=["shared-services", "zone-b-sendera"]' in applied["args"]
    text = (Path(deploy.__file__).parent / "aws" / "organization" / "main.tf").read_text()
    for resource in ("aws_organizations_account", "aws_account_region", "aws_budgets_budget"):
        assert re.search(rf'resource "{resource}" "[^"]+" \{{\n  for_each = local\.accounts\n', text)


def test_organization_policies_wait_for_the_organization():
    text = (deploy.STACKS["aws-organization"] / "main.tf").read_text()
    blocks = re.findall(r'resource "aws_organizations_policy" "[^"]+" \{.*?\n\}\n', text, re.S)
    assert len(blocks) == 2
    for block in blocks:
        assert "depends_on = [aws_organizations_organization.this]" in block


def test_github_trust_uses_the_immutable_subject():
    for name in ("aws-bootstrap", "azure-foundation"):
        main = (deploy.STACKS[name] / "main.tf").read_text()
        variables = (deploy.STACKS[name] / "variables.tf").read_text()
        line = next(item for item in main.splitlines() if item.strip().startswith("github_sub"))
        assert "@${var.github_owner_id}/" in line and "@${var.github_repository_id}" in line, name
        assert 'default     = "353197477"' in variables and 'default     = "1486685435"' in variables, name



IDENTITY = ["azure-europe-identity", "--subscription-id", "11111111-1111-1111-1111-111111111111", "--contractor-owner", "a@example.com", "--contractor-reader", "b@example.com"]


@pytest.mark.parametrize("opened,enabled,code", [(False, "false", 0), (False, "true", 1), (True, "true", 0), (True, "false", 1)])
def test_entra_id_confirms_whether_the_contractors_may_sign_in(lab, monkeypatch, opened, enabled, code):
    monkeypatch.setenv("FAKE_GUESTS_ENABLED", enabled)
    deploy.BACKEND.write_text('bucket = "existing"\n')
    assert deploy.main(IDENTITY + (["--open-contractor-sign-in"] if opened else [])) == code
    shown = [entry["args"][4] for entry in lab["calls"]("az") if entry["args"][:1] == ["rest"]]
    assert shown == [f"https://graph.microsoft.com/v1.0/users/{guest}?$select=accountEnabled" for guest in (["guest-owner", "guest-reader"] if code == 0 else ["guest-owner"])]


def test_a_plan_does_not_ask_entra_id(lab):
    deploy.BACKEND.write_text('bucket = "existing"\n')
    assert deploy.main(IDENTITY + ["--plan-only"]) == 0
    assert not [entry for entry in lab["calls"]("az") if entry["args"][:1] == ["rest"]]


@pytest.mark.parametrize("stack", ["aws-zone-c-identity", "aws-images-identity", "aws-zone-a-identity", "aws-zone-b-identity", "aws-monitoring-identity"])
def test_the_identity_roles_are_applied_with_a_prompt(lab, monkeypatch, stack):
    monkeypatch.setitem(deploy.STACKS, stack, lab["stacks"]["aws-seeding"])
    deploy.BACKEND.write_text('bucket = "x"')
    assert deploy.main([stack]) == 0
    assert [command for command in terraform_commands(lab) if command[0] == "apply"] == [["apply", "-input=false"]]


def test_every_stack_is_validated_tested_and_linted_on_every_change():
    here = Path(__file__).resolve().parent
    stacks = {path.parent.relative_to(here).as_posix() for path in here.rglob("versions.tf") if ".terraform" not in path.parts}
    workflow = (here.parents[1] / ".github" / "workflows" / "infrastructure.yml").read_text(encoding="utf-8")
    validated = re.search(r"stack: \[(.+)\]", workflow)[1].split(", ")
    linted = re.search(r"for stack in (.+); do", workflow)[1].split()
    assert set(validated) == stacks and set(linted) == stacks
