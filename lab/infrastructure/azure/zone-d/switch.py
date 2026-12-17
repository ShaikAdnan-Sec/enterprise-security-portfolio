import argparse
import hashlib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[3]
PLATFORM_GROUP = "rg-orvessa-europe-platform"
RUNNING_GROUP = "rg-orvessa-europe-running"
RUNNER_RULE = "github-runner"
LOAD_MINUTES = 45
BACKEND_REGION = "ap-southeast-5"
STATE = "azure/zone-d.tfstate"
WAITING_STEP = "Let a build that is under way finish"
PUBLISHED = "published"
MANAGEMENT = "https://management.azure.com"
HEADLINE = re.compile(r"^[\s│╷╵]*Error: (.+)")
LOCATION = re.compile(r"^[\s│╷╵]*with ([a-z_]+)\.[\w.\[\]\"-]+,")
REASON = re.compile(r"ERROR CODE: ([A-Za-z]{3,60})|unexpected status (\d{3})|StatusCode[=:] ?(\d{3})|Code[=:] ?\"([A-Za-z]{3,60})\"|with error: ([A-Za-z]{3,60}):")
UNKNOWN = "no known reason"
AUDIT_SETTING = "azurerm_monitor_diagnostic_setting.database_audit"
FREE = ("main.tf", "network.tf")
DECLARED = re.compile(r'^resource "(\w+)" "(\w+)"', re.MULTILINE)
TERRAFORMS_OWN = {"Invalid value for variable", "No value for required variable", "Error acquiring the state lock", "Failed to query available provider packages",
                  "Failed to install provider", "Backend initialization required", "Provider produced inconsistent result after apply", "Instance cannot be destroyed"}
OFF_MINUTES = 45
DIAGNOSTICS = "providers/Microsoft.Insights/diagnosticSettings/logs-to-sentinel?api-version=2021-05-01-preview"
ORDER = [
    {
        "microsoft.compute/virtualmachines": "2024-07-01",
        "microsoft.network/bastionhosts": "2024-05-01",
        "microsoft.network/privateendpoints": "2024-05-01",
        "microsoft.network/privatednszones/virtualnetworklinks": "2020-06-01",
        "microsoft.web/sites": "2023-12-01",
    },
    {
        "microsoft.compute/disks": "2024-03-02",
        "microsoft.network/networkinterfaces": "2024-05-01",
        "microsoft.network/privatednszones": "2020-06-01",
        "microsoft.network/publicipaddresses": "2024-05-01",
        "microsoft.web/serverfarms": "2023-12-01",
    },
]
REMOVED_WITH_THEIR_PARENT = {"microsoft.compute/virtualmachines/extensions"}


class SwitchError(Exception):
    pass


def call(command, cwd=None):
    executable = shutil.which(command[0]) or command[0]
    return subprocess.run([executable, *command[1:]], cwd=cwd, text=True, capture_output=True, encoding="utf-8", errors="replace")


def addresses(text):
    found = []
    for item in re.split(r"[\s,]+", text.strip()):
        try:
            address = ipaddress.IPv4Address(item.removesuffix("/32"))
        except ValueError:
            raise SwitchError("LAB_ALLOWLIST must hold single IPv4 addresses separated by commas") from None
        if not address.is_global:
            raise SwitchError("LAB_ALLOWLIST holds an address that is not public")
        found.append(f"{address}/32")
    return sorted(set(found))


def write_variables(selection, out, allowlist):
    out = Path(out).resolve()
    if out.is_relative_to(REPOSITORY):
        raise SwitchError("The variables must be written outside the repository")
    chosen = json.loads(Path(selection).read_text(encoding="utf-8"))
    if chosen["zone"] != "D":
        raise SwitchError("The selection is for another zone")
    descriptor = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"allowlist": addresses(allowlist), "enabled_variants": chosen["enabled"]}, f)
    print("Variables written; the selection is not shown")


def explain(output):
    found, places = [], []
    for line in output.splitlines():
        if match := HEADLINE.match(line):
            reasons = [next(filter(None, groups)) for groups in REASON.findall(match[1])]
            if "already exists" in match[1].lower():
                reasons.append("already exists")
            known = match[1].strip() if match[1].strip() in TERRAFORMS_OWN else " ".join(dict.fromkeys(reasons))
            found.append(known or UNKNOWN)
            places.append("")
        elif found and (match := LOCATION.match(line)):
            places[-1] = f", in a resource of type {match[1]}"
        elif found:
            for reason in (next(filter(None, groups)) for groups in REASON.findall(line)):
                if reason not in found[-1]:
                    found[-1] = reason if found[-1] == UNKNOWN else f"{found[-1]} {reason}"
    return list(dict.fromkeys(f"failed: {item}{place}" for item, place in zip(found, places)))


def quiet_terraform(arguments, what):
    result = call(["terraform", *arguments], cwd=HERE)
    if result.returncode != 0:
        for line in explain(result.stdout + "\n" + result.stderr):
            print(line, file=sys.stderr)
        raise SwitchError(f"{what} failed; only error codes and resource types are shown, because the rest could reveal the sealed draw")


def aws(arguments):
    result = call(["aws", *arguments, "--output", "text"])
    if result.returncode != 0:
        raise SwitchError(result.stderr.strip())
    return result.stdout.strip()


def clear_stale_lock(bucket):
    listed = aws(["s3api", "list-objects-v2", "--bucket", bucket, "--prefix", f"{STATE}.tflock", "--region", BACKEND_REGION, "--query", "length(Contents || `[]`)"])
    if listed != "0":
        lock = json.loads(aws(["s3", "cp", f"s3://{bucket}/{STATE}.tflock", "-", "--region", BACKEND_REGION]))
        quiet_terraform(["force-unlock", "-force", lock["ID"]], "Removing the lock of an interrupted build")
        print("Removed the lock an interrupted build left behind")


def init():
    account = aws(["sts", "get-caller-identity", "--query", "Account"])
    key = aws(["kms", "describe-key", "--key-id", "alias/orvessa-lab-tfstate", "--region", BACKEND_REGION, "--query", "KeyMetadata.Arn"])
    quiet_terraform(["init", "-input=false", "-no-color", f"-backend-config=bucket=orvessa-lab-tfstate-{account}", f"-backend-config=region={BACKEND_REGION}",
                     "-backend-config=encrypt=true", f"-backend-config=kms_key_id={key}", "-backend-config=use_lockfile=true"], "Terraform init")
    clear_stale_lock(f"orvessa-lab-tfstate-{account}")


def free_resources():
    return [f"-target={kind}.{name}" for file in FREE for kind, name in DECLARED.findall((HERE / file).read_text(encoding="utf-8"))]


def adopt_audit_setting(variables):
    recorded = call(["terraform", "state", "list", AUDIT_SETTING], cwd=HERE)
    if AUDIT_SETTING in recorded.stdout.split():
        return False
    subscription = os.environ["TF_VAR_subscription_id"]
    database = (f"/subscriptions/{subscription}/resourceGroups/{PLATFORM_GROUP}/providers/Microsoft.Sql/servers/"
                f"sql-orvessa-europe-{suffix(subscription)}/databases/master")
    found = call(["az", "rest", "--method", "get", "--url", f"{MANAGEMENT}{database}/providers/Microsoft.Insights/diagnosticSettings/audit-to-sentinel?api-version=2021-05-01-preview"])
    if found.returncode != 0:
        return False
    quiet_terraform(["import", "-input=false", "-no-color", f"-var-file={Path(variables).resolve()}", AUDIT_SETTING, f"{database}|audit-to-sentinel"],
                    "Adopting the audit setting Azure created")
    print("Adopted the database's audit setting, which Azure had created and reported as failed")
    return True


def apply(variables):
    init()
    command = ["apply", "-auto-approve", "-input=false", "-no-color", f"-var-file={Path(variables).resolve()}"]
    adopt_audit_setting(variables)
    try:
        quiet_terraform([*command, *free_resources()], "Building the part that is free")
    except SwitchError:
        if not adopt_audit_setting(variables):
            raise
        quiet_terraform([*command, *free_resources()], "Building the part that is free")
    print("The part that is kept is in place; the part charged by the hour starts now")
    quiet_terraform(command, "Building the part charged by the hour")
    print("Zone D is built")


def save_state():
    unsaved = HERE / "errored.tfstate"
    if not unsaved.exists():
        print("Terraform saved its state itself")
        return
    init()
    quiet_terraform(["state", "push", str(unsaved)], "Saving the state after a failed save")
    unsaved.unlink()
    print("The state was saved on the second attempt")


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
    return bool(unfinished_jobs("zone-d.yml", "on"))


def removing():
    steps = [step for job in unfinished_jobs("zone-d-off.yml", "off") for step in job.get("steps", [])]
    return any(step["name"] == WAITING_STEP and step["status"] == "completed" for step in steps)


def wait_for(condition, minutes, wait=60):
    deadline = time.monotonic() + minutes * 60
    while time.monotonic() < deadline:
        try:
            if not condition():
                return True
            print("waiting for the other workflow")
        except SwitchError as error:
            print(f"{error}; asking again")
        time.sleep(wait)
    return False


def wait_before(action):
    if action == "off":
        if not wait_for(building, 125):
            print("Switching off without waiting any longer")
    elif not wait_for(removing, 60):
        raise SwitchError("A switch-off has not finished; run this again later")


def started(run):
    try:
        jobs = [job for job in github(f"runs/{run}/jobs")["jobs"] if job["name"] == "on"]
        return any(job.get("steps") for job in jobs)
    except SwitchError:
        return True


def azure(arguments):
    result = call(["az", *arguments, "--only-show-errors"])
    if result.returncode != 0:
        raise SwitchError(result.stderr.strip() or f"az {arguments[0]} failed")
    return result.stdout


def remaining(group):
    listed = json.loads(azure(["resource", "list", "--resource-group", group, "--output", "json"]))
    return [item for item in listed if item["type"].lower() not in REMOVED_WITH_THEIR_PARENT]


def delete(url):
    result = call(["az", "rest", "--method", "delete", "--url", url, "--only-show-errors"])
    if result.returncode != 0 and "NotFound" not in result.stderr:
        print(f"not yet: {result.stderr.strip().splitlines()[-1][:200] if result.stderr.strip() else 'no reason given'}")
        return False
    return True


def off(group=RUNNING_GROUP, minutes=OFF_MINUTES, wait=15):
    deadline = time.monotonic() + minutes * 60
    asked = {}
    while True:
        left = remaining(group)
        if not left:
            print(f"{group} is empty: nothing in Zone D is charged by the hour")
            return
        known = [(item, tier[item["type"].lower()]) for tier in ORDER for item in left if item["type"].lower() in tier]
        unknown = [item for item in left if not any(item["type"].lower() in tier for tier in ORDER)]
        if not known:
            raise SwitchError("No rule removes " + ", ".join(f"{item['type']} {item['name']}" for item in unknown))
        if time.monotonic() > deadline:
            raise SwitchError(f"After {minutes} minutes {len(left)} resources are still there: " + ", ".join(item["name"] for item in left))
        first = next(tier for tier in ORDER if any(item["type"].lower() in tier for item, _ in known))
        for item, version in known:
            if item["type"].lower() not in first or time.monotonic() - asked.get(item["id"], float("-inf")) < 300:
                continue
            if item["type"].lower() == "microsoft.web/sites" and not delete(f"{MANAGEMENT}{item['id']}/{DIAGNOSTICS}"):
                continue
            if delete(f"{MANAGEMENT}{item['id']}?api-version={version}"):
                asked[item["id"]] = time.monotonic()
                print(f"removing {item['type']} {item['name']}")
        time.sleep(wait)


def suffix(subscription):
    return hashlib.sha256(subscription.encode()).hexdigest()[:8]


def names(subscription):
    ending = suffix(subscription)
    return {"storage": f"storvessaeu{ending}"} | {app: f"app-orvessa-{app}-{ending}" for app in ("settlement", "installer", "bank")}


def listed(arguments):
    return set(json.loads(azure([*arguments, "--output", "json"])))


def existing(arguments):
    return listed([*arguments, "--query", "[].name"])


def targets(subscription):
    named = names(subscription)
    storage = [named["storage"]] if named["storage"] in existing(["storage", "account", "list", "--resource-group", PLATFORM_GROUP]) else []
    built = existing(["webapp", "list", "--resource-group", RUNNING_GROUP])
    return storage, [named[app] for app in ("settlement", "installer", "bank") if named[app] in built]


def open_access(subscription, address):
    host = addresses(address)[0].removesuffix("/32")
    storage, apps = targets(subscription)
    for account in storage:
        azure(["storage", "account", "network-rule", "add", "--resource-group", PLATFORM_GROUP, "--account-name", account, "--ip-address", host])
    for app in apps:
        azure(["webapp", "config", "access-restriction", "add", "--resource-group", RUNNING_GROUP, "--name", app,
               "--rule-name", RUNNER_RULE, "--action", "Allow", "--ip-address", f"{host}/32", "--priority", "300"])
    print(f"The runner may reach {len(storage) + len(apps)} addresses until the job ends")


def close_access(subscription, address):
    host = addresses(address)[0].removesuffix("/32")
    storage, apps = targets(subscription)
    for account in storage:
        call(["az", "storage", "account", "network-rule", "remove", "--resource-group", PLATFORM_GROUP, "--account-name", account, "--ip-address", host])
    for app in apps:
        call(["az", "webapp", "config", "access-restriction", "remove", "--resource-group", RUNNING_GROUP, "--name", app, "--rule-name", RUNNER_RULE])
    left = [account for account in storage
            if host in listed(["storage", "account", "network-rule", "list", "--resource-group", PLATFORM_GROUP, "--account-name", account, "--query", "ipRules[].ipAddressOrRange"])]
    left += [app for app in apps
             if RUNNER_RULE in listed(["webapp", "config", "access-restriction", "show", "--resource-group", RUNNING_GROUP, "--name", app, "--query", "ipSecurityRestrictions[].name"])]
    if left:
        raise SwitchError("The runner can still reach " + ", ".join(left))
    print("The runner's access is removed")


def retried(action, attempts=12, wait=15):
    for attempt in range(1, attempts + 1):
        try:
            return action()
        except SwitchError:
            if attempt == attempts:
                raise
            time.sleep(wait)


def publish(account, data):
    access = ["--account-name", account, "--auth-mode", "key"]
    found = retried(lambda: json.loads(azure(["storage", "blob", "exists", *access, "--container-name", "onboarding", "--name", PUBLISHED])))
    if found["exists"]:
        print("The settlement history is already in storage")
        return
    marker = Path(data) / PUBLISHED
    marker.write_text("complete\n", encoding="utf-8")
    for container in ("captures", "onboarding"):
        azure(["storage", "blob", "delete-batch", *access, "--source", container, "--output", "none"])
        azure(["storage", "blob", "upload-batch", *access, "--destination", container, "--source", str(Path(data) / container), "--overwrite", "true", "--output", "none"])
    azure(["storage", "blob", "upload", *access, "--container-name", "onboarding", "--name", PUBLISHED, "--file", str(marker), "--output", "none"])
    print("The settlement history is in storage")


def stage(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.status, response.read(200).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read(200).decode("utf-8", "replace")
    except (urllib.error.URLError, OSError):
        return 0, "no answer"


def load(subscription, data, minutes=LOAD_MINUTES, wait=20):
    named = names(subscription)
    publish(named["storage"], data)
    azure(["webapp", "start", "--resource-group", RUNNING_GROUP, "--name", named["installer"]])
    deadline = time.monotonic() + minutes * 60
    shown, restarted = "", False
    while time.monotonic() < deadline:
        code, text = stage(f"https://{named['installer']}.azurewebsites.net/stage")
        seen = text if text in ("starting", "waiting for the onboarding files", "loading", "ready", "failed") else f"not serving yet ({code})"
        if seen != shown:
            print(f"installer: {seen}")
            shown = seen
        if seen == "ready":
            azure(["webapp", "stop", "--resource-group", RUNNING_GROUP, "--name", named["installer"]])
            print("The installer has finished and is stopped")
            return
        if seen == "failed":
            if restarted:
                raise SwitchError("The installer failed twice; its log is in Sentinel")
            azure(["webapp", "restart", "--resource-group", RUNNING_GROUP, "--name", named["installer"]])
            restarted, shown = True, ""
            time.sleep(60)
        time.sleep(wait)
    raise SwitchError(f"The installer did not finish within {minutes} minutes")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Switch Orvessa Europe on and off without showing the sealed draw")
    sub = parser.add_subparsers(dest="command", required=True)
    variables = sub.add_parser("variables", help="Turn the sealed selection and the allowlist into a Terraform variables file")
    variables.add_argument("--selection", required=True)
    variables.add_argument("--out", required=True)
    build = sub.add_parser("apply", help="Build Zone D; Terraform's own output is never shown")
    build.add_argument("--variables", required=True)
    sub.add_parser("save-state", help="Save the state Terraform could not save, with fresh credentials")
    waiting = sub.add_parser("wait", help="Before switching on or off, let the opposite workflow finish what it is doing")
    waiting.add_argument("before", choices=["on", "off"])
    start = sub.add_parser("started", help="Say whether the build job of a workflow run ever began")
    start.add_argument("--run", required=True)
    access = sub.add_parser("access", help="Let the runner reach storage and the applications, and take that away again")
    access.add_argument("action", choices=["open", "close"])
    access.add_argument("--address", required=True)
    loading = sub.add_parser("load", help="Publish the synthetic history, wait for the installer and stop it")
    loading.add_argument("--data", required=True)
    sub.add_parser("off", help="Delete everything that is charged by the hour and wait until it is gone")
    args = parser.parse_args(argv)
    try:
        if args.command == "variables":
            write_variables(args.selection, args.out, os.environ.get("LAB_ALLOWLIST", ""))
        elif args.command == "apply":
            apply(args.variables)
        elif args.command == "save-state":
            save_state()
        elif args.command == "wait":
            wait_before(args.before)
        elif args.command == "started":
            print(f"on={'true' if started(args.run) else 'false'}")
        elif args.command == "access":
            (open_access if args.action == "open" else close_access)(os.environ["ARM_SUBSCRIPTION_ID"], args.address)
        elif args.command == "load":
            load(os.environ["ARM_SUBSCRIPTION_ID"], args.data)
        else:
            off()
    except SwitchError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
