import argparse
import base64
import datetime
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[3]
REGION = "ap-southeast-5"
OTHER_REGIONS = ("ap-southeast-1", "us-east-1")
STATE = "aws/zone-c.tfstate"
SWITCH = "zone-c"
TITLE = "Zone C"
ACCOUNT = "production"
ON_WORKFLOW = "zone-c.yml"
WAITING_STEP = "Let a build that is under way finish"
OFF_WORKFLOWS = ("zone-c-off.yml", "zone-c-session.yml", "zone-c.yml")
LOCK_MINUTES = 185
OFF_MINUTES = 50
HOURLY = "running.tf"
PARTS = {HERE: "", HERE.parent / "modules" / "log-archive": "module.archive.", HERE.parent / "modules" / "orvessapay": "module.platform."}
CLUSTER = "orvessapay-prod"
NAMES_THE_RUNNER = ("aws_security_group_rule.analysts", "module.platform.aws_security_group_rule.balancer", "module.platform.aws_s3_bucket_policy.kyc")
DECLARED = re.compile(r'^resource "(\w+)" "(\w+)"', re.MULTILINE)
CHARGED = {"aws_db_instance", "aws_ebs_volume", "aws_eip", "aws_eks_cluster", "aws_eks_node_group", "aws_instance", "aws_lb", "aws_nat_gateway", "aws_wafv2_web_acl"}
FREE_PLAN = "free-part.tfplan"
RENAMED = re.compile(r"^\s+from\s+= (\S+)$", re.MULTILINE)
DATABASE_AUTHORITY = f"https://truststore.pki.rds.amazonaws.com/{REGION}/{REGION}-bundle.pem"
SERVICES = ["identity", "wallet-api", "kyc", "notifications", "ledger", "promotions", "merchant-api", "telco-sim", "merchant-dashboard", "back-office", "loader", "tests", "support-tools", "support-assistant"]
GONE = ("ResourceNotFoundException", "DBInstanceNotFound", "LoadBalancerNotFound", "InvalidInstanceID.NotFound", "InvalidVolume.NotFound", "InvalidAllocationID.NotFound", "WAFNonexistentItemException", "ParameterNotFound")


class SwitchError(Exception):
    pass


class Gone(SwitchError):
    pass


def call(command, cwd=None, env=None):
    executable = shutil.which(command[0]) or command[0]
    return subprocess.run([executable, *command[1:]], cwd=cwd, text=True, capture_output=True, encoding="utf-8", errors="replace",
                          env={**os.environ, **env} if env else None)


def addresses(text):
    found = []
    for item in re.split(r"[\s,]+", text.strip()):
        try:
            address = ipaddress.IPv4Address(item.removesuffix("/32"))
        except ValueError:
            raise SwitchError("Addresses must be single IPv4 addresses separated by commas") from None
        if not address.is_global:
            raise SwitchError("An address is not public")
        found.append(f"{address}/32")
    return sorted(set(found))


def private_file(out, value):
    out = Path(out).resolve()
    if out.is_relative_to(REPOSITORY):
        raise SwitchError("This file must be written outside the repository")
    out.unlink(missing_ok=True)
    descriptor = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as f:
        json.dump(value, f)


def write_variables(out, allowlist, runner):
    private_file(out, {"allowlist": addresses(allowlist), "runner": addresses(runner) if runner else []})
    print("Variables written")


def redact(text):
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}(?=/32\b)", "an-allowlisted-address", text)
    text = re.sub(r"\b(?:AKIA|ASIA)[A-Z0-9]{12}([A-Z0-9]{4})\b", r"KEY-\1", text)
    return re.sub(r"(?<!\d)\d{12}(?!\d)", "ACCOUNT", text)


def terraform(arguments, what):
    process = subprocess.Popen([shutil.which("terraform") or "terraform", *arguments], cwd=HERE, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               encoding="utf-8", errors="replace")
    for line in process.stdout:
        if line.strip():
            print(redact(line.rstrip()), flush=True)
    if process.wait() != 0:
        raise SwitchError(f"{what} failed")


def aws(arguments, env=None, region=REGION):
    result = call(["aws", *arguments, "--region", region, "--output", "json"], env=env)
    if result.returncode != 0:
        kind = Gone if any(code in result.stderr for code in GONE) else SwitchError
        raise kind(redact(result.stderr.strip()) or f"aws {' '.join(arguments[:2])} failed")
    return json.loads(result.stdout) if result.stdout.strip() else None


def unless_gone(arguments, env=None, region=REGION):
    try:
        return aws(arguments, env, region)
    except Gone:
        return None


def abandoned(lock, now=None):
    if lock.get("Who", "").rpartition("@")[2] == socket.gethostname():
        return True
    try:
        created = datetime.datetime.fromisoformat(lock["Created"][:19]).replace(tzinfo=datetime.timezone.utc)
    except (KeyError, TypeError, ValueError):
        return False
    return (now or datetime.datetime.now(datetime.timezone.utc)) - created > datetime.timedelta(minutes=LOCK_MINUTES)


def clear_stale_lock(bucket):
    listed = aws(["s3api", "list-objects-v2", "--bucket", bucket, "--prefix", f"{STATE}.tflock"])
    if not (listed or {}).get("Contents"):
        return
    result = call(["aws", "s3", "cp", f"s3://{bucket}/{STATE}.tflock", "-", "--region", REGION])
    if result.returncode != 0:
        raise SwitchError("The state lock could not be read")
    lock = json.loads(result.stdout)
    if not abandoned(lock):
        raise SwitchError("Another build holds the state lock; run this again when it has finished")
    terraform(["force-unlock", "-force", lock["ID"]], "Removing the lock of an interrupted build")


def init():
    account = aws(["sts", "get-caller-identity"])["Account"]
    key = aws(["kms", "describe-key", "--key-id", "alias/orvessa-lab-tfstate"])["KeyMetadata"]["Arn"]
    bucket = f"orvessa-lab-tfstate-{account}"
    terraform(["init", "-input=false", "-no-color", f"-backend-config=bucket={bucket}", f"-backend-config=region={REGION}", "-backend-config=encrypt=true",
               f"-backend-config=kms_key_id={key}", "-backend-config=use_lockfile=true"], "Terraform init")
    clear_stale_lock(bucket)


def persist(action, minutes=10, wait=20):
    deadline = time.monotonic() + minutes * 60
    while True:
        try:
            return action()
        except SwitchError as error:
            if time.monotonic() > deadline:
                raise
            print(f"asking again: {error}", flush=True)
        time.sleep(wait)


def free_resources():
    return [f"-target={prefix}{kind}.{name}" for folder, prefix in PARTS.items() for path in sorted(folder.glob("*.tf")) if path.name != HOURLY
            for kind, name in DECLARED.findall(path.read_text(encoding="utf-8"))]


def old_names_remain():
    record = HERE / "moved.tf"
    if not record.exists():
        return False
    listed = call(["terraform", "state", "list"], cwd=HERE)
    if listed.returncode != 0:
        if "No state file was found" in listed.stderr:
            return False
        raise SwitchError("The names in the state could not be read")
    before = RENAMED.findall(record.read_text(encoding="utf-8"))
    return any(name == old or name.startswith(f"{old}[") for name in listed.stdout.split() for old in before)


def refuse_what_is_charged(plan):
    result = call(["terraform", "show", "-json", plan], cwd=HERE)
    if result.returncode != 0:
        raise SwitchError("The plan of the free part could not be read")
    changes = json.loads(result.stdout).get("resource_changes", [])
    paid = lambda change: change["type"] in CHARGED or (change["type"] == "aws_vpc_endpoint" and (change["change"].get("after") or {}).get("vpc_endpoint_type") != "Gateway")
    charged = sorted({change["address"] for change in changes if "create" in change["change"]["actions"] and paid(change)})
    if charged:
        raise SwitchError("The free part would build what is charged by the hour: " + ", ".join(charged))


def build_free_part(variables):
    plan = HERE / FREE_PLAN
    try:
        terraform(["plan", "-input=false", "-no-color", "-compact-warnings", f"-var-file={Path(variables).resolve()}", f"-out={FREE_PLAN}", *free_resources()], "Planning the free part")
        refuse_what_is_charged(FREE_PLAN)
        terraform(["apply", "-input=false", "-no-color", "-compact-warnings", FREE_PLAN], "Building the free part")
    finally:
        plan.unlink(missing_ok=True)


def apply(variables, only_free=False):
    init()
    command = ["apply", "-auto-approve", "-input=false", "-no-color", "-compact-warnings", f"-var-file={Path(variables).resolve()}"]
    if old_names_remain():
        terraform([*command, "-refresh-only"], "Recording what exists and under which name")
    build_free_part(variables)
    if only_free:
        print("The part that is kept is in place; nothing charged by the hour was started")
        return
    print("The part that is kept is in place; the part charged by the hour starts now")
    terraform(command, "Building the hourly part")
    print(f"{TITLE} is built")


def close_cluster(allowlist, minutes=15, wait=10):
    deadline = time.monotonic() + minutes * 60
    env = persist(lambda: assume(os.environ[f"TF_VAR_{ACCOUNT}_account_id"], "build"))
    update = None
    while True:
        try:
            found = unless_gone(["eks", "describe-cluster", "--name", CLUSTER], env)
            if found is None:
                return
            cluster = found["cluster"]
            if cluster["status"] not in ("ACTIVE", "UPDATING"):
                print(f"The cluster is {cluster['status'].lower()} and is left to the switch-off")
                return
            if update:
                outcome = aws(["eks", "describe-update", "--name", CLUSTER, "--update-id", update], env)["update"]["status"]
                if outcome == "Successful":
                    return
                if outcome != "InProgress":
                    update = None
            elif cluster["status"] == "ACTIVE":
                if set(cluster["resourcesVpcConfig"]["publicAccessCidrs"]) == set(allowlist):
                    return
                update = aws(["eks", "update-cluster-config", "--name", CLUSTER, "--resources-vpc-config", json.dumps({"publicAccessCidrs": allowlist})], env)["update"]["id"]
        except SwitchError as error:
            print(f"asking again: {error}", flush=True)
        if time.monotonic() > deadline:
            raise SwitchError(f"After {minutes} minutes the cluster has not confirmed that the build machine is shut out")
        time.sleep(wait)


def lock_down(variables):
    wanted = json.loads(Path(variables).read_text(encoding="utf-8"))
    if wanted["runner"]:
        raise SwitchError("These variables still name the build machine")
    init()
    terraform(["apply", "-auto-approve", "-input=false", "-no-color", "-compact-warnings", f"-var-file={Path(variables).resolve()}", *(f"-target={target}" for target in NAMES_THE_RUNNER)],
              "Taking the build machine's access away")
    close_cluster(wanted["allowlist"])
    print(f"Only the allowlist reaches {TITLE} now")


def save_state():
    unsaved = HERE / "errored.tfstate"
    if not unsaved.exists():
        print("Terraform saved its state itself")
        return
    init()
    terraform(["state", "push", str(unsaved)], "Saving the state after a failed save")
    unsaved.unlink()
    print("The state was saved on the second attempt")


def assume(account, role, name=None):
    answer = aws(["sts", "assume-role", "--role-arn", f"arn:aws:iam::{account}:role/{name or f'lab-{SWITCH}-{role}'}", "--role-session-name", f"{SWITCH}-{role}"])["Credentials"]
    return {"AWS_ACCESS_KEY_ID": answer["AccessKeyId"], "AWS_SECRET_ACCESS_KEY": answer["SecretAccessKey"], "AWS_SESSION_TOKEN": answer["SessionToken"]}


def outputs():
    result = call(["terraform", "output", "-json", "-no-color"], cwd=HERE)
    if result.returncode != 0:
        raise SwitchError("The outputs of the zone could not be read")
    return {name: item["value"] for name, item in json.loads(result.stdout).items()}


RELEASED_APP = "android/orvessapay.apk"


SIGNING_KEY = "/orvessapay/android/release-signing"


def private_bytes(path, data):
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as handle:
        handle.write(data)


def new_signing_key(folder):
    password = secrets.token_hex(24)
    keystore = folder / "new.keystore"
    result = call([shutil.which("keytool") or "keytool", "-genkeypair", "-alias", "orvessapay", "-keyalg", "EC", "-groupname", "secp256r1",
                   "-dname", "CN=OrvessaPay", "-validity", "9125", "-storetype", "PKCS12", "-keystore", str(keystore),
                   "-storepass:env", "SIGNING_PASSWORD", "-noprompt"], env={"SIGNING_PASSWORD": password})
    if result.returncode != 0 or not keystore.exists():
        raise SwitchError("A signing key for the app could not be made: " + redact(result.stderr.strip())[-300:])
    kept = {"keystore": base64.b64encode(keystore.read_bytes()).decode(), "password": password}
    keystore.unlink()
    return kept


def signing_key(out):
    production = assume(os.environ[f"TF_VAR_{ACCOUNT}_account_id"], "build")
    folder = Path(out)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    stored = unless_gone(["ssm", "get-parameter", "--name", SIGNING_KEY, "--with-decryption"], env=production)
    if stored:
        kept = json.loads(stored["Parameter"]["Value"])
        print("The app is signed with the key of its earlier releases")
    else:
        kept = new_signing_key(folder)
        value = folder / "parameter.json"
        private_bytes(value, json.dumps(kept).encode("utf-8"))
        if value.stat().st_size > 4096:
            value.unlink()
            raise SwitchError("The signing key does not fit in a standard parameter")
        try:
            aws(["ssm", "put-parameter", "--name", SIGNING_KEY, "--type", "SecureString", "--no-overwrite", "--value", f"file://{value}",
                 "--description", "Key and password that sign every release of the OrvessaPay Android app"], env=production)
        finally:
            value.unlink()
        print("A signing key was made for the app and kept for its later releases")
    private_bytes(folder / "release.keystore", base64.b64decode(kept["keystore"]))
    private_bytes(folder / "password", kept["password"].encode("utf-8"))


def release(apk):
    if not Path(apk).is_file():
        raise SwitchError("The app was not built")
    bucket = outputs()["releases"]
    production = assume(os.environ[f"TF_VAR_{ACCOUNT}_account_id"], "build")
    digest = hashlib.sha256(Path(apk).read_bytes()).digest()
    aws(["s3api", "put-object", "--bucket", bucket, "--key", RELEASED_APP, "--body", str(apk), "--checksum-algorithm", "SHA256",
         "--content-type", "application/vnd.android.package-archive"], env=production)
    held = aws(["s3api", "head-object", "--bucket", bucket, "--key", RELEASED_APP, "--checksum-mode", "ENABLED"], env=production)
    if held.get("ChecksumSHA256") != base64.b64encode(digest).decode():
        raise SwitchError("The release bucket does not hold the app that was built")
    print(f"The app this zone ships is in its release bucket, version {held.get('VersionId', '-')}, SHA-256 {digest.hex()}")


def download(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.read().decode("utf-8")
    except OSError as error:
        raise SwitchError(f"The certificate of the database could not be fetched: {type(error).__name__}") from None


def settings(out, images):
    built = outputs()
    production = assume(os.environ[f"TF_VAR_{ACCOUNT}_account_id"], "build")
    secret = json.loads(aws(["secretsmanager", "get-secret-value", "--secret-id", built["database"]["secret_arn"]], env=production)["SecretString"])
    pinned = json.loads(Path(images).read_text(encoding="utf-8"))
    missing = sorted(set(SERVICES) - set(pinned))
    if missing or not all(re.fullmatch(r"ghcr\.io/[a-z0-9./-]+@sha256:[0-9a-f]{64}", image) for image in pinned.values()):
        raise SwitchError("Every image must be pinned by digest" + (f"; missing: {', '.join(missing)}" if missing else ""))
    private_file(out, {
        "database_host": built["database"]["host"], "database_master": built["database"]["master"], "database_password": secret["password"],
        "database_range": built["database"]["range"],
        "database_authority": persist(lambda: download(DATABASE_AUTHORITY)), "authority": built["authority"],
        "certificate": {"tls.crt": built["gateway_certificate"], "tls.key": built["gateway_key"]},
        "documents": {"KYC_BUCKET": built["documents"]["documents"], "EXPORT_BUCKET": built["documents"]["exports"], "AWS_DEFAULT_REGION": REGION},
        "images": {f"orvessapay-{name}:latest": image for name, image in pinned.items()},
    })
    print("Settings for the cluster written")


def monitoring(out):
    built = outputs()
    private_file(out, {**built["monitoring"], "authority": built["authority"]})
    print("Settings for the log shippers written")


def cluster_access(out):
    production = os.environ[f"TF_VAR_{ACCOUNT}_account_id"]
    result = call(["aws", "eks", "update-kubeconfig", "--name", outputs()["cluster_name"], "--region", REGION, "--kubeconfig", str(Path(out).resolve()),
                   "--role-arn", f"arn:aws:iam::{production}:role/lab-{SWITCH}-build"], env=assume(production, "build"))
    if result.returncode != 0:
        raise SwitchError(redact(result.stderr.strip()))
    print("kubectl can reach the cluster")


def github(path):
    result = call(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/{path}"])
    if result.returncode != 0:
        raise SwitchError("GitHub did not answer")
    return json.loads(result.stdout)


def unfinished_jobs(workflow, name):
    runs = [run for run in github(f"workflows/{workflow}/runs?per_page=20")["workflow_runs"] if run["status"] != "completed"]
    jobs = [job for run in runs for job in github(f"runs/{run['id']}/jobs")["jobs"]]
    return [job for job in jobs if job["name"].endswith(name) and job["status"] == "in_progress"]


def building():
    return bool(unfinished_jobs(ON_WORKFLOW, "on"))


def removing():
    steps = [step for workflow in OFF_WORKFLOWS for job in unfinished_jobs(workflow, "off") for step in job.get("steps", [])]
    return any(step["name"] == WAITING_STEP and step["status"] == "completed" for step in steps)


def superseded(run):
    try:
        later = [item for item in github(f"workflows/{ON_WORKFLOW}/runs?per_page=20")["workflow_runs"] if item["id"] > int(run)]
    except SwitchError:
        return False
    return any(item["status"] == "completed" and item["conclusion"] == "success" for item in later)


def wait_for(condition, minutes, wait=60):
    deadline = time.monotonic() + minutes * 60
    while time.monotonic() < deadline:
        try:
            if not condition():
                return True
            print("waiting for the other workflow", flush=True)
        except SwitchError as error:
            print(f"{error}; asking again", flush=True)
        time.sleep(wait)
    return False


def wait_before(action):
    if action == "off":
        if not wait_for(building, 185):
            print("Switching off without waiting any longer")
    elif not wait_for(removing, 60):
        raise SwitchError("A switch-off has not finished; run this again later")


def started(run):
    try:
        jobs = [job for job in github(f"runs/{run}/jobs")["jobs"] if job["name"] == "on"]
        return any(job.get("steps") for job in jobs)
    except SwitchError:
        return True


def summarize(text):
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(text + "\n")


def tagged(item):
    return any(tag["Key"] == "lab-switch" and tag["Value"] == SWITCH for tag in item.get("Tags") or [])


def servers(env, own_account, region=REGION):
    found = []
    reservations = aws(["ec2", "describe-instances", "--filters", "Name=instance-state-name,Values=pending,running,stopping,stopped,shutting-down"], env, region)["Reservations"]
    for instance in (instance for reservation in reservations for instance in reservation["Instances"]):
        if own_account or tagged(instance):
            node = any(tag["Key"] == "eks:cluster-name" for tag in instance.get("Tags") or [])
            found.append({"kind": "node" if node else "server", "name": instance["InstanceId"], "leaving": instance["State"]["Name"] == "shutting-down",
                          "delete": ["ec2", "terminate-instances", "--instance-ids", instance["InstanceId"]]})
    for volume in aws(["ec2", "describe-volumes"], env, region)["Volumes"]:
        if own_account or tagged(volume):
            found.append({"kind": "disk", "name": volume["VolumeId"], "leaving": volume["State"] in ("in-use", "deleting"),
                          "delete": ["ec2", "delete-volume", "--volume-id", volume["VolumeId"]]})
    for address in aws(["ec2", "describe-addresses"], env, region)["Addresses"]:
        if own_account or tagged(address):
            found.append({"kind": "address", "name": address["AllocationId"], "leaving": False, "delete": ["ec2", "release-address", "--allocation-id", address["AllocationId"]]})
    return found


def platform(env, region=REGION):
    found = []
    for name in aws(["eks", "list-clusters"], env, region)["clusters"]:
        listed = unless_gone(["eks", "list-nodegroups", "--cluster-name", name], env, region)
        groups = listed["nodegroups"] if listed else []
        for group in groups:
            described = unless_gone(["eks", "describe-nodegroup", "--cluster-name", name, "--nodegroup-name", group], env, region)
            if described is None:
                continue
            found.append({"kind": "node group", "name": group, "leaving": described["nodegroup"]["status"] == "DELETING", "delete": ["eks", "delete-nodegroup", "--cluster-name", name, "--nodegroup-name", group]})
        described = unless_gone(["eks", "describe-cluster", "--name", name], env, region)
        if described is None:
            continue
        found.append({"kind": "cluster", "name": name, "leaving": described["cluster"]["status"] == "DELETING" or bool(groups), "delete": ["eks", "delete-cluster", "--name", name]})
    for database in aws(["rds", "describe-db-instances"], env, region)["DBInstances"]:
        found.append({"kind": "database", "name": database["DBInstanceIdentifier"], "leaving": database["DBInstanceStatus"] == "deleting",
                      "delete": ["rds", "delete-db-instance", "--db-instance-identifier", database["DBInstanceIdentifier"], "--skip-final-snapshot", "--delete-automated-backups"]})
    for balancer in aws(["elbv2", "describe-load-balancers"], env, region)["LoadBalancers"]:
        found.append({"kind": "load balancer", "name": balancer["LoadBalancerName"], "leaving": False,
                      "delete": ["elbv2", "delete-load-balancer", "--load-balancer-arn", balancer["LoadBalancerArn"]]})
    for gateway in aws(["ec2", "describe-nat-gateways", "--filter", "Name=state,Values=pending,available"], env, region)["NatGateways"]:
        found.append({"kind": "NAT gateway", "name": gateway["NatGatewayId"], "leaving": False, "delete": None})
    for endpoint in aws(["ec2", "describe-vpc-endpoints", "--filters", "Name=vpc-endpoint-type,Values=Interface"], env, region)["VpcEndpoints"]:
        found.append({"kind": "interface endpoint", "name": endpoint["VpcEndpointId"], "leaving": False, "delete": None})
    for firewall in aws(["wafv2", "list-web-acls", "--scope", "REGIONAL"], env, region)["WebACLs"]:
        found.append({"kind": "firewall", "name": firewall["Name"], "leaving": False,
                      "delete": ["wafv2", "delete-web-acl", "--scope", "REGIONAL", "--name", firewall["Name"], "--id", firewall["Id"], "--lock-token", firewall["LockToken"]]})
    return found


def remaining(production, security):
    platforms = platform(production)
    clusters = any(item["kind"] == "cluster" for item in platforms)
    balancers = any(item["kind"] == "load balancer" for item in platforms)
    left = [(item, production) for item in [*platforms, *servers(production, own_account=True)]]
    left += [(item, security) for item in servers(security, own_account=False)]
    for item, _ in left:
        if (item["kind"] == "node" and clusters) or (item["kind"] == "firewall" and balancers):
            item["leaving"] = True
    return left


def elsewhere(production):
    return [f"{item['kind']} {item['name']} in {region}" for region in OTHER_REGIONS for item in [*platform(production, region), *servers(production, True, region)]]


def remove(item, env):
    result = call(["aws", *item["delete"], "--region", REGION, "--output", "json"], env=env)
    if result.returncode == 0 or any(code in result.stderr for code in GONE):
        return True
    lines = result.stderr.strip().splitlines()
    print(f"not yet: {item['kind']} {item['name']}: {redact(lines[-1])[:200] if lines else 'no reason given'}", flush=True)
    return False


def off(production, security, minutes=OFF_MINUTES, wait=20):
    deadline = time.monotonic() + minutes * 60
    asked = {}
    while True:
        try:
            left = remaining(production, security)
            strangers = [] if left else elsewhere(production)
        except SwitchError as error:
            if time.monotonic() > deadline:
                raise SwitchError(f"After {minutes} minutes AWS still cannot say what is left: {error}") from None
            print(f"asking again: {error}", flush=True)
            time.sleep(wait)
            continue
        if strangers:
            raise SwitchError(f"{TITLE} is gone, but its account is charged by the hour in a region it does not use: " + ", ".join(strangers))
        if not left:
            print(f"Nothing in {TITLE} is charged by the hour")
            return
        if all(item["delete"] is None for item, _ in left):
            raise SwitchError("No rule removes " + ", ".join(f"{item['kind']} {item['name']}" for item, _ in left))
        if time.monotonic() > deadline:
            raise SwitchError(f"After {minutes} minutes these are still there: " + ", ".join(f"{item['kind']} {item['name']}" for item, _ in left))
        for item, env in left:
            key = (item["kind"], item["name"])
            if item["leaving"] or item["delete"] is None or time.monotonic() - asked.get(key, float("-inf")) < 300:
                continue
            if remove(item, env):
                asked[key] = time.monotonic()
                print(f"removing {item['kind']} {item['name']}", flush=True)
        time.sleep(wait)


def switch_off():
    accounts = {name: os.environ[f"TF_VAR_{name}_account_id"] for name in (ACCOUNT, "security")}
    off(*[persist(lambda: assume(accounts[name], "off")) for name in (ACCOUNT, "security")])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Switch OrvessaPay's production environment on and off")
    sub = parser.add_subparsers(dest="command", required=True)
    variables = sub.add_parser("variables", help="Turn the allowlist and the build machine's address into a Terraform variables file")
    variables.add_argument("--out", required=True)
    variables.add_argument("--runner", default="", help="Address of the build machine; left out when its access is taken away")
    build = sub.add_parser("apply", help="Build the free part, then the part charged by the hour")
    build.add_argument("--variables", required=True)
    build.add_argument("--only-free", action="store_true", help="Stop before anything charged by the hour")
    closing = sub.add_parser("lock-down", help="Take the build machine's access away")
    closing.add_argument("--variables", required=True)
    sub.add_parser("save-state", help="Save the state Terraform could not save, with fresh credentials")
    shipping_app = sub.add_parser("release", help="Put the Android app this zone ships in its release bucket and check what the bucket holds")
    shipping_app.add_argument("apk")
    signing = sub.add_parser("signing-key", help="Write the key that signs the Android app, made once and kept as a SecureString parameter, to a private folder")
    signing.add_argument("--out", required=True)
    describe = sub.add_parser("settings", help="Write what the cluster deployment needs to know, secrets included, to a private file")
    describe.add_argument("--images", required=True)
    describe.add_argument("--out", required=True)
    shipping = sub.add_parser("monitoring", help="Write the address and passwords of Elastic Security to a private file")
    shipping.add_argument("--out", required=True)
    access = sub.add_parser("cluster-access", help="Write a kubeconfig for the build role")
    access.add_argument("--out", required=True)
    waiting = sub.add_parser("wait", help="Before switching on or off, let the opposite workflow finish what it is doing")
    waiting.add_argument("before", choices=["on", "off"])
    start = sub.add_parser("started", help="Say whether the build job of a workflow run ever began")
    start.add_argument("--run", required=True)
    removal = sub.add_parser("off", help="Delete everything that is charged by the hour and wait until it is gone")
    removal.add_argument("--session-of", help="The Zone C on run whose session ends; a later successful switch-on keeps the zone for its own session")
    args = parser.parse_args(argv)
    try:
        if args.command == "variables":
            write_variables(args.out, os.environ.get("LAB_ALLOWLIST", ""), args.runner)
        elif args.command == "apply":
            apply(args.variables, args.only_free)
        elif args.command == "lock-down":
            lock_down(args.variables)
        elif args.command == "save-state":
            save_state()
        elif args.command == "release":
            release(args.apk)
        elif args.command == "signing-key":
            signing_key(args.out)
        elif args.command == "settings":
            settings(args.out, args.images)
        elif args.command == "monitoring":
            monitoring(args.out)
        elif args.command == "cluster-access":
            cluster_access(args.out)
        elif args.command == "wait":
            wait_before(args.before)
        elif args.command == "started":
            print(f"on={'true' if started(args.run) else 'false'}")
        elif args.session_of and superseded(args.session_of):
            summarize(f"A later switch-on built {TITLE} again and started its own session, so nothing was removed; {TITLE} stays on until that session ends.")
        else:
            switch_off()
            summarize(f"{TITLE} is off.")
    except SwitchError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
