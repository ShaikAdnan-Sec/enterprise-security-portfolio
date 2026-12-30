import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGION = "ap-southeast-5"
SWITCH = "monitoring"
TAG = [f"Name=tag:lab-switch,Values={SWITCH}"]
ACCOUNT = re.compile(r"\b\d{12}\b")
STATE = "aws/monitoring.tfstate"
LOCK_MINUTES = 180
SERVER = "orvessa-monitoring-siem"
READY = "test \"$(docker inspect --format '{{.State.Status}} {{.State.ExitCode}}' orvessa-monitoring-setup-1 2>/dev/null)\" = 'exited 0' && echo ready || echo starting"
OPEN = ("queued", "requested", "waiting", "pending", "in_progress")
RELOAD = "PATH=$PATH:/snap/bin /opt/monitoring/start.sh >/dev/null 2>&1 && grep -c '^READER_ROLE=' /opt/monitoring/.env || echo 0"
ARRIVED = r"""set -euo pipefail
password="$(grep '^ELASTIC_PASSWORD=' /opt/monitoring/.env | cut -d= -f2-)"
curl -sS --fail --cacert /opt/monitoring/certificates/ca.pem --resolve siem.orvessa.example:9200:127.0.0.1 --user "elastic:$password" \
  --header 'Content-Type: application/json' 'https://siem.orvessa.example:9200/logs-*-NAMESPACE/_search?ignore_unavailable=true&allow_no_indices=true' \
  --data '{"size": 0, "query": {"range": {"@timestamp": {"gte": "SINCE"}}}, "aggs": {"datasets": {"terms": {"field": "data_stream.dataset", "size": 50}, "aggs": {"hosts": {"terms": {"field": "host.name", "size": 20}}}}, "codes": {"terms": {"field": "event.code", "size": 200}}, "parsed": {"filter": {"bool": {"filter": [{"term": {"data_stream.dataset": "system.security"}}, {"term": {"event.category": "authentication"}}]}}}}}' \
  | python3 -c 'import json, sys; found = json.load(sys.stdin)["aggregations"]; print(json.dumps({"datasets": {d["key"]: {h["key"]: h["doc_count"] for h in d["hosts"]["buckets"]} for d in found["datasets"]["buckets"]}, "codes": {c["key"]: c["doc_count"] for c in found["codes"]["buckets"]}, "parsed": found["parsed"]["doc_count"]}, separators=(",", ":")))'
"""
EXPECTED = {"datasets": ["system.security", "system.system", "windows.directory_service"], "codes": ["4720", "4769", "5136"]}


class SwitchError(Exception):
    pass


def redact(text):
    return ACCOUNT.sub("<account>", text)


def call(command, env=None, cwd=None):
    result = subprocess.run(command, capture_output=True, text=True, env=env, cwd=cwd)
    if result.returncode:
        raise SwitchError(f"{' '.join(command[:3])} failed: {redact(result.stderr.strip())[-600:]}")
    return result.stdout


def aws(arguments, env=None):
    output = call(["aws", *arguments, "--region", REGION, "--output", "json"], env=env)
    return json.loads(output) if output.strip() else {}


def account():
    return os.environ["AWS_SECURITY_ACCOUNT_ID"]


def assume(kind):
    credentials = aws(["sts", "assume-role", "--role-arn", f"arn:aws:iam::{account()}:role/lab-monitoring-{kind}", "--role-session-name", f"monitoring-{kind}"])["Credentials"]
    env = dict(os.environ)
    env.update(AWS_ACCESS_KEY_ID=credentials["AccessKeyId"], AWS_SECRET_ACCESS_KEY=credentials["SecretAccessKey"], AWS_SESSION_TOKEN=credentials["SessionToken"])
    return env


def write_private(out, text):
    path = Path(out)
    path.touch(mode=0o600, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def addresses(text):
    found = [part.strip() for part in text.split(",") if part.strip()]
    return [part if "/" in part else f"{part}/32" for part in found]


def variables(out):
    allowlist = addresses(os.environ.get("LAB_ALLOWLIST", ""))
    if not allowlist:
        raise SwitchError("LAB_ALLOWLIST is empty: give the environment of the job that switches the platform on its own copy of the secret")
    write_private(out, json.dumps({"security_account_id": account(), "allowlist": allowlist}))


def terraform(arguments):
    result = subprocess.run(["terraform", *arguments], cwd=HERE, capture_output=True, text=True)
    print(redact(result.stdout[-6000:]))
    if result.returncode:
        raise SwitchError("Terraform failed: " + redact(result.stderr.strip())[-1500:])


def init():
    management = aws(["sts", "get-caller-identity"])["Account"]
    key = aws(["kms", "describe-key", "--key-id", "alias/orvessa-lab-tfstate"])["KeyMetadata"]["Arn"]
    bucket = f"orvessa-lab-tfstate-{management}"
    terraform(["init", "-input=false", "-no-color", f"-backend-config=bucket={bucket}", f"-backend-config=region={REGION}", "-backend-config=encrypt=true",
               f"-backend-config=kms_key_id={key}", "-backend-config=use_lockfile=true"])
    clear_stale_lock(bucket)


def stale(lock, now=None):
    try:
        created = time.mktime(time.strptime(lock["Created"][:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
    except (KeyError, TypeError, ValueError):
        return False
    return (now or time.time()) - created > LOCK_MINUTES * 60


def clear_stale_lock(bucket):
    listed = aws(["s3api", "list-objects-v2", "--bucket", bucket, "--prefix", f"{STATE}.tflock"])
    if not listed.get("Contents"):
        return
    lock = json.loads(call(["aws", "s3", "cp", f"s3://{bucket}/{STATE}.tflock", "-", "--region", REGION]))
    if stale(lock):
        terraform(["force-unlock", "-force", lock["ID"]])


def apply(variables_file):
    init()
    terraform(["apply", "-auto-approve", "-input=false", "-no-color", "-compact-warnings", "-lock-timeout=20m", f"-var-file={Path(variables_file).resolve()}"])


def server(env):
    found = aws(["ec2", "describe-instances", "--filters", f"Name=tag:Name,Values={SERVER}", "Name=instance-state-name,Values=pending,running"], env=env)
    instances = [i["InstanceId"] for r in found.get("Reservations", []) for i in r["Instances"]]
    if len(instances) != 1:
        raise SwitchError(f"Expected one monitoring server running, found {len(instances)}")
    return instances[0]


def answer(instance, script, env, minutes=5):
    command = aws(["ssm", "send-command", "--instance-ids", instance, "--document-name", "AWS-RunShellScript",
                   "--parameters", json.dumps({"commands": [script]}), "--comment", "Monitoring platform check"], env=env)["Command"]["CommandId"]
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        time.sleep(10)
        try:
            result = aws(["ssm", "get-command-invocation", "--command-id", command, "--instance-id", instance], env=env)
        except SwitchError as error:
            if "InvocationDoesNotExist" in str(error):
                continue
            raise
        if result["Status"] == "Success":
            return result["StandardOutputContent"].strip().splitlines()[-1]
        if result["Status"] in ("Failed", "Cancelled", "TimedOut"):
            return ""
    return ""


def wait(minutes=30, env=None):
    env = env or assume("build")
    started = time.time()
    deadline = started + minutes * 60
    instance = server(env)
    while True:
        try:
            if answer(instance, READY, env) == "ready":
                print(f"Elastic Security is set up after {round((time.time() - started) / 60)} minutes")
                return
        except SwitchError as error:
            if "InvalidInstanceId" not in str(error):
                raise
        if time.time() > deadline:
            raise SwitchError(f"Elastic Security was not set up within {minutes} minutes")
        time.sleep(30)


def reload(minutes=10):
    env = assume("build")
    wait(env=env)
    instance = server(env)
    deadline = time.time() + minutes * 60
    while True:
        if answer(instance, RELOAD, env) not in ("", "0"):
            print("The monitoring platform has read every zone's sources and collects them")
            return
        if time.time() > deadline:
            raise SwitchError(f"The monitoring platform did not take up the zones' sources within {minutes} minutes")
        time.sleep(30)


def shipping(out):
    env = assume("build")
    value = lambda name: aws(["ssm", "get-parameter", "--name", f"/orvessa-monitoring/{name}", "--with-decryption"], env=env)["Parameter"]["Value"]
    write_private(out, json.dumps({"shipper_user": "shipper-zone-a", "shipper_password": value("zone-a-shipper"), "authority": value("authority")}))


def short(host):
    return host.lower().split(".")[0]


def missing(found, hosts):
    datasets = {name: {short(host) for host, count in by_host.items() if count} for name, by_host in found.get("datasets", {}).items()}
    gaps = [f"{dataset} from {host}" for dataset in EXPECTED["datasets"] for host in hosts if host not in datasets.get(dataset, set())]
    gaps += [f"event {code}" for code in EXPECTED["codes"] if not found.get("codes", {}).get(code)]
    if not found.get("parsed"):
        gaps.append("Security events parsed by the system package")
    return gaps


def arrived(since, hosts, namespace="orvessa", minutes=20):
    env = assume("build")
    instance = server(env)
    script = ARRIVED.replace("NAMESPACE", namespace).replace("SINCE", since)
    deadline = time.time() + minutes * 60
    while True:
        line = answer(instance, script, env)
        found = json.loads(line) if line.startswith("{") else {}
        gaps = missing(found, hosts)
        if not gaps:
            for dataset in EXPECTED["datasets"]:
                print(f"pass  {dataset} from {', '.join(hosts)}")
            for code in EXPECTED["codes"]:
                print(f"pass  event {code}")
            print("pass  Security events parsed by the system package")
            return
        if time.time() > deadline:
            raise SwitchError(f"Not in Elastic Security after {minutes} minutes: " + ", ".join(gaps))
        time.sleep(30)


SESSION_JOBS = ("session", "time-is-up")


def github(url, token, tries=3):
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt == tries - 1:
                raise SwitchError(f"GitHub could not say which runs are under way, so the monitoring platform stays on: {error}") from None
            time.sleep(10)


def using(workflows, token, repository, current, scheduled=False):
    for workflow in workflows:
        runs = github(f"https://api.github.com/repos/{repository}/actions/workflows/{workflow}/runs?per_page=30", token)["workflow_runs"]
        for run in runs:
            if run["status"] not in OPEN or str(run["id"]) == str(current):
                continue
            jobs = github(f"{run['jobs_url']}?per_page=50", token)["jobs"]
            if any(job["status"] == "in_progress" for job in jobs):
                return f"{workflow} is building"
            if not scheduled and any(job["name"] in SESSION_JOBS and job["status"] in ("waiting", "queued", "in_progress") for job in jobs):
                return f"{workflow} holds its zone on in a session"
    return None


def remaining(env):
    instances = aws(["ec2", "describe-instances", "--filters", *TAG, "Name=instance-state-name,Values=pending,running,stopping,stopped"], env=env)
    volumes = aws(["ec2", "describe-volumes", "--filters", *TAG], env=env)
    return {
        "instances": [i["InstanceId"] for r in instances.get("Reservations", []) for i in r["Instances"]],
        "volumes": [v["VolumeId"] for v in volumes.get("Volumes", []) if v["State"] == "available"],
    }


def off(unless_on=(), minutes=20, building_minutes=60):
    scheduled = os.environ.get("GITHUB_EVENT_NAME") == "schedule"
    asking = lambda: using(unless_on, os.environ["GH_TOKEN"], os.environ["GITHUB_REPOSITORY"], os.environ.get("GITHUB_RUN_ID", ""), scheduled) if unless_on else None
    patience = time.time() + building_minutes * 60
    while (reason := asking()):
        if not scheduled or "building" not in reason or time.time() > patience:
            print(f"The monitoring platform stays on, because {reason}")
            return
        print(f"Waiting, because {reason}")
        time.sleep(60)
    env = assume("off")
    deadline = time.time() + minutes * 60
    while True:
        left = remaining(env)
        if not any(left.values()):
            print("Nothing of the monitoring platform charged by the hour is left")
            return
        if time.time() > deadline:
            raise SwitchError("Still left after the switch-off: " + ", ".join(f"{len(v)} {k}" for k, v in left.items() if v))
        if left["instances"]:
            reason = asking()
            if reason:
                print(f"The switch-off stops, because {reason}")
                return
            aws(["ec2", "terminate-instances", "--instance-ids", *left["instances"]], env=env)
            aws(["ec2", "wait", "instance-terminated", "--instance-ids", *left["instances"]], env=env)
        for volume in left["volumes"]:
            aws(["ec2", "delete-volume", "--volume-id", volume], env=env)
        time.sleep(15)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Switch the monitoring platform on and off.")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("variables").add_argument("--out", required=True)
    sub.add_parser("apply").add_argument("--variables", required=True)
    sub.add_parser("wait")
    sub.add_parser("reload", help="Read every zone's sources again and start the collector, after a zone has added its own")
    sub.add_parser("shipping").add_argument("--out", required=True)
    logs = sub.add_parser("logs")
    logs.add_argument("--since", required=True, help="Time the build began, as ISO 8601 in UTC")
    logs.add_argument("--hosts", required=True, help="Short names of the servers whose logs must have arrived, comma-separated")
    off_parser = sub.add_parser("off")
    off_parser.add_argument("--unless-on", default="", help="Workflows of other zones, comma-separated; while one of them has a run under way the platform stays on")
    args = parser.parse_args(argv)
    try:
        if args.action == "variables":
            variables(args.out)
        elif args.action == "apply":
            apply(args.variables)
        elif args.action == "wait":
            wait()
        elif args.action == "reload":
            reload()
        elif args.action == "shipping":
            shipping(args.out)
        elif args.action == "logs":
            arrived(args.since, [short(host) for host in args.hosts.split(",") if host])
        else:
            off([name for name in args.unless_on.split(",") if name])
    except SwitchError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
