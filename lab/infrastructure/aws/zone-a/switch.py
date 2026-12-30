import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGION = "ap-southeast-5"
SWITCH = "zone-a"
TAG = [f"Name=tag:lab-switch,Values={SWITCH}"]
ACCOUNT = re.compile(r"\b\d{12}\b")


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


def assume(role_arn, name="zone-a-switch"):
    credentials = aws(["sts", "assume-role", "--role-arn", role_arn, "--role-session-name", name])["Credentials"]
    env = dict(os.environ)
    env.update(AWS_ACCESS_KEY_ID=credentials["AccessKeyId"], AWS_SECRET_ACCESS_KEY=credentials["SecretAccessKey"], AWS_SESSION_TOKEN=credentials["SessionToken"])
    return env


def write_private(out, text):
    path = Path(out)
    path.touch(mode=0o600, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def variables(out):
    values = {"zone_a_account_id": os.environ["AWS_ZONE_A_ACCOUNT_ID"], "image_account_id": os.environ["AWS_IMAGE_ACCOUNT_ID"], "security_account_id": os.environ["AWS_SECURITY_ACCOUNT_ID"]}
    write_private(out, json.dumps(values))


def terraform(arguments):
    result = subprocess.run(["terraform", *arguments], cwd=HERE, capture_output=True, text=True)
    print(redact(result.stdout[-6000:]))
    if result.returncode:
        raise SwitchError("Terraform failed: " + redact(result.stderr.strip())[-1500:])


STATE = "aws/zone-a.tfstate"
LOCK_MINUTES = 180


def init():
    account = aws(["sts", "get-caller-identity"])["Account"]
    key = aws(["kms", "describe-key", "--key-id", "alias/orvessa-lab-tfstate"])["KeyMetadata"]["Arn"]
    bucket = f"orvessa-lab-tfstate-{account}"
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
    if not stale(lock):
        raise SwitchError("Another build holds the Zone A state lock; run this again when it has finished")
    terraform(["force-unlock", "-force", lock["ID"]])


def apply(variables_file):
    init()
    terraform(["apply", "-auto-approve", "-input=false", "-no-color", "-compact-warnings", f"-var-file={Path(variables_file).resolve()}"])


def outputs():
    return {name: value["value"] for name, value in json.loads(call(["terraform", "output", "-json"], cwd=HERE)).items()}


def inventory(out, manifest):
    found = outputs()
    hosts = {}
    for name, instance in found["controllers"].items():
        partner = "10.10.20.10" if name == "dc01" else "10.10.10.10"
        own = "10.10.10.10" if name == "dc01" else "10.10.20.10"
        hosts[name] = {"ansible_host": instance, "dns_order": [partner, own]}
    document = {"controllers": {"hosts": hosts, "vars": {
        "ansible_connection": "community.aws.aws_ssm", "ansible_shell_type": "powershell", "ansible_aws_ssm_region": REGION,
        "ansible_aws_ssm_bucket_name": found["transfer_bucket"], "ansible_aws_ssm_timeout": 3600, "aws_region": REGION, "forest_secret": found["forest_secret"],
        "manifest": str(Path(manifest).resolve()),
    }}}
    write_private(out, json.dumps(document))


CHECK = r"""
$ErrorActionPreference = 'Stop'
Import-Module ActiveDirectory
$domain = Get-ADDomain
$root = "OU=Orvessa,$($domain.DistinguishedName)"
$aceOf = { param($dn, $principal) (Get-Acl -Path "AD:$dn").Access | Where-Object { $_.IdentityReference -eq "$($domain.NetBIOSName)\$principal" } | ForEach-Object { $_.ActiveDirectoryRights.ToString() } }
$leads = (Get-ADGroup -Identity 'GG-ORV-Infrastructure-Leads').DistinguishedName
foreach ($attempt in 1..30) { if (@(& $aceOf $leads 'GG-ORV-Helpdesk-Operators') -match 'GenericAll') { break }; Start-Sleep -Seconds 20 }
$users = @(Get-ADUser -Filter * -SearchBase "OU=Users,$root").Count
foreach ($attempt in 1..40) { $replicated = @(Get-ADUser -Filter * -SearchBase "OU=Users,$root" -Server "DC02.$($domain.DNSRoot)").Count; if ($replicated -eq $users) { break }; Start-Sleep -Seconds 15 }
$llmnr = (Get-ItemProperty -Path 'HKLM:\Software\Policies\Microsoft\Windows NT\DNSClient' -Name EnableMulticast -ErrorAction SilentlyContinue).EnableMulticast
$netbios = @(Get-CimInstance -ClassName Win32_NetworkAdapterConfiguration -Filter 'IPEnabled = True' | Where-Object TcpipNetbiosOptions -ne 2).Count -eq 0
[pscustomobject]@{
  forest = (Get-ADForest).ForestMode.ToString(); domain = $domain.DomainMode.ToString()
  controllers = @(Get-ADDomainController -Filter * | ForEach-Object { $_.Name } | Sort-Object)
  replication_failures = @(Get-ADReplicationFailure -Target $domain.DNSRoot -Scope Domain).Count
  users = $users
  users_on_dc02 = $replicated
  enabled_users = @(Get-ADUser -Filter 'Enabled -eq $true' -SearchBase "OU=Users,$root").Count
  groups = @(Get-ADGroup -Filter * -SearchBase $root).Count
  spn_never_expires = @(Get-ADUser -Filter 'ServicePrincipalName -like "*"' -SearchBase $root -Properties PasswordNeverExpires | Where-Object PasswordNeverExpires).Count
  no_preauth = @(Get-ADUser -Filter 'DoesNotRequirePreAuth -eq $true' -SearchBase $root).Count
  leads_in_domain_admins = [bool](Get-ADGroupMember -Identity 'Domain Admins' | Where-Object Name -eq 'GG-ORV-Infrastructure-Leads')
  helpdesk_on_adminsdholder = @(& $aceOf "CN=AdminSDHolder,CN=System,$($domain.DistinguishedName)" 'GG-ORV-Helpdesk-Operators')
  helpdesk_on_leads = @(& $aceOf $leads 'GG-ORV-Helpdesk-Operators')
  service_desk_on_servers = @(& $aceOf "OU=Servers,$root" 'GG-ORV-DEPT-ITS')
  llmnr_off = ($llmnr -eq 0)
  netbios_off = $netbios
  protected_users = @(Get-ADGroupMember -Identity 'Protected Users' | ForEach-Object SamAccountName | Sort-Object)
  recycle_bin = [bool](Get-ADOptionalFeature -Filter "Name -eq 'Recycle Bin Feature'").EnabledScopes
} | ConvertTo-Json -Compress
"""


TRANSIENT = ("InvalidInstanceId", "InvocationDoesNotExist", "Throttling", "RequestLimitExceeded", "gave no answer", "ended Failed", "ended TimedOut", "ended Cancelled")


def transient(error):
    return any(mark in str(error) for mark in TRANSIENT)


def run_on(instance, script, minutes=10):
    command = aws(["ssm", "send-command", "--instance-ids", instance, "--document-name", "AWS-RunPowerShellScript",
                   "--parameters", json.dumps({"commands": [script]}), "--comment", "Zone A live check"])["Command"]["CommandId"]
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        time.sleep(10)
        try:
            result = aws(["ssm", "get-command-invocation", "--command-id", command, "--instance-id", instance])
        except SwitchError as error:
            if transient(error):
                continue
            raise
        if result["Status"] in ("Success", "Failed", "Cancelled", "TimedOut"):
            if result["Status"] != "Success":
                raise SwitchError(f"The check on {instance} ended {result['Status']}: {redact(result.get('StandardErrorContent', ''))[-600:]}")
            return json.loads(result["StandardOutputContent"].strip().splitlines()[-1])
    raise SwitchError(f"The check on {instance} gave no answer within {minutes} minutes")


UP = "[pscustomobject]@{ up = $true; name = $env:COMPUTERNAME } | ConvertTo-Json -Compress"
BOOTED = "[pscustomobject]@{ booted = [DateTimeOffset]::new((Get-CimInstance Win32_OperatingSystem).LastBootUpTime).ToUnixTimeSeconds(); name = $env:COMPUTERNAME } | ConvertTo-Json -Compress"


def probe(instance, script, deadline):
    while True:
        try:
            return run_on(instance, script, minutes=max(1, min(5, (deadline - time.time()) / 60)))
        except SwitchError as error:
            if not transient(error) or time.time() > deadline:
                raise
            time.sleep(20)


def registered(instances, minutes=20):
    started = time.time()
    deadline = started + minutes * 60
    time.sleep(60)
    for instance in instances:
        probe(instance, UP, deadline)
    print(f"{len(instances)} domain controllers answer Session Manager after {round((time.time() - started) / 60)} minutes")


def controllers(inventory_file):
    return json.loads(Path(inventory_file).read_text(encoding="utf-8"))["controllers"]["hosts"]


def wait(inventory_file):
    registered([host["ansible_host"] for host in controllers(inventory_file).values()])


def restart(inventory_file, names, minutes=20):
    hosts = controllers(inventory_file)
    instances = [hosts[name]["ansible_host"] for name in names]
    started = time.time()
    deadline = started + minutes * 60
    before = {instance: probe(instance, BOOTED, deadline)["booted"] for instance in instances}
    requested = time.time()
    aws(["ec2", "reboot-instances", "--instance-ids", *instances])
    for instance in instances:
        while True:
            time.sleep(30)
            try:
                booted = probe(instance, BOOTED, deadline)["booted"]
            except SwitchError as error:
                if transient(error):
                    raise SwitchError(f"{instance} did not come back from its restart within {minutes} minutes") from error
                raise
            if booted != before[instance] and booted >= requested - 120:
                break
            if time.time() > deadline:
                raise SwitchError(f"{instance} did not come back from its restart within {minutes} minutes")
    print(f"{', '.join(names)} restarted and answer Session Manager after {round((time.time() - started) / 60)} minutes")


AUDIT_POLICY = HERE.parents[2] / "directory" / "audit-policy.csv"
AUDITED = r"""
$ErrorActionPreference = 'Stop'
gpupdate.exe /target:computer /force | Out-Null
$settings = @{}
auditpol.exe /get /category:* /r | ConvertFrom-Csv | ForEach-Object { $settings[$_.'Subcategory GUID'.ToLowerInvariant()] = $_.'Inclusion Setting' }
$lsa = (Get-ItemProperty -Path 'HKLM:\System\CurrentControlSet\Control\Lsa' -Name SCENoApplyLegacyAuditPolicy -ErrorAction SilentlyContinue).SCENoApplyLegacyAuditPolicy
$command = (Get-ItemProperty -Path 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Policies\System\Audit' -Name ProcessCreationIncludeCmdLine_Enabled -ErrorAction SilentlyContinue).ProcessCreationIncludeCmdLine_Enabled
[pscustomobject]@{ subcategories = $settings; subcategories_win = ($lsa -eq 1); command_lines = ($command -eq 1); name = $env:COMPUTERNAME } | ConvertTo-Json -Compress
"""


def audit_policy():
    import csv
    with AUDIT_POLICY.open(encoding="ascii", newline="") as policy:
        return {row["Subcategory GUID"].lower(): row["Inclusion Setting"] for row in csv.DictReader(policy)}


def audit_gaps(found, expected):
    gaps = [guid for guid, setting in expected.items() if found.get("subcategories", {}).get(guid) != setting]
    gaps += [name for name in ("subcategories_win", "command_lines") if not found.get(name)]
    return gaps


def audited(inventory_file, minutes=15):
    expected = audit_policy()
    deadline = time.time() + minutes * 60
    for name, host in controllers(inventory_file).items():
        while True:
            gaps = audit_gaps(probe(host["ansible_host"], AUDITED, deadline), expected)
            if not gaps:
                print(f"pass  {name} audits as the policy says")
                break
            if time.time() > deadline:
                raise SwitchError(f"{name} does not audit as the policy says after {minutes} minutes: {len(gaps)} settings differ")
            time.sleep(30)


def expectations(manifest):
    users = [u for u in manifest["users"]]
    return {
        "forest": "Windows2025Forest", "domain": "Windows2025Domain", "controllers": ["DC01", "DC02"], "replication_failures": 0,
        "users": len(users), "enabled_users": sum(1 for u in users if u["enabled"]),
        "spn_never_expires": sum(1 for s in manifest["services"] if s["spn"] and s["never_expires"]),
        "no_preauth": len(manifest["no_preauth"]), "leads_in_domain_admins": True, "llmnr_off": manifest["llmnr_and_netbios_hardened"],
        "netbios_off": manifest["llmnr_and_netbios_hardened"], "recycle_bin": True,
    }


EXTRA_CHECKS = ["groups", "replicated to DC02", "protected_users", "SC-03 GenericAll of the helpdesk (adminsdholder)", "SC-03 GenericAll of the helpdesk (leads)", "SC-81 CreateChild of the service desk"]


def judge(found, manifest):
    failures = [name for name, expected in expectations(manifest).items() if found.get(name) != expected]
    if found.get("groups", 0) < len(manifest["groups"]):
        failures.append("groups")
    if found.get("users_on_dc02") != found.get("users"):
        failures.append("replicated to DC02")
    if set(found.get("protected_users", [])) != set(manifest["protected_users"]):
        failures.append("protected_users")
    for place in ("helpdesk_on_adminsdholder", "helpdesk_on_leads"):
        if not any("GenericAll" in right for right in found.get(place, [])):
            failures.append(f"SC-03 GenericAll of the helpdesk ({place.split('_on_')[1]})")
    if not any("CreateChild" in right for right in found.get("service_desk_on_servers", [])):
        failures.append("SC-81 CreateChild of the service desk")
    return failures


def check(manifest_file, inventory_file):
    manifest = json.loads(Path(manifest_file).read_text(encoding="utf-8"))
    controller = json.loads(Path(inventory_file).read_text(encoding="utf-8"))["controllers"]["hosts"]["dc01"]["ansible_host"]
    found = run_on(controller, CHECK, minutes=30)
    failures = judge(found, manifest)
    for name in [*expectations(manifest), *EXTRA_CHECKS]:
        print(f"{'FAIL' if name in failures else 'pass'}  {name}")
    if failures:
        raise SwitchError(f"{len(failures)} check(s) failed")
    print("The forest, both domain controllers, the directory, the SPN half of SC-01, SC-03, SC-07, SC-81 and the drawn conditions are as built")


def remaining(env):
    instances = aws(["ec2", "describe-instances", "--filters", *TAG, "Name=instance-state-name,Values=pending,running,stopping,stopped"], env=env)
    secrets = aws(["secretsmanager", "list-secrets", "--filters", "Key=tag-key,Values=lab-switch", f"Key=tag-value,Values={SWITCH}"], env=env)
    volumes = aws(["ec2", "describe-volumes", "--filters", *TAG], env=env)
    addresses = aws(["ec2", "describe-addresses", "--filters", *TAG], env=env)
    return {
        "instances": [i["InstanceId"] for r in instances.get("Reservations", []) for i in r["Instances"]],
        "secrets": [s["ARN"] for s in secrets.get("SecretList", [])],
        "volumes": [v["VolumeId"] for v in volumes.get("Volumes", []) if v["State"] == "available"],
        "addresses": [a["AllocationId"] for a in addresses.get("Addresses", [])],
    }


def off(role_arn, minutes=20):
    env = assume(role_arn, "zone-a-off")
    deadline = time.time() + minutes * 60
    while True:
        left = remaining(env)
        if not any(left.values()):
            print("Nothing of Zone A charged by the hour is left")
            return
        if time.time() > deadline:
            raise SwitchError("Still left after the switch-off: " + ", ".join(f"{len(v)} {k}" for k, v in left.items() if v))
        if left["instances"]:
            aws(["ec2", "terminate-instances", "--instance-ids", *left["instances"]], env=env)
            aws(["ec2", "wait", "instance-terminated", "--instance-ids", *left["instances"]], env=env)
        for secret in left["secrets"]:
            aws(["secretsmanager", "delete-secret", "--secret-id", secret, "--force-delete-without-recovery"], env=env)
        for volume in left["volumes"]:
            aws(["ec2", "delete-volume", "--volume-id", volume], env=env)
        for address in left["addresses"]:
            aws(["ec2", "release-address", "--allocation-id", address], env=env)
        time.sleep(15)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Switch Zone A on and off, and check it on AWS.")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("variables").add_argument("--out", required=True)
    sub.add_parser("apply").add_argument("--variables", required=True)
    inventory_parser = sub.add_parser("inventory")
    inventory_parser.add_argument("--out", required=True)
    inventory_parser.add_argument("--manifest", required=True)
    check_parser = sub.add_parser("check")
    check_parser.add_argument("--manifest", required=True)
    check_parser.add_argument("--inventory", required=True)
    sub.add_parser("off").add_argument("--role", required=True)
    sub.add_parser("wait").add_argument("--inventory", required=True)
    sub.add_parser("audited").add_argument("--inventory", required=True)
    restart_parser = sub.add_parser("restart")
    restart_parser.add_argument("--inventory", required=True)
    restart_parser.add_argument("hosts", nargs="+", choices=["dc01", "dc02"])
    args = parser.parse_args(argv)
    try:
        if args.action == "variables":
            variables(args.out)
        elif args.action == "apply":
            apply(args.variables)
        elif args.action == "inventory":
            inventory(args.out, args.manifest)
        elif args.action == "check":
            check(args.manifest, args.inventory)
        elif args.action == "wait":
            wait(args.inventory)
        elif args.action == "audited":
            audited(args.inventory)
        elif args.action == "restart":
            restart(args.inventory, args.hosts)
        else:
            off(args.role)
    except SwitchError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
