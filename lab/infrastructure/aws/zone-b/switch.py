import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGION = "ap-southeast-5"
SWITCH = "zone-b"
TAG = [f"Name=tag:lab-switch,Values={SWITCH}"]
ACCOUNT = re.compile(r"\b\d{12}\b")
STATE = "aws/zone-b.tfstate"
LOCK_MINUTES = 180
LINK_ROLE = "lab-zone-a-sendera-link"
CORP_SECRET = "orvessa-zone-a/forest-administrator"
CORP_BUCKET = "orvessa-zone-a-transfer-"
FROZEN_IMAGE = "orvessa-windows-server-2025-20261229"
SDC01 = "10.20.10.10/32"
PROBE = "trust-probe"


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


def credentials_of(role_arn, name):
    return aws(["sts", "assume-role", "--role-arn", role_arn, "--role-session-name", name])["Credentials"]


def env_of(credentials):
    env = dict(os.environ)
    env.update(AWS_ACCESS_KEY_ID=credentials["AccessKeyId"], AWS_SECRET_ACCESS_KEY=credentials["SecretAccessKey"], AWS_SESSION_TOKEN=credentials["SessionToken"])
    return env


def assume(role_arn, name="zone-b-switch"):
    return env_of(credentials_of(role_arn, name))


def link_role():
    return f"arn:aws:iam::{os.environ['AWS_ZONE_A_ACCOUNT_ID']}:role/{LINK_ROLE}"


def zone_role():
    return f"arn:aws:iam::{os.environ['AWS_ZONE_B_ACCOUNT_ID']}:role/lab-zone-b-build"


def zone_env():
    if ":assumed-role/lab-zone-b-build/" in aws(["sts", "get-caller-identity"])["Arn"]:
        return dict(os.environ)
    return assume(zone_role())


def write_private(out, text):
    path = Path(out)
    path.touch(mode=0o600, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def variables(out):
    values = {"zone_b_account_id": os.environ["AWS_ZONE_B_ACCOUNT_ID"], "zone_a_account_id": os.environ["AWS_ZONE_A_ACCOUNT_ID"], "image_account_id": os.environ["AWS_IMAGE_ACCOUNT_ID"]}
    write_private(out, json.dumps(values))


def terraform(arguments):
    result = subprocess.run(["terraform", *arguments], cwd=HERE, capture_output=True, text=True)
    print(redact(result.stdout[-6000:]))
    if result.returncode:
        raise SwitchError("Terraform failed: " + redact(result.stderr.strip())[-1500:])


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
        raise SwitchError("Another build holds the Zone B state lock; run this again when it has finished")
    terraform(["force-unlock", "-force", lock["ID"]])


def apply(variables_file):
    init()
    terraform(["apply", "-auto-approve", "-input=false", "-no-color", "-compact-warnings", f"-var-file={Path(variables_file).resolve()}"])


def outputs():
    return {name: value["value"] for name, value in json.loads(call(["terraform", "output", "-json"], cwd=HERE)).items()}


TRANSIENT = ("InvalidInstanceId", "InvocationDoesNotExist", "Throttling", "RequestLimitExceeded", "gave no answer", "ended Failed", "ended TimedOut", "ended Cancelled")


def transient(error):
    return any(mark in str(error) for mark in TRANSIENT)


def run_on(instance, script, minutes=10, env=None):
    command = aws(["ssm", "send-command", "--instance-ids", instance, "--document-name", "AWS-RunPowerShellScript",
                   "--parameters", json.dumps({"commands": [script]}), "--comment", "Zone B live check"], env=env)["Command"]["CommandId"]
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        time.sleep(10)
        try:
            result = aws(["ssm", "get-command-invocation", "--command-id", command, "--instance-id", instance], env=env)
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


def probe(instance, script, deadline, env=None):
    while True:
        try:
            return run_on(instance, script, minutes=max(1, min(5, (deadline - time.time()) / 60)), env=env)
        except SwitchError as error:
            if not transient(error) or time.time() > deadline:
                raise
            time.sleep(20)


def corp(env=None):
    env = assume(link_role(), "zone-b-link") if env is None else env
    found = aws(["ec2", "describe-instances", "--filters", "Name=tag:Name,Values=DC01", "Name=instance-state-name,Values=running"], env=env)
    instances = [i["InstanceId"] for r in found.get("Reservations", []) for i in r["Instances"]]
    if len(instances) != 1:
        raise SwitchError("Zone A is not on: switch Zone A on first, and Zone B while it runs")
    try:
        probe(instances[0], UP, time.time() + 5 * 60, env=env)
    except SwitchError as error:
        raise SwitchError("DC01 does not answer Session Manager: switch Zone A on first, and Zone B while it runs") from error
    groups = aws(["ec2", "describe-security-groups", "--filters", "Name=group-name,Values=orvessa-zone-a-controllers"], env=env).get("SecurityGroups", [])
    admitted = [rule for group in groups for rule in group.get("IpPermissions", []) if rule.get("FromPort") == 88 and any(r.get("CidrIp") == SDC01 for r in rule.get("IpRanges", []))]
    if not admitted:
        raise SwitchError("Zone A's domain controllers do not admit SDC01: switch Zone A on again from this commit first")
    buckets = [b["Name"] for b in aws(["s3api", "list-buckets", "--prefix", CORP_BUCKET], env=env).get("Buckets", [])]
    if len(buckets) != 1:
        raise SwitchError("Zone A's transfer bucket was not found")
    return {"dc01": instances[0], "bucket": buckets[0]}


def corp_on():
    corp()
    print("Zone A is on and DC01 answers Session Manager")


def inventory(out, manifest):
    found = outputs()
    credentials = credentials_of(link_role(), "zone-b-link")
    link = corp(env_of(credentials))
    keys = {"link_access_key": credentials["AccessKeyId"], "link_secret_key": credentials["SecretAccessKey"], "link_session_token": credentials["SessionToken"]}
    corp_password = "{{ lookup('amazon.aws.secretsmanager_secret', corp_secret, region=aws_region, access_key=link_access_key, secret_key=link_secret_key, session_token=link_session_token) }}"
    sendera_password = "{{ lookup('amazon.aws.secretsmanager_secret', forest_secret, region=aws_region) }}"
    probe_password = "{{ lookup('amazon.aws.secretsmanager_secret', probe_secret, region=aws_region) }}"
    ssm = {"ansible_connection": "community.aws.aws_ssm", "ansible_shell_type": "powershell", "ansible_aws_ssm_region": REGION, "ansible_aws_ssm_timeout": 3600}
    sdc01 = {**ssm, "ansible_host": found["sdc01"], "ansible_aws_ssm_bucket_name": found["transfer_bucket"],
             "admin_user": "SENDERA\\Administrator", "admin_password": sendera_password, "visitor_user": f"{PROBE}@corp.orvessa.internal", "visitor_password": probe_password,
             "visitor_netbios": "ORVESSA", "remote_forest": "corp.orvessa.internal", "remote_masters": "10.10.10.10,10.10.20.10", "sid_history": "no"}
    dc01 = {**ssm, "ansible_host": link["dc01"], "ansible_aws_ssm_bucket_name": link["bucket"], "ansible_aws_ssm_access_key_id": credentials["AccessKeyId"],
            "ansible_aws_ssm_secret_access_key": credentials["SecretAccessKey"], "ansible_aws_ssm_session_token": credentials["SessionToken"],
            "admin_user": "ORVESSA\\Administrator", "admin_password": corp_password, "visitor_user": f"{PROBE}@sendera.local", "visitor_password": probe_password,
            "visitor_netbios": "SENDERA", "remote_forest": "sendera.local", "remote_masters": "10.20.10.10", "sid_history": "yes"}
    document = {
        "all": {"vars": {"aws_region": REGION, "forest_secret": found["secrets"]["forest"], "trust_secret": found["secrets"]["trust"],
                         "local_admin_secret": found["secrets"]["local-administrator"], "probe_secret": found["secrets"]["probe"], "probe_account": PROBE, "probe_password": probe_password, "corp_secret": CORP_SECRET, "manifest": str(Path(manifest).resolve()), **keys}},
        "sendera": {"hosts": {"sdc01": sdc01}},
        "corp": {"hosts": {"dc01": dc01}},
        "controllers": {"hosts": {"sdc01": {}}},
        "trust": {"hosts": {"sdc01": {}, "dc01": {}}},
    }
    write_private(out, json.dumps(document))


def hosts(inventory_file):
    document = json.loads(Path(inventory_file).read_text(encoding="utf-8"))
    return {**document["sendera"]["hosts"], **document["corp"]["hosts"]}


def registered(instances, minutes=20, env=None):
    started = time.time()
    deadline = started + minutes * 60
    time.sleep(60)
    for instance in instances:
        probe(instance, UP, deadline, env=env)
    print(f"{len(instances)} of Sendera's servers answer Session Manager after {round((time.time() - started) / 60)} minutes")


def wait(inventory_file):
    registered([host["ansible_host"] for host in json.loads(Path(inventory_file).read_text(encoding="utf-8"))["sendera"]["hosts"].values()], env=zone_env())


def came_back(instance, before, requested, deadline, env):
    while time.time() < deadline:
        time.sleep(30)
        try:
            booted = probe(instance, BOOTED, deadline, env=env)["booted"]
        except SwitchError as error:
            if transient(error):
                return False
            raise
        if booted != before and booted >= requested - 120:
            return True
    return False


def diagnostics(instance, env):
    try:
        output = aws(["ec2", "get-console-output", "--instance-id", instance, "--latest"], env=env).get("Output", "")
    except SwitchError as error:
        print(f"no console output: {error}")
        return
    lines = [line.strip() for line in output.splitlines() if "orvessa-diag" in line]
    print(f"{instance}'s own checks from its serial console, newest last:")
    for line in lines[-20:] or ["none were written"]:
        print("  " + redact(re.sub(r"\b\d{1,3}(\.\d{1,3}){3}\b", "<address>", line)))


def restart(inventory_file, names, minutes=12, attempts=2):
    known = json.loads(Path(inventory_file).read_text(encoding="utf-8"))["sendera"]["hosts"]
    pending = [known[name]["ansible_host"] for name in names]
    env = zone_env()
    started = time.time()
    before = {instance: probe(instance, BOOTED, started + minutes * 60, env=env)["booted"] for instance in pending}
    for attempt in range(1, attempts + 1):
        requested = time.time()
        aws(["ec2", "reboot-instances", "--instance-ids", *pending], env=env)
        pending = [instance for instance in pending if not came_back(instance, before[instance], requested, requested + minutes * 60, env)]
        if not pending:
            print(f"{', '.join(names)} restarted and answer Session Manager after {round((time.time() - started) / 60)} minutes")
            return
        print(f"{len(pending)} server(s) did not answer Session Manager {minutes} minutes after restart {attempt} of {attempts}")
    for instance in pending:
        diagnostics(instance, env)
    raise SwitchError(f"{', '.join(pending)} did not come back from {attempts} restarts of {minutes} minutes each")


SENDERA_CHECK = r"""
$ErrorActionPreference = 'Stop'
Import-Module ActiveDirectory
Import-Module GroupPolicy
gpupdate.exe /target:computer /force | Out-Null
$domain = Get-ADDomain
$root = "OU=Sendera,$($domain.DistinguishedName)"
$key = [byte[]] @(0x4e, 0x99, 0x06, 0xe8, 0xfc, 0xb6, 0x6c, 0xc9, 0xfa, 0xf4, 0x93, 0x10, 0x62, 0x0f, 0xfe, 0xe8, 0xf4, 0x96, 0xe8, 0x06, 0xcc, 0x05, 0x79, 0x90, 0x20, 0x9b, 0x09, 0xa4, 0x33, 0xb6, 0x6c, 0x1b)
function Get-Digest([string] $Cpassword) {
  $aes = [System.Security.Cryptography.Aes]::Create(); $aes.Key = $key; $aes.IV = [byte[]]::new(16)
  $cipher = [System.Convert]::FromBase64String($Cpassword + ('=' * ((4 - $Cpassword.Length % 4) % 4)))
  $plain = $aes.CreateDecryptor().TransformFinalBlock($cipher, 0, $cipher.Length)
  $text = [System.Text.Encoding]::Unicode.GetString($plain)
  $sha = [System.Security.Cryptography.SHA256]::Create()
  -join ($sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($text)) | ForEach-Object { $_.ToString('x2') })
}
$policies = "C:\Windows\SYSVOL\domain\Policies"
$gpp = @(Get-ChildItem -Path $policies -Recurse -Filter Groups.xml | ForEach-Object { [xml] (Get-Content -Raw -Path $_.FullName) } | ForEach-Object { $_.Groups.User } | Where-Object { $_.Properties.cpassword })
$readers = @(Get-ChildItem -Path $policies -Recurse -Filter Groups.xml | ForEach-Object { (Get-Acl -Path $_.FullName).Access } | Where-Object { $_.IdentityReference -match 'Authenticated Users' -and $_.FileSystemRights -match 'Read' }).Count
$desktop = Get-GPO -Name 'Sendera Desktop Settings'
$desktopFile = "$policies\{$($desktop.Id)}\Machine\Preferences\Groups\Groups.xml"
$desktopAdmins = (Test-Path $desktopFile) -and ((Get-Content -Raw -Path $desktopFile) -match 'Domain Users')
$machine = Get-GPO -Name 'Sendera Machine Settings'
$extensions = [string] (Get-ADObject -Identity "CN={$($machine.Id)},CN=Policies,CN=System,$($domain.DistinguishedName)" -Properties gPCMachineExtensionNames).gPCMachineExtensionNames
$lsa = (Get-GPRegistryValue -Name 'Sendera Desktop Settings' -Key 'HKLM\System\CurrentControlSet\Control\Lsa' -ValueName RunAsPPL -ErrorAction SilentlyContinue).Value
$signing = (Get-GPRegistryValue -Name 'Sendera Machine Settings' -Key 'HKLM\System\CurrentControlSet\Services\LanmanServer\Parameters' -ValueName RequireSecuritySignature -ErrorAction SilentlyContinue).Value
$lapsPolicy = @(Get-ChildItem -Path $policies -Recurse -Filter Registry.pol | Where-Object { (Select-String -Path $_.FullName -Pattern 'LAPS|AdmPwd' -Encoding Unicode -Quiet) }).Count
$lapsValues = 0
try { $lapsValues = @(Get-ADComputer -Filter * -Properties 'msLAPS-PasswordExpirationTime' | Where-Object { $_.'msLAPS-PasswordExpirationTime' }).Count } catch { $lapsValues = 0 }
$trust = Get-ADTrust -Filter "Name -eq 'corp.orvessa.internal'" -Properties trustAttributes
$version = Get-ItemProperty -Path 'HKLM:\Software\Microsoft\Windows NT\CurrentVersion'
$llmnr = (Get-ItemProperty -Path 'HKLM:\Software\Policies\Microsoft\Windows NT\DNSClient' -Name EnableMulticast -ErrorAction SilentlyContinue).EnableMulticast
$netbios = @(Get-CimInstance -ClassName Win32_NetworkAdapterConfiguration -Filter 'IPEnabled = True' | Where-Object TcpipNetbiosOptions -ne 2).Count -eq 0
[pscustomobject]@{
  forest = (Get-ADForest).ForestMode.ToString(); domain = $domain.DomainMode.ToString(); dns = $domain.DNSRoot; netbios_name = $domain.NetBIOSName
  controllers = @(Get-ADDomainController -Filter * | ForEach-Object { $_.Name } | Sort-Object)
  users = @(Get-ADUser -Filter * -SearchBase "OU=Staff,$root").Count
  enabled_users = @(Get-ADUser -Filter 'Enabled -eq $true' -SearchBase "OU=Staff,$root").Count
  groups = @(Get-ADGroup -Filter * -SearchBase $root).Count
  domain_admins = @(Get-ADGroupMember -Identity 'Domain Admins' | Where-Object objectClass -eq 'user' | ForEach-Object SamAccountName | Where-Object { $_ -ne 'Administrator' } | Sort-Object)
  separate_admins = @(Get-ADUser -Filter "SamAccountName -like 'adm-*'").Count
  trust_direction = [string] $trust.Direction; trust_attributes = [int] $trust.trustAttributes
  corp_located = @(Resolve-DnsName -Name '_ldap._tcp.dc._msdcs.corp.orvessa.internal' -Type SRV -DnsOnly -ErrorAction SilentlyContinue | Where-Object QueryType -eq 'SRV').Count -gt 0
  no_auto_update = ((Get-ItemProperty -Path 'HKLM:\Software\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name NoAutoUpdate -ErrorAction SilentlyContinue).NoAutoUpdate -eq 1)
  update_policy = ((Get-GPRegistryValue -Name 'Sendera Update Settings' -Key 'HKLM\Software\Policies\Microsoft\Windows\WindowsUpdate\AU' -ValueName NoAutoUpdate -ErrorAction SilentlyContinue).Value -eq 1) -and [bool] (Get-GPInheritance -Target $domain.DistinguishedName).GpoLinks.Where({ $_.DisplayName -eq 'Sendera Update Settings' })
  update_server = [bool] (Get-ItemProperty -Path 'HKLM:\Software\Policies\Microsoft\Windows\WindowsUpdate' -Name WUServer -ErrorAction SilentlyContinue).WUServer
  build = "$($version.CurrentBuild).$($version.UBR)"
  agents = @(Get-Service -Name 'Elastic Agent', 'elastic-agent', 'Sysmon', 'Sysmon64', 'SplunkForwarder', 'WinCollect', 'CSFalconService', 'Sense' -ErrorAction SilentlyContinue | Where-Object Status -eq 'Running').Count
  forwarding = [bool] (Get-Item -Path 'HKLM:\Software\Policies\Microsoft\Windows\EventLog\EventForwarding\SubscriptionManager' -ErrorAction SilentlyContinue)
  gpp_extension = ($extensions -match '17D89FEC-5C44-4972-B12D-241CAEF74509'); gpp_passwords = $gpp.Count; gpp_digests = @($gpp | ForEach-Object { Get-Digest $_.Properties.cpassword } | Sort-Object -Unique); gpp_readable = ($readers -gt 0)
  desktop_admins = [bool] $desktopAdmins; lsa_protection = $lsa
  smb_signing_required = $signing
  laps_policies = $lapsPolicy; laps_passwords = $lapsValues
  llmnr_off = ($llmnr -eq 0); netbios_off = $netbios
  recycle_bin = [bool](Get-ADOptionalFeature -Filter "Name -eq 'Recycle Bin Feature'").EnabledScopes
} | ConvertTo-Json -Compress
"""

CORP_CHECK = r"""
$ErrorActionPreference = 'Stop'
Import-Module ActiveDirectory
$trust = Get-ADTrust -Filter "Name -eq 'sendera.local'" -Properties trustAttributes
[pscustomobject]@{
  trust_direction = [string] $trust.Direction; trust_attributes = [int] $trust.trustAttributes
  sendera_located = @(Resolve-DnsName -Name '_ldap._tcp.dc._msdcs.sendera.local' -Type SRV -DnsOnly -ErrorAction SilentlyContinue | Where-Object QueryType -eq 'SRV').Count -gt 0
} | ConvertTo-Json -Compress
"""

FOREST_TRANSITIVE = 0x8
QUARANTINED = 0x4
TREAT_AS_EXTERNAL = 0x40


def digest(password):
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def expectations(manifest):
    users = manifest["users"]
    return {
        "forest": "Windows2025Forest", "domain": "Windows2025Domain", "dns": "sendera.local", "netbios_name": "SENDERA", "controllers": ["SDC01"],
        "users": len(users) + len(manifest["services"]), "enabled_users": sum(1 for u in users if u["enabled"]) + len(manifest["services"]),
        "domain_admins": sorted(manifest["domain_admins"]), "separate_admins": 0, "trust_direction": "BiDirectional", "corp_located": True,
        "no_auto_update": True, "update_policy": True, "update_server": False, "agents": 0, "forwarding": False, "gpp_extension": True, "gpp_passwords": 1, "gpp_readable": True,
        "smb_signing_required": 0, "laps_policies": 0, "laps_passwords": 0, "llmnr_off": manifest["llmnr_and_netbios_hardened"],
        "netbios_off": manifest["llmnr_and_netbios_hardened"], "recycle_bin": True,
    }


LINES = {
    "forest": "forest at the Windows Server 2025 level", "domain": "domain at the Windows Server 2025 level", "dns": "the domain is sendera.local",
    "netbios_name": "its NetBIOS name is SENDERA", "controllers": "SDC01 is the domain's one controller", "users": "every Sendera person and service account in the flat staff OU",
    "enabled_users": "leavers disabled and nobody else", "groups": "all of Sendera's groups", "domain_admins": "SC-100 the two IT staff are Domain Admins with their everyday accounts",
    "separate_admins": "SC-100 no separate admin accounts", "trust_direction": "sendera.local trusts corp.orvessa.internal both ways", "trust_forest": "the trust is a forest trust on Sendera's side",
    "corp_located": "SDC01 finds corp's domain controllers through its conditional forwarder", "corp_direction": "corp.orvessa.internal trusts sendera.local both ways",
    "corp_forest": "the trust is a forest trust on corp's side", "sendera_located": "DC01 finds Sendera's domain controller through its conditional forwarder",
    "sc22": "SC-22 corp's side lets SID history from sendera.local through and is not quarantined", "image": "SC-25 SDC01 runs the frozen image of 2026-12-29",
    "no_auto_update": "SC-25 automatic updates are off on SDC01", "update_policy": "SC-25 the domain's GPO switches automatic updates off", "update_server": "SC-25 no update server is set", "agents": "SC-27 no agent collects SDC01's logs",
    "forwarding": "SC-27 no event forwarding", "gpp_extension": "SC-24 the machines' GPO carries the Preferences extension that applies it", "gpp_passwords": "SC-24 one password in a Group Policy Preferences file", "gpp_readable": "SC-24 every signed-in user can read it",
    "gpp_digest": "SC-23 SC-24 it is the shared local administrator password", "smb_signing_required": "SC-07 member servers are told not to require SMB signing",
    "laps_policies": "SC-23 no LAPS policy", "laps_passwords": "SC-23 no LAPS password in the directory", "llmnr_off": "SC-07 LLMNR is not switched off",
    "netbios_off": "SC-07 NetBIOS name resolution is not switched off", "recycle_bin": "the AD Recycle Bin is on", "sc56": "SC-56 the desktops' settings are as the sealed draw decides",
}


def judge(found, corp_found, manifest, local_password, image):
    failures = [name for name, expected in expectations(manifest).items() if found.get(name) != expected]
    if (found.get("groups") or 0) < len(manifest["groups"]):
        failures.append("groups")
    if not (found.get("trust_attributes") or 0) & FOREST_TRANSITIVE:
        failures.append("trust_forest")
    if corp_found.get("trust_direction") != "BiDirectional":
        failures.append("corp_direction")
    attributes = corp_found.get("trust_attributes") or 0
    if not attributes & FOREST_TRANSITIVE:
        failures.append("corp_forest")
    if not attributes & TREAT_AS_EXTERNAL or attributes & QUARANTINED:
        failures.append("sc22")
    if not corp_found.get("sendera_located"):
        failures.append("sendera_located")
    if not image.startswith(FROZEN_IMAGE):
        failures.append("image")
    if found.get("gpp_digests") != [digest(local_password)]:
        failures.append("gpp_digest")
    admins = manifest["desktop_users_are_local_admins"]
    if found.get("desktop_admins") is not admins or found.get("lsa_protection") != (0 if admins else 1):
        failures.append("sc56")
    return failures


def secret_value(name, env=None):
    return aws(["secretsmanager", "get-secret-value", "--secret-id", name, "--query", "{SecretString: SecretString}"], env=env)["SecretString"]


def image_of(instance, env):
    found = aws(["ec2", "describe-instances", "--instance-ids", instance], env=env)
    image = found["Reservations"][0]["Instances"][0]["ImageId"]
    images = aws(["ec2", "describe-images", "--image-ids", image], env=env).get("Images", [])
    return images[0]["Name"] if images else image


def check(manifest_file, inventory_file):
    manifest = json.loads(Path(manifest_file).read_text(encoding="utf-8"))
    known = hosts(inventory_file)
    found_outputs = outputs()
    env = zone_env()
    found = run_on(known["sdc01"]["ansible_host"], SENDERA_CHECK, minutes=15, env=env)
    corp_found = run_on(known["dc01"]["ansible_host"], CORP_CHECK, minutes=10, env=assume(link_role(), "zone-b-link"))
    failures = judge(found, corp_found, manifest, secret_value(found_outputs["secrets"]["local-administrator"], env=env), image_of(known["sdc01"]["ansible_host"], env))
    for name, line in LINES.items():
        print(f"{'FAIL' if name in failures else 'pass'}  {line}")
    print(f"SDC01 runs Windows build {found.get('build', 'unknown')}")
    if failures:
        raise SwitchError(f"{len(failures)} check(s) failed")
    print("sendera.local, its trust with corp.orvessa.internal and the seeded conditions of B1 are as built")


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
    env = assume(role_arn, "zone-b-off")
    deadline = time.time() + minutes * 60
    while True:
        left = remaining(env)
        if not any(left.values()):
            print("Nothing of Zone B charged by the hour is left")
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
    parser = argparse.ArgumentParser(description="Switch Zone B on and off, and check it on AWS.")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("variables").add_argument("--out", required=True)
    sub.add_parser("apply").add_argument("--variables", required=True)
    sub.add_parser("corp")
    inventory_parser = sub.add_parser("inventory")
    inventory_parser.add_argument("--out", required=True)
    inventory_parser.add_argument("--manifest", required=True)
    check_parser = sub.add_parser("check")
    check_parser.add_argument("--manifest", required=True)
    check_parser.add_argument("--inventory", required=True)
    sub.add_parser("off").add_argument("--role", required=True)
    sub.add_parser("wait").add_argument("--inventory", required=True)
    restart_parser = sub.add_parser("restart")
    restart_parser.add_argument("--inventory", required=True)
    restart_parser.add_argument("hosts", nargs="+", choices=["sdc01"])
    args = parser.parse_args(argv)
    try:
        if args.action == "variables":
            variables(args.out)
        elif args.action == "apply":
            apply(args.variables)
        elif args.action == "corp":
            corp_on()
        elif args.action == "inventory":
            inventory(args.out, args.manifest)
        elif args.action == "check":
            check(args.manifest, args.inventory)
        elif args.action == "wait":
            wait(args.inventory)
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
