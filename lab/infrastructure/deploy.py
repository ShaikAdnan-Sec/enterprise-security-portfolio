import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend.hcl"
OVERRIDE_NAME = "first_run_override.tf"
OVERRIDE_BODY = 'terraform {\n  backend "local" {}\n}\n'
MIN_TERRAFORM = (1, 10)
HOME_REGION = "ap-southeast-5"
READY_STATES = {"ENABLED", "ENABLED_BY_DEFAULT"}

STACKS = {
    "aws-bootstrap": ROOT / "aws" / "bootstrap",
    "aws-organization": ROOT / "aws" / "organization",
    "aws-seeding": ROOT / "aws" / "seeding",
    "aws-zone-c-identity": ROOT / "aws" / "zone-c-identity",
    "aws-images-identity": ROOT / "aws" / "images-identity",
    "aws-zone-a-identity": ROOT / "aws" / "zone-a-identity",
    "aws-zone-b-identity": ROOT / "aws" / "zone-b-identity",
    "aws-monitoring-identity": ROOT / "aws" / "monitoring-identity",
    "azure-foundation": ROOT / "azure" / "foundation",
    "azure-europe-identity": ROOT / "azure" / "europe-identity",
}


class DeployError(Exception):
    pass


def run(command, cwd=None, capture=False, check=True):
    print("$ " + " ".join(command), flush=True)
    executable = shutil.which(command[0]) or command[0]
    result = subprocess.run([executable] + command[1:], cwd=cwd, text=True, capture_output=capture)
    if not check:
        return result
    if result.returncode != 0:
        if capture and result.stderr:
            print(result.stderr, file=sys.stderr)
        raise DeployError(f"Command failed with exit code {result.returncode}: {' '.join(command)}")
    return result.stdout if capture else ""


def use_shared_plugin_cache():
    cache = os.environ.get("TF_PLUGIN_CACHE_DIR") or str(Path(tempfile.gettempdir()) / "terraform-plugin-cache")
    Path(cache).mkdir(parents=True, exist_ok=True)
    os.environ["TF_PLUGIN_CACHE_DIR"] = cache
    return cache


def require_tool(name):
    if shutil.which(name) is None:
        raise DeployError(f"'{name}' was not found on PATH. Install it and open a new terminal.")


def check_terraform():
    require_tool("terraform")
    info = json.loads(run(["terraform", "version", "-json"], capture=True))
    version = tuple(int(part) for part in info["terraform_version"].split("-")[0].split(".")[:2])
    if version < MIN_TERRAFORM:
        wanted = ".".join(str(part) for part in MIN_TERRAFORM)
        raise DeployError(f"Terraform {info['terraform_version']} is too old; {wanted} or later is required.")


def check_aws():
    require_tool("aws")
    identity = json.loads(run(["aws", "sts", "get-caller-identity", "--output", "json"], capture=True))
    print(f"AWS account {identity['Account']} as {identity['Arn']}")
    if identity["Arn"].endswith(":root"):
        raise DeployError("Signed in as the AWS root user. Use the lab administrator identity instead.")
    return identity["Account"]


def render_backend(bucket, key_arn, region=HOME_REGION):
    return (
        f'bucket       = "{bucket}"\n'
        f'region       = "{region}"\n'
        "encrypt      = true\n"
        f'kms_key_id   = "{key_arn}"\n'
        "use_lockfile = true\n"
    )


def recover_backend(account_id):
    bucket = f"orvessa-lab-tfstate-{account_id}"
    probe = run(["aws", "s3api", "head-bucket", "--bucket", bucket, "--region", HOME_REGION], capture=True, check=False)
    if probe.returncode != 0:
        return False
    key_arn = run(
        ["aws", "kms", "describe-key", "--key-id", "alias/orvessa-lab-tfstate", "--region", HOME_REGION,
         "--query", "KeyMetadata.Arn", "--output", "text"],
        capture=True,
    ).strip()
    BACKEND.write_text(render_backend(bucket, key_arn))
    print(f"Rebuilt {BACKEND.name} from the existing state bucket {bucket}.")
    return True


def check_azure(subscription_id):
    require_tool("az")
    account = json.loads(run(["az", "account", "show", "--subscription", subscription_id, "--output", "json"], capture=True))
    print(f"Azure subscription {account['id']} ({account['name']}) in tenant {account['tenantId']}")


def ensure_home_region(wait_seconds=1200, poll_seconds=30):
    status = run(
        ["aws", "account", "get-region-opt-status", "--region-name", HOME_REGION, "--query", "RegionOptStatus", "--output", "text"],
        capture=True,
    ).strip()
    if status in READY_STATES:
        return
    if status not in {"ENABLING"}:
        run(["aws", "account", "enable-region", "--region-name", HOME_REGION])
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        time.sleep(poll_seconds)
        status = run(
            ["aws", "account", "get-region-opt-status", "--region-name", HOME_REGION, "--query", "RegionOptStatus", "--output", "text"],
            capture=True,
        ).strip()
        print(f"{HOME_REGION}: {status}")
        if status in READY_STATES:
            return
    raise DeployError(f"{HOME_REGION} is still not enabled. Run the script again in a few minutes.")


def backend_args():
    if not BACKEND.exists():
        raise DeployError(f"{BACKEND.name} is missing. Run the aws-bootstrap stack first.")
    return [f"-backend-config={BACKEND}"]


def terraform_action(stack, variables, plan_only, auto_approve=False):
    if plan_only:
        run(["terraform", "plan", "-input=false"] + variables, cwd=stack)
    else:
        approval = ["-auto-approve"] if auto_approve else []
        run(["terraform", "apply", "-input=false"] + approval + variables, cwd=stack)


def deploy_bootstrap(args):
    stack = STACKS["aws-bootstrap"]
    variables = ["-var", f"monthly_budget_usd={args.budget}", "-var", f"alert_email={args.alert_email}"]
    account_id = check_aws()
    ensure_home_region()

    if BACKEND.exists() or recover_backend(account_id):
        run(["terraform", "init", "-input=false", "-migrate-state", "-force-copy"] + backend_args(), cwd=stack)
        terraform_action(stack, variables, args.plan_only)
        return

    override = stack / OVERRIDE_NAME
    override.write_text(OVERRIDE_BODY)
    run(["terraform", "init", "-input=false", "-reconfigure"], cwd=stack)
    terraform_action(stack, variables, args.plan_only)
    if args.plan_only:
        return

    backend = run(["terraform", "output", "-raw", "backend_config"], cwd=stack, capture=True)
    BACKEND.write_text(backend)
    override.unlink()
    run(["terraform", "init", "-input=false", "-migrate-state", "-force-copy"] + backend_args(), cwd=stack)
    for leftover in ("terraform.tfstate", "terraform.tfstate.backup"):
        path = stack / leftover
        if path.exists() and path.stat().st_size > 0:
            print(f"Local copy kept at {path}; it is ignored by git and can be deleted once the bucket holds the state.")


def deploy_organization(args):
    stack = STACKS["aws-organization"]
    variables = [
        "-var", f"owner_email={args.owner_email}",
        "-var", f"alert_email={args.alert_email}",
        "-var", f"waiting_accounts={json.dumps(args.waiting)}",
    ]
    check_aws()
    run(["terraform", "init", "-input=false"] + backend_args(), cwd=stack)
    terraform_action(stack, variables, args.plan_only)


def deploy_seeding(args):
    stack = STACKS["aws-seeding"]
    account_id = check_aws()
    if not BACKEND.exists():
        recover_backend(account_id)
    run(["terraform", "init", "-input=false"] + backend_args(), cwd=stack)
    terraform_action(stack, [], args.plan_only, args.auto_approve)


def deploy_identity(args):
    stack = STACKS[args.stack]
    check_aws()
    run(["terraform", "init", "-input=false"] + backend_args(), cwd=stack)
    terraform_action(stack, [], args.plan_only)


def deploy_azure_foundation(args):
    stack = STACKS["azure-foundation"]
    variables = [
        "-var", f"subscription_id={args.subscription_id}",
        "-var", f"monthly_budget={args.budget}",
        "-var", f"alert_email={args.alert_email}",
    ]
    check_aws()
    check_azure(args.subscription_id)
    run(["terraform", "init", "-input=false"] + backend_args(), cwd=stack)
    terraform_action(stack, variables, args.plan_only)


def deploy_europe_identity(args):
    stack = STACKS["azure-europe-identity"]
    variables = [
        "-var", f"subscription_id={args.subscription_id}",
        "-var", f"contractor_owner_email={args.contractor_owner}",
        "-var", f"contractor_reader_email={args.contractor_reader}",
        "-var", f"contractors_may_sign_in={'true' if args.open_contractor_sign_in else 'false'}",
    ]
    check_aws()
    check_azure(args.subscription_id)
    run(["terraform", "init", "-input=false"] + backend_args(), cwd=stack)
    terraform_action(stack, variables, args.plan_only)
    if not args.plan_only:
        confirm_contractor_sign_in(stack, args.open_contractor_sign_in)


def confirm_contractor_sign_in(stack, expected):
    guests = json.loads(run(["terraform", "output", "-json", "contractor_ids"], cwd=stack, capture=True))
    for name, guest in sorted(guests.items()):
        enabled = run(["az", "rest", "--method", "get", "--url", f"https://graph.microsoft.com/v1.0/users/{guest}?$select=accountEnabled",
                       "--query", "accountEnabled", "--output", "tsv"], capture=True).strip()
        if enabled != ("true" if expected else "false"):
            raise DeployError(f"The {name} contractor {'cannot' if expected else 'can'} sign in, which is not what this run set")
        print(f"The {name} contractor {'may' if expected else 'cannot'} sign in, as Entra ID confirms")


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Deploy the lab foundation stacks in order.")
    sub = parser.add_subparsers(dest="stack", required=True)

    bootstrap = sub.add_parser("aws-bootstrap", help="State bucket, GitHub OIDC roles and the organization budget")
    bootstrap.add_argument("--budget", type=int, required=True, help="Monthly limit for all AWS accounts, in US dollars")
    bootstrap.add_argument("--alert-email", required=True)

    organization = sub.add_parser("aws-organization", help="Organizational units, member accounts, guardrails and account budgets")
    organization.add_argument("--owner-email", required=True, help="Mailbox that supports plus addressing")
    organization.add_argument("--alert-email", required=True)
    organization.add_argument("--waiting", nargs="+", default=[], metavar="ACCOUNT", help="Accounts to leave out until AWS raises the organization's account limit")

    seeding = sub.add_parser("aws-seeding", help="Sealed store for the blind seeding seed")
    seeding.add_argument("--auto-approve", action="store_true", help="Apply without asking; used by the seeding workflow")

    zone_c = sub.add_parser("aws-zone-c-identity", help="Build and switch-off roles in the accounts of Zone C")
    zone_a = sub.add_parser("aws-zone-a-identity", help="Build and switch-off roles in the account of Zone A")
    zone_b = sub.add_parser("aws-zone-b-identity", help="Build and switch-off roles in the account of Zone B, and its link role in Zone A's")
    monitoring = sub.add_parser("aws-monitoring-identity", help="Build and switch-off roles of the monitoring platform in the security account, for both zones")
    images = sub.add_parser("aws-images-identity", help="The role the images workflow builds with in the shared-services account, and its build instance profile")

    azure = sub.add_parser("azure-foundation", help="Resource groups, guardrail policies, GitHub identities and budget")
    azure.add_argument("--subscription-id", required=True)
    azure.add_argument("--budget", type=int, required=True, help="Monthly limit in the subscription's billing currency")
    azure.add_argument("--alert-email", required=True)

    identity = sub.add_parser("azure-europe-identity", help="Orvessa Europe's workload identities, staff sign-in and contractor guests")
    identity.add_argument("--subscription-id", required=True)
    identity.add_argument("--contractor-owner", required=True, help="Contractor account invited as a guest with Owner (SC-73)")
    identity.add_argument("--contractor-reader", required=True, help="Contractor account invited as a guest with Reader")
    identity.add_argument("--open-contractor-sign-in", action="store_true", help="Let the guests sign in for an exercise; run again without it afterwards")

    for stack_parser in (bootstrap, organization, seeding, zone_c, zone_a, zone_b, monitoring, images, azure, identity):
        stack_parser.add_argument("--plan-only", action="store_true", help="Show the plan without applying it")

    return parser.parse_args(argv)


HANDLERS = {
    "aws-bootstrap": deploy_bootstrap,
    "aws-organization": deploy_organization,
    "aws-seeding": deploy_seeding,
    "aws-zone-c-identity": deploy_identity,
    "aws-images-identity": deploy_identity,
    "aws-zone-a-identity": deploy_identity,
    "aws-zone-b-identity": deploy_identity,
    "aws-monitoring-identity": deploy_identity,
    "azure-foundation": deploy_azure_foundation,
    "azure-europe-identity": deploy_europe_identity,
}


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        print(f"Provider plugin cache: {use_shared_plugin_cache()}")
        check_terraform()
        HANDLERS[args.stack](args)
    except DeployError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
