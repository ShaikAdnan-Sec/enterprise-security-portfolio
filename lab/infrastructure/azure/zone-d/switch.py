import argparse
import datetime
import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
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
LOCK_MINUTES = 125
OFF_WORKFLOWS = ("zone-d-off.yml", "zone-d-session.yml", "zone-d.yml")
PUBLISHED = "published"
MANAGEMENT = "https://management.azure.com"
HEADLINE = re.compile(r"^[\s│╷╵]*Error: (.+)")
LOCATION = re.compile(r"^[\s│╷╵]*with ([a-z_]+)\.[\w.\[\]\"-]+,")
REASON = re.compile(r"ERROR CODE: ([A-Za-z]{3,60})|unexpected status (\d{3})|StatusCode[=:] ?(\d{3})|Code[=:] ?\"([A-Za-z]{3,60})\"|with error: ([A-Za-z]{3,60}):")
UNKNOWN = "no known reason"
AUDIT_SETTING = "azurerm_monitor_diagnostic_setting.database_audit"
AUDIT_DELAYS = (2, 4, 8, 16, 30)
AUDIT_NAME = "audit-to-sentinel"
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
        if not abandoned(lock):
            raise SwitchError("Another build holds the state lock; run this again when it has finished")
        quiet_terraform(["force-unlock", "-force", lock["ID"]], "Removing the lock of an interrupted build")
        print("Removed the lock an interrupted build left behind")


def abandoned(lock, now=None):
    if lock.get("Who", "").rpartition("@")[2] == socket.gethostname():
        return True
    try:
        created = datetime.datetime.fromisoformat(lock["Created"][:19]).replace(tzinfo=datetime.timezone.utc)
    except (KeyError, TypeError, ValueError):
        return False
    return (now or datetime.datetime.now(datetime.timezone.utc)) - created > datetime.timedelta(minutes=LOCK_MINUTES)


def init():
    account = aws(["sts", "get-caller-identity", "--query", "Account"])
    key = aws(["kms", "describe-key", "--key-id", "alias/orvessa-lab-tfstate", "--region", BACKEND_REGION, "--query", "KeyMetadata.Arn"])
    quiet_terraform(["init", "-input=false", "-no-color", f"-backend-config=bucket=orvessa-lab-tfstate-{account}", f"-backend-config=region={BACKEND_REGION}",
                     "-backend-config=encrypt=true", f"-backend-config=kms_key_id={key}", "-backend-config=use_lockfile=true"], "Terraform init")
    clear_stale_lock(f"orvessa-lab-tfstate-{account}")


def free_resources():
    return [f"-target={kind}.{name}" for file in FREE for kind, name in DECLARED.findall((HERE / file).read_text(encoding="utf-8"))]


def audit_recorded():
    state = call(["terraform", "state", "list", "-no-color"], cwd=HERE)
    if state.returncode:
        if state.stderr.strip().startswith("No state file was found!"):
            return False
        raise SwitchError("Cannot check the audit setting in Terraform state")
    return AUDIT_SETTING in state.stdout.split()


def audit_present(database, workspace):
    url = f"{MANAGEMENT}{database}/providers/Microsoft.Insights/diagnosticSettings/{AUDIT_NAME}?api-version=2021-05-01-preview"
    for delay in (*AUDIT_DELAYS, None):
        found = call(["az", "rest", "--method", "get", "--url", url, "--only-show-errors", "--output", "json"])
        if not found.returncode:
            try:
                setting = json.loads(found.stdout)
                properties = setting["properties"]
                if (setting["name"] == AUDIT_NAME and properties["workspaceId"].casefold() == workspace.casefold()
                        and any(log.get("enabled") is True and log.get("category") == "SQLSecurityAuditEvents" for log in properties["logs"])):
                    return True
            except (ValueError, KeyError, TypeError, AttributeError):
                pass
            raise SwitchError("Cannot verify the existing SQL audit setting and its destination")
        error = found.stderr
        if re.search(r'\bNot Found\b|\b404\b', error) and re.search(r'"code"\s*:\s*"(?:ResourceNotFound|ParentResourceNotFound|DiagnosticSettingNotFound|NotFound)"', error):
            return False
        if not (re.search(r"\b(?:Conflict|409)\b", error) and re.search(r'"code"\s*:\s*"InvalidAuthenticationToken"', error)):
            raise SwitchError("Cannot determine whether the SQL audit setting exists")
        if delay is None:
            raise SwitchError("SQL audit read still failed with 409 InvalidAuthenticationToken")
        time.sleep(delay)


def audit_conflict(message):
    if not re.search(r"\b(?:unexpected status|StatusCode[=:])\s*409\b", message):
        return False
    codes = re.findall(r'(?:with error:\s*|["\']code["\']\s*:\s*["\']|Code[=:]\s*")([\w.]+)', message)
    if codes:
        return set(codes) == {"InvalidAuthenticationToken"}
    return True


def audit_diagnostic(error):
    if error.get("address"):
        return error["address"] == AUDIT_SETTING
    text = f"{error.get('summary', '')} {error.get('detail', '')}".casefold()
    return f'"{AUDIT_NAME}"' in text and '/databases/master"' in text and "monitor diagnostic" in text


def adopt_audit_setting(variables):
    subscription = os.environ["TF_VAR_subscription_id"]
    group = f"/subscriptions/{subscription}/resourceGroups/{PLATFORM_GROUP}/providers"
    database = f"{group}/Microsoft.Sql/servers/sql-orvessa-europe-{suffix(subscription)}/databases/master"
    workspace = f"{group}/Microsoft.OperationalInsights/workspaces/log-orvessa-europe"
    if audit_recorded() or not audit_present(database, workspace):
        return False
    for delay in (*AUDIT_DELAYS, None):
        result = call(["terraform", "import", "-input=false", "-no-color", f"-var-file={Path(variables).resolve()}",
                       AUDIT_SETTING, f"{database}|{AUDIT_NAME}"], cwd=HERE)
        if not result.returncode:
            print("Adopted the existing SQL audit setting")
            return True
        output = result.stdout + "\n" + result.stderr
        if (not audit_conflict(output) or sum(bool(HEADLINE.match(line)) for line in output.splitlines()) != 1
                or not (AUDIT_NAME in output and "/databases/master" in output.casefold())):
            raise SwitchError("Cannot import the SQL audit setting")
        if delay is None:
            raise SwitchError("SQL audit import still failed with 409 InvalidAuthenticationToken")
        time.sleep(delay)
        if audit_recorded():
            return True


def apply_stage(command, variables, free):
    for delay in (*AUDIT_DELAYS, None):
        result = call(["terraform", "apply", "-json", *command], cwd=HERE)
        if not result.returncode:
            return
        try:
            events = [json.loads(line) for line in result.stdout.splitlines()]
            errors = [event["diagnostic"] for event in events if event.get("type") == "diagnostic" and event["diagnostic"]["severity"] == "error"]
            started = any(event["type"].startswith("apply_") or event["type"] == "change_summary" for event in events)
            output = "\n".join(f"Error: {d['summary']}\n  with {d.get('address', '')},\n{d.get('detail', '')}" for d in errors)
        except (ValueError, KeyError, TypeError, AttributeError):
            errors, output = [], result.stdout
        if delay is not None and not result.stderr.strip() and len(errors) == 1 and audit_diagnostic(errors[0]):
            if not started and audit_conflict(output):
                time.sleep(delay)
                continue
            if free and started and (audit_conflict(output) or "already exists" in output.lower()) and adopt_audit_setting(variables):
                continue
        for line in explain(output + "\n" + result.stderr):
            print(line, file=sys.stderr)
        raise SwitchError("Building the free part failed" if free else "Building the hourly resources failed")


def apply(variables):
    init()
    command = ["-auto-approve", "-input=false", "-no-color", f"-var-file={Path(variables).resolve()}"]
    adopt_audit_setting(variables)
    apply_stage([*command, *free_resources()], variables, free=True)
    print("The part that is kept is in place; the part charged by the hour starts now")
    apply_stage(command, variables, free=False)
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
    steps = [step for workflow in OFF_WORKFLOWS for job in unfinished_jobs(workflow, "off") for step in job.get("steps", [])]
    return any(step["name"] == WAITING_STEP and step["status"] == "completed" for step in steps)


def superseded(run):
    try:
        later = [item for item in github("workflows/zone-d.yml/runs?per_page=20")["workflow_runs"] if item["id"] > int(run)]
    except SwitchError:
        return False
    return any(item["status"] == "completed" and item["conclusion"] == "success" for item in later)


def summarize(text):
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(text + "\n")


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
    removal = sub.add_parser("off", help="Delete everything that is charged by the hour and wait until it is gone")
    removal.add_argument("--session-of", help="The Zone D on run whose session ends; a later switch-on keeps the zone for its own session")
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
        elif args.session_of and superseded(args.session_of):
            summarize("A later switch-on built Zone D again and started its own session, so nothing was removed; Zone D stays on until that session ends.")
        else:
            off()
            summarize("Zone D is off.")
    except SwitchError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
