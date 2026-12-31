import argparse
import hashlib
import importlib.util
import json
import os
import secrets
import shutil
import string
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
PLAYBOOKS = ROOT / "lab" / "directory" / "ansible"
VMRUN = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "VMware" / "VMware Workstation" / "vmrun.exe"
IMAGE = "orvessa/zone-b-rehearsal:local"
HOSTS = {"dc01": "10.10.10.10", "sdc01": "10.20.10.10"}
SPECIAL = "!#%*+-=?@^_"


class RehearsalError(Exception):
    pass


def place():
    folder = Path(os.environ.get("ORVESSA_REHEARSAL", r"C:\Labs\orvessa-rehearsal"))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "out").mkdir(exist_ok=True)
    return folder


def password():
    alphabet = string.ascii_letters + string.digits + SPECIAL
    while True:
        value = "".join(secrets.choice(alphabet) for _ in range(24))
        if all(any(c in group for c in value) for group in (string.ascii_uppercase, string.ascii_lowercase, string.digits, SPECIAL)):
            return value


def passwords(folder):
    path = folder / "secrets.json"
    values = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for name in ("admin", "corp", "sendera", "trust", "local", "probe"):
        values.setdefault(name, password())
    path.write_text(json.dumps(values), encoding="utf-8")
    return values


def run(command, cwd=None, env=None, quiet=False):
    print("$ " + " ".join(str(part) for part in command[:4]) + (" ..." if len(command) > 4 else ""), flush=True)
    result = subprocess.run([str(part) for part in command], cwd=cwd, env=env, text=True, capture_output=quiet)
    if result.returncode:
        raise RehearsalError(f"{Path(str(command[0])).name} ended with code {result.returncode}" + (f": {result.stderr[-800:]}" if quiet else ""))
    return result.stdout if quiet else ""


def vmx(folder, name):
    return folder / name / f"{name}.vmx"


def build(iso):
    folder = place()
    values = passwords(folder)
    digest = hashlib.sha256()
    with open(iso, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 22), b""):
            digest.update(block)
    env = dict(os.environ, PKR_VAR_admin_password=values["admin"])
    run(["packer", "init", HERE], env=env)
    for name in ("rehearsal-dc01", "rehearsal-sdc01"):
        if vmx(folder, name).exists():
            print(f"{name} exists already")
            continue
        run(["packer", "build", "-force", "-var", f"iso_url={Path(iso).as_posix()}", "-var", f"iso_checksum=sha256:{digest.hexdigest()}",
             "-var", f"vm_name={name}", "-var", f"output_directory={folder.as_posix()}", HERE / "server.pkr.hcl"], cwd=HERE, env=env)


def address(folder, name, minutes=20):
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        result = subprocess.run([str(VMRUN), "-T", "ws", "getGuestIPAddress", str(vmx(folder, name)), "-wait"], capture_output=True, text=True, timeout=minutes * 60)
        found = result.stdout.strip()
        if result.returncode == 0 and found.count(".") == 3 and not found.startswith(("10.10.", "10.20.", "169.254.")):
            return found
        time.sleep(10)
    raise RehearsalError(f"{name} has no address on VMware's NAT network after {minutes} minutes")


def up():
    folder = place()
    recorded = folder / "out" / "addresses.json"
    found = {}
    for name in HOSTS:
        run([VMRUN, "-T", "ws", "start", vmx(folder, f"rehearsal-{name}"), "nogui"])
    if recorded.exists():
        print("The machines keep their NAT leases, so the recorded addresses stand")
        return json.loads(recorded.read_text(encoding="utf-8"))
    for name in HOSTS:
        found[name] = address(folder, f"rehearsal-{name}")
        print(f"rehearsal-{name} is up")
    (folder / "out" / "addresses.json").write_text(json.dumps(found), encoding="utf-8")
    return found


def inventory(folder, values, addresses, domain_users, secure=True):
    transport = {"ansible_port": 5986, "ansible_winrm_scheme": "https", "ansible_winrm_server_cert_validation": "ignore"} if secure else {"ansible_port": 5985, "ansible_winrm_scheme": "http"}
    common = {"ansible_connection": "winrm", "ansible_winrm_transport": "basic", **transport,
              "ansible_winrm_operation_timeout_sec": 120, "ansible_winrm_read_timeout_sec": 150,
              "ansible_become": True, "ansible_become_method": "runas", "ansible_become_user": "SYSTEM"}
    def login(name, forest):
        if domain_users:
            return {"ansible_user": "Administrator", "ansible_password": values[forest]}
        return {"ansible_user": "orvessa-rehearsal", "ansible_password": values["admin"]}
    sdc01 = {"ansible_host": addresses["sdc01"], "lab_address": HOSTS["sdc01"], **login("sdc01", "sendera"),
             "admin_user": "SENDERA\\Administrator", "admin_password": values["sendera"], "visitor_user": "trust-probe@corp.orvessa.internal", "visitor_password": values["probe"],
             "visitor_netbios": "ORVESSA", "remote_forest": "corp.orvessa.internal", "remote_masters": HOSTS["dc01"], "sid_history": "no", "dns_order": [HOSTS["sdc01"]]}
    dc01 = {"ansible_host": addresses["dc01"], "lab_address": HOSTS["dc01"], **login("dc01", "corp"),
            "admin_user": "ORVESSA\\Administrator", "admin_password": values["corp"], "visitor_user": "trust-probe@sendera.local", "visitor_password": values["probe"],
            "visitor_netbios": "SENDERA", "remote_forest": "sendera.local", "remote_masters": HOSTS["sdc01"], "sid_history": "yes", "dns_order": [HOSTS["dc01"]]}
    document = {"all": {"vars": {**common, "aws_region": "rehearsal", "manifest": "/out/manifest.json", "probe_account": "trust-probe", "probe_password": values["probe"]}},
                "sendera": {"hosts": {"sdc01": sdc01}}, "corp": {"hosts": {"dc01": dc01}},
                "controllers": {"hosts": {"sdc01": {}, "dc01": {}}}, "trust": {"hosts": {"sdc01": {}, "dc01": {}}}}
    (folder / "out" / "inventory.json").write_text(json.dumps(document), encoding="utf-8")


def container():
    run(["docker", "build", "--quiet", "--tag", IMAGE, "--file", HERE / "Dockerfile", PLAYBOOKS], quiet=True)


def ansible(folder, playbook, limit=None, extra=None, command="ansible-playbook"):
    out = folder / "out"
    arguments = ["-i", "/out/inventory.json"]
    if extra:
        (out / "extra.json").write_text(json.dumps(extra), encoding="utf-8")
        arguments += ["-e", "@/out/extra.json"]
    if limit:
        arguments += ["--limit", limit]
    try:
        run(["docker", "run", "--rm", "--mount", f"type=bind,source={ROOT},target=/repo,readonly", "--mount", f"type=bind,source={out},target=/out",
             "-w", "/repo", IMAGE, command, *arguments, playbook])
    finally:
        (out / "extra.json").unlink(missing_ok=True)


def reachable(folder, name, minutes=20):
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        try:
            ansible(folder, "/repo/lab/infrastructure/aws/zone-b/rehearsal/ping.yml", limit=name)
            return
        except RehearsalError:
            time.sleep(20)
    raise RehearsalError(f"{name} does not answer WinRM after {minutes} minutes")


def restart(folder, names):
    for name in names:
        run([VMRUN, "-T", "ws", "reset", vmx(folder, f"rehearsal-{name}"), "soft"])
    time.sleep(90)
    for name in names:
        reachable(folder, name)
    print(f"{', '.join(names)} restarted and answer WinRM")


def manifest(folder, drawn=False):
    out = folder / "out"
    population = out / "population"
    run([sys.executable, ROOT / "lab" / "population" / "generate.py", "--out", population], quiet=True)
    outcome = []
    if drawn:
        (out / "outcome.json").write_text(json.dumps({"draw": 0, "zone": "B", "enabled": ["SC-56"]}), encoding="utf-8")
        outcome = ["--variants", out / "outcome.json"]
    run([sys.executable, ROOT / "lab" / "directory" / "manifest.py", "--entity", "sendera", "--plan", population, *outcome, "--out", out / "manifest.json"], quiet=True)
    shutil.rmtree(population, ignore_errors=True)
    (out / "outcome.json").unlink(missing_ok=True)


def again():
    folder = place()
    values = passwords(folder)
    addresses = json.loads((folder / "out" / "addresses.json").read_text(encoding="utf-8"))
    container()
    manifest(folder)
    inventory(folder, values, addresses, domain_users=True)
    ansible(folder, "/repo/lab/directory/ansible/sendera-directory.yml", extra={"forest_password": values["sendera"], "local_password": values["local"]})
    ansible(folder, "/repo/lab/directory/ansible/sendera-trust.yml", extra={"trust_password": values["trust"]})
    check(folder, values)


def other_outcome():
    folder = place()
    values = passwords(folder)
    addresses = json.loads((folder / "out" / "addresses.json").read_text(encoding="utf-8"))
    container()
    manifest(folder, drawn=True)
    inventory(folder, values, addresses, domain_users=True)
    ansible(folder, "/repo/lab/directory/ansible/sendera-directory.yml", extra={"forest_password": values["sendera"], "local_password": values["local"]})
    check(folder, values)


def switch_module():
    spec = importlib.util.spec_from_file_location("zone_b_switch", HERE.parent / "switch.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def answer(folder, target, script, name):
    out = folder / "out"
    (out / f"{name}.ps1").write_text(script, encoding="ascii")
    ansible(folder, "/repo/lab/infrastructure/aws/zone-b/rehearsal/check.yml", extra={"target": target, "script_file": f"/out/{name}.ps1", "answer_file": f"/out/{name}.json"})
    text = (out / f"{name}.json").read_text(encoding="utf-8").strip()
    found = json.loads(text)
    return json.loads(found) if isinstance(found, str) else found


def check(folder, values):
    switch = switch_module()
    built = json.loads((folder / "out" / "manifest.json").read_text(encoding="utf-8"))
    found = answer(folder, "sdc01", switch.SENDERA_CHECK, "sendera-answer")
    corp = answer(folder, "dc01", switch.CORP_CHECK, "corp-answer")
    failures = [name for name in switch.judge(found, corp, built, values["local"], switch.FROZEN_IMAGE + "-rehearsal") if name != "image"]
    for name, line in switch.LINES.items():
        print(f"{'n/a ' if name == 'image' else 'FAIL' if name in failures else 'pass'}  {line}")
    print(f"SDC01 runs Windows build {found.get('build', 'unknown')}; corp's trust attributes are {corp.get('trust_attributes')}")
    (folder / "out" / "result.json").write_text(json.dumps({"failures": failures, "sendera": {k: v for k, v in found.items() if k != "gpp_digests"}, "corp": corp}, indent=1), encoding="utf-8")
    if failures:
        raise RehearsalError(f"{len(failures)} live check(s) failed in the rehearsal")
    print("The rehearsal built sendera.local, its GPOs and the trust with corp.orvessa.internal as the live check expects")


def rehearse():
    folder = place()
    values = passwords(folder)
    addresses = json.loads((folder / "out" / "addresses.json").read_text(encoding="utf-8"))
    container()
    manifest(folder)
    inventory(folder, values, addresses, domain_users=False, secure=False)
    for name in HOSTS:
        reachable(folder, name)
    ansible(folder, "/repo/lab/infrastructure/aws/zone-b/rehearsal/network.yml")
    inventory(folder, values, addresses, domain_users=False)
    for name in HOSTS:
        reachable(folder, name)
    ansible(folder, "/repo/lab/directory/ansible/rename.yml", limit="dc01", extra={"forest_password": values["corp"]})
    ansible(folder, "/repo/lab/directory/ansible/rename.yml", limit="sdc01", extra={"forest_password": values["sendera"]})
    restart(folder, list(HOSTS))
    ansible(folder, "/repo/lab/directory/ansible/found.yml", limit="dc01", extra={"forest_password": values["corp"]})
    ansible(folder, "/repo/lab/directory/ansible/sendera-found.yml", limit="sdc01", extra={"forest_password": values["sendera"]})
    restart(folder, list(HOSTS))
    inventory(folder, values, addresses, domain_users=True)
    for name in HOSTS:
        reachable(folder, name)
    ansible(folder, "/repo/lab/directory/ansible/sites.yml", limit="dc01", extra={"forest_password": values["corp"]})
    ansible(folder, "/repo/lab/directory/ansible/sendera-directory.yml", extra={"forest_password": values["sendera"], "local_password": values["local"]})
    ansible(folder, "/repo/lab/directory/ansible/sendera-trust.yml", extra={"trust_password": values["trust"]})
    check(folder, values)


def down():
    folder = place()
    for name in HOSTS:
        subprocess.run([str(VMRUN), "-T", "ws", "stop", str(vmx(folder, f"rehearsal-{name}")), "soft"])


def destroy():
    folder = place()
    down()
    for name in HOSTS:
        if vmx(folder, f"rehearsal-{name}").exists():
            subprocess.run([str(VMRUN), "-T", "ws", "deleteVM", str(vmx(folder, f"rehearsal-{name}"))])
    shutil.rmtree(folder / "out", ignore_errors=True)
    (folder / "secrets.json").unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rehearse Zone B's forest and trust on two Windows Server 2025 evaluation machines on VMware Workstation, with the plays the paid run uses.")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("build").add_argument("--iso", required=True)
    sub.add_parser("up")
    sub.add_parser("rehearse")
    sub.add_parser("check")
    sub.add_parser("other-outcome")
    sub.add_parser("again")
    sub.add_parser("down")
    sub.add_parser("destroy")
    args = parser.parse_args(argv)
    try:
        if args.action == "build":
            build(args.iso)
        elif args.action == "up":
            up()
        elif args.action == "rehearse":
            rehearse()
        elif args.action == "check":
            check(place(), passwords(place()))
        elif args.action == "other-outcome":
            other_outcome()
        elif args.action == "again":
            again()
        elif args.action == "down":
            down()
        else:
            destroy()
    except RehearsalError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
