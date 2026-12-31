import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
PLAYBOOKS = ROOT / "lab" / "directory" / "ansible"
SWITCH = ROOT / "lab" / "infrastructure" / "aws" / "zone-a" / "switch.py"
CONNECT = ROOT / "lab" / "infrastructure" / "aws" / "zone-a" / "connect.py"
SENDERA_SWITCH = ROOT / "lab" / "infrastructure" / "aws" / "zone-b" / "switch.py"
RUNNER = Path(__file__).resolve().parent / "windows-powershell.ps1"


def tasks_of(tasks):
    for task in tasks:
        yield task
        for part in ("block", "rescue", "always"):
            yield from tasks_of(task.get(part, []))


def server_scripts():
    scripts = {script.name: script.read_text(encoding="utf-8") for script in sorted((ROOT / "lab" / "directory").glob("*.ps1"))}
    spec = importlib.util.spec_from_file_location("zone_a_switch", SWITCH)
    switch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(switch)
    scripts["zone-a-check.ps1"] = switch.CHECK
    scripts["zone-a-booted.ps1"] = switch.BOOTED
    scripts["zone-a-up.ps1"] = switch.UP
    connect = connect_module()
    scripts["zone-a-certificates.ps1"] = connect.CERTIFICATES
    scripts["zone-a-shut.ps1"] = connect.SHUT
    scripts["zone-a-audited.ps1"] = switch.AUDITED
    spec = importlib.util.spec_from_file_location("zone_b_switch", SENDERA_SWITCH)
    sendera = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sendera)
    scripts["zone-b-sendera-check.ps1"] = sendera.SENDERA_CHECK
    scripts["zone-b-corp-check.ps1"] = sendera.CORP_CHECK
    for playbook in sorted(PLAYBOOKS.glob("*.yml")):
        if playbook.stem.startswith("requirements"):
            continue
        for number, task in enumerate(task for play in yaml.safe_load(playbook.read_text(encoding="utf-8")) for task in tasks_of(play["tasks"])):
            module = task.get("ansible.windows.win_powershell")
            if module:
                scripts[f"{playbook.stem}-{number}.ps1"] = module["script"]
    return scripts


def powershell_exe():
    return shutil.which("powershell.exe") or os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")


def plain_environment():
    return {name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"}


def run(script):
    result = subprocess.run([powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], capture_output=True, text=True, env=plain_environment())
    if result.returncode:
        raise SystemExit(f"FAIL  {result.stdout[-800:]}{result.stderr[-800:]}")
    return result.stdout


def switch_module():
    spec = importlib.util.spec_from_file_location("zone_a_switch", SWITCH)
    switch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(switch)
    return switch


def rehearse_run_as(folder):
    directory = ROOT / "lab" / "directory"
    probe = Path(folder, "whoami.ps1")
    probe.write_text("[System.Security.Principal.WindowsIdentity]::GetCurrent().Name\n", encoding="ascii")
    output = run(f"""
$ErrorActionPreference = 'Stop'
$characters = [char[]] 'Aa1!' + [char[]] ([guid]::NewGuid().ToString('N'))
$secure = [System.Security.SecureString]::new()
foreach ($character in $characters) {{ $secure.AppendChar($character) }}
New-LocalUser -Name orvessa-rehearsal -Password $secure -AccountNeverExpires | Out-Null
Add-LocalGroupMember -Group Administrators -Member orvessa-rehearsal
try {{
    $credential = [pscredential]::new("$env:COMPUTERNAME\\orvessa-rehearsal", $secure)
    & '{directory / "invoke-as.ps1"}' -Credential $credential -ScriptPath '{probe}' -Minutes 5
}}
finally {{ Remove-LocalUser -Name orvessa-rehearsal }}
""")
    if "orvessa-rehearsal" not in output.lower():
        raise SystemExit(f"FAIL  invoke-as.ps1 did not run the step as the account it was given: {output[-300:]}")
    print("pass  invoke-as.ps1 runs a step as the account it is given, through a task it removes")


def rehearse_audit_policy(folder):
    switch = switch_module()
    policy = Path(folder, "audit-policy.csv")
    policy.write_bytes((ROOT / "lab" / "directory" / "audit-policy.csv").read_bytes().replace(b"\r\n", b"\n"))
    found = json.loads(run(f"""
$ErrorActionPreference = 'Stop'
auditpol.exe /restore /file:'{policy}' | Out-Null
if ($LASTEXITCODE -ne 0) {{ throw "auditpol could not read the policy" }}
$settings = @{{}}
auditpol.exe /get /category:* /r | ConvertFrom-Csv | ForEach-Object {{ $settings[$_.'Subcategory GUID'.ToLowerInvariant()] = $_.'Inclusion Setting' }}
$settings | ConvertTo-Json -Compress
""").strip().splitlines()[-1])
    gaps = switch.audit_gaps({"subcategories": found, "subcategories_win": True, "command_lines": True}, switch.audit_policy())
    if gaps:
        raise SystemExit(f"FAIL  auditpol does not read audit-policy.csv as written: {gaps}")
    print(f"pass  auditpol reads all {len(switch.audit_policy())} subcategories of audit-policy.csv as written")


def rehearse_agent(folder):
    import re
    playbook = yaml.safe_load((PLAYBOOKS / "agent.yml").read_text(encoding="utf-8"))[0]["vars"]
    archive = Path(folder, "elastic-agent.zip")
    url = f"https://artifacts.elastic.co/downloads/beats/elastic-agent/elastic-agent-{playbook['agent_version']}-windows-x86_64.zip"
    subprocess.run(["curl.exe", "-fsSLo", str(archive), url], check=True)
    Path(folder, "ca.pem").write_text("", encoding="ascii")
    template = (PLAYBOOKS / "elastic-agent.yml.j2").read_text(encoding="utf-8")
    config = Path(folder, "elastic-agent.yml")
    config.write_text(template.replace("{{ shipper_user }}", "shipper-zone-a").replace("{{ shipper_password }}", "rehearsal").replace("{{ authority_path }}", str(Path(folder, "ca.pem")).replace("\\", "/")), encoding="ascii")
    if re.search(r"{{|}}", config.read_text(encoding="ascii")):
        raise SystemExit("FAIL  elastic-agent.yml.j2 holds a variable the rehearsal does not fill")
    try:
        run(f"& '{ROOT / 'lab' / 'directory' / 'install-agent.ps1'}' -Archive '{archive}' -Sha512 {playbook['agent_sha512']} -ConfigFile '{config}'")
        inspected = run("& (Join-Path $env:ProgramFiles 'Elastic\\Agent\\elastic-agent.exe') inspect")
        channels = ["Security", "System", "Directory Service", "DNS Server", "Microsoft-Windows-PowerShell/Operational"]
        if "winlog" not in inspected or not all(channel in inspected for channel in channels):
            raise SystemExit("FAIL  the installed agent does not carry the event log inputs")
        print("pass  Elastic Agent installs from the published archive as a service and reads every event log it is given")
    finally:
        subprocess.run([str(Path(os.environ["ProgramFiles"], "Elastic", "Agent", "elastic-agent.exe")), "uninstall", "--force"], capture_output=True)


def connect_module():
    spec = importlib.util.spec_from_file_location("zone_a_connect", CONNECT)
    connect = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(connect)
    return connect


def plays_of(name):
    return {play["hosts"]: play["tasks"] for play in yaml.safe_load((PLAYBOOKS / name).read_text(encoding="utf-8"))}


def registry_of(tasks):
    values = []
    for task in tasks:
        module = task.get("ansible.windows.win_regedit")
        if module:
            for item in task.get("loop", [{"name": module["name"], "data": module["data"]}]):
                values.append((module["path"], item["name"], item["data"]))
    return values


def scripts_of(tasks):
    return [task["ansible.windows.win_powershell"]["script"].replace("$Ansible.Changed", "$changed") for task in tasks if "ansible.windows.win_powershell" in task]


def rehearse_remote_desktop(folder):
    connect = connect_module()
    plays = plays_of("remote.yml")
    names = sorted({(path, name) for host in ("dc01", "dc02") for path, name, _ in registry_of(plays[host])})
    saved = json.loads(run("$ErrorActionPreference = 'Stop'; [pscustomobject]@{ values = @(" + ", ".join(
        f"[pscustomobject]@{{ path = '{path}'; name = '{name}'; data = (Get-ItemProperty -Path '{path}' -Name {name} -ErrorAction SilentlyContinue).{name} }}" for path, name in names)
        + "); start = [string](Get-Service -Name TermService).StartType; running = ((Get-Service -Name TermService).Status -eq 'Running'); "
        "rules = @(Get-NetFirewallRule -Direction Inbound -Action Allow -Enabled True | Where-Object { @($_ | Get-NetFirewallPortFilter | Where-Object { " + connect.ADMITS_3389 + " }).Count -gt 0 } | ForEach-Object { $_.Name }) } | ConvertTo-Json -Compress -Depth 4").strip().splitlines()[-1])
    def apply(host):
        script = "$ErrorActionPreference = 'Stop'\n" + "\n".join(f"Set-ItemProperty -Path '{path}' -Name {name} -Value {data} -Type DWord" for path, name, data in registry_of(plays[host]))
        if host == "dc01":
            script += "\nSet-Service -Name TermService -StartupType Automatic\nStart-Service -Name TermService"
        for number, body in enumerate(scripts_of(plays[host])):
            Path(folder, f"{host}-{number}.ps1").write_text(body, encoding="ascii")
            script += f"\n& '{Path(folder, f'{host}-{number}.ps1')}'"
        run(script)
    planted = {"orvessa-rehearsal-rdp": "3389", "orvessa-rehearsal-range": "3300-3400"}
    try:
        run("$ErrorActionPreference = 'Stop'\n" + "\n".join(f"New-NetFirewallRule -Name '{name}' -DisplayName '{name}' -Direction Inbound -Action Allow -Protocol TCP -LocalPort {ports} | Out-Null" for name, ports in planted.items()))
        apply("controllers")
        still = run("@(Get-NetFirewallRule -Name " + ",".join(f"'{name}'" for name in planted) + " | Where-Object { $_.Enabled -eq 'True' }).Count").strip().splitlines()[-1]
        if still != "0":
            raise SystemExit(f"FAIL  the firewall play left {still} of the rules that admit 3389, by its port or a range, switched on")
        print("pass  the firewall play switches off rules that admit 3389 by its port and by a range")
        apply("dc01")
        Path(folder, "certificates.ps1").write_text(connect.CERTIFICATES, encoding="ascii")
        found = json.loads(run(f"& '{Path(folder, 'certificates.ps1')}'").strip().splitlines()[-1])
        if not found.get("listening") or not found.get("nla") or found.get("open_rules") != 0:
            raise SystemExit(f"FAIL  Remote Desktop set up as remote.yml does is not listening with network level authentication behind a closed firewall: {found}")
        thumbprints = found["thumbprints"] if isinstance(found["thumbprints"], list) else [found["thumbprints"]]
        thumbprint = connect.confirm(connect.RDP_PORT, set(thumbprints), minutes=1)
        try:
            connect.confirm(connect.RDP_PORT, {"0" * 40}, minutes=0)
        except connect.switch.SwitchError as error:
            if "not DC01's" not in str(error):
                raise SystemExit(f"FAIL  a wrong certificate was refused for the wrong reason: {error}")
        else:
            raise SystemExit("FAIL  a certificate that is not the server's was believed")
        print(f"pass  Remote Desktop set up as remote.yml does for DC01 answers on the server itself with network level authentication while Windows Firewall admits it from no network, "
              f"its certificate {thumbprint[:8]}... is the one the server names, and another is refused")
        apply("dc02")
        Path(folder, "shut.ps1").write_text(connect.SHUT, encoding="ascii")
        shut = json.loads(run(f"& '{Path(folder, 'shut.ps1')}'").strip().splitlines()[-1])
        if shut.get("listening") or not shut.get("denied") or shut.get("open_rules") != 0:
            raise SystemExit(f"FAIL  Remote Desktop set up as remote.yml does for DC02 is not off: {shut}")
        print("pass  Remote Desktop set up as remote.yml does for DC02 stops listening, and the way in's check sees it off")
    finally:
        restore = []
        for entry in saved["values"] if isinstance(saved["values"], list) else [saved["values"]]:
            restore.append(f"Set-ItemProperty -Path '{entry['path']}' -Name {entry['name']} -Value {entry['data']} -Type DWord" if entry.get("data") is not None
                           else f"Remove-ItemProperty -Path '{entry['path']}' -Name {entry['name']} -ErrorAction SilentlyContinue")
        rules = saved.get("rules") or []
        for rule in rules if isinstance(rules, list) else [rules]:
            restore.append(f"Enable-NetFirewallRule -Name '{rule}'")
        restore.extend(f"Remove-NetFirewallRule -Name '{name}' -ErrorAction SilentlyContinue" for name in planted)
        restore.append(f"Set-Service -Name TermService -StartupType {saved['start']}")
        restore.append("Start-Service -Name TermService" if saved.get("running") else "Stop-Service -Name TermService -Force -ErrorAction SilentlyContinue")
        result = subprocess.run([powershell_exe(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", "\n".join(restore)], capture_output=True, text=True, env=plain_environment())
        if result.returncode:
            print(f"warning: the rehearsal could not restore Remote Desktop's settings: {result.stderr[-300:]}", file=sys.stderr)


def rehearse():
    with tempfile.TemporaryDirectory() as folder:
        rehearse_run_as(folder)
        rehearse_audit_policy(folder)
        rehearse_agent(folder)
        rehearse_remote_desktop(folder)


def main():
    powershell = powershell_exe()
    if not Path(powershell).exists():
        print("Windows PowerShell 5.1 is needed: run this on Windows", file=sys.stderr)
        return 2
    scripts = server_scripts()
    unreadable = [name for name, text in scripts.items() if not text.isascii()]
    if unreadable:
        print(f"Windows PowerShell 5.1 reads a file without a byte order mark as ANSI, so keep these ASCII: {', '.join(unreadable)}", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory() as folder:
        for name, text in scripts.items():
            Path(folder, name).write_text(text, encoding="ascii")
        code = subprocess.run([powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(RUNNER), "-Folder", folder], env=plain_environment()).returncode
    if code or "--rehearse" not in sys.argv[1:]:
        return code
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        print("--rehearse changes the computer it runs on, so it runs only on GitHub's own runners", file=sys.stderr)
        return 2
    rehearse()
    return 0


if __name__ == "__main__":
    sys.exit(main())
