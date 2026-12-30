import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_spec = importlib.util.spec_from_file_location("zone_a_switch", Path(__file__).resolve().parent / "switch.py")
switch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(switch)
_spec = importlib.util.spec_from_file_location("lab_clipboard", Path(__file__).resolve().parents[1] / "clipboard.py")
clipboards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(clipboards)

ACCOUNT = "orvessa-zone-a-datacentre"
OWNER_ROLE = "OrganizationAccountAccessRole"
WAY_IN, OTHER = "DC01", "DC02"
SECRET = "orvessa-zone-a/forest-administrator"
USER = r"ORVESSA\Administrator"
RDP_PORT = 3389
PROTOCOL_SSL, PROTOCOL_HYBRID = 1, 2
CREDENTIALS = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN")
CLEAR_AFTER = 90
ADMITS_3389 = r"@(@($_.LocalPort) | Where-Object { $_ -eq '3389' -or ($_ -match '^(\d+)-(\d+)$' -and [int]$Matches[1] -le 3389 -and [int]$Matches[2] -ge 3389) }).Count -gt 0"
OPEN_RULES = "@(Get-NetFirewallRule -PolicyStore ActiveStore -Direction Inbound -Action Allow -Enabled True | Get-NetFirewallPortFilter | Where-Object { " + ADMITS_3389 + " }).Count"
FIREWALL_ON = "(@(Get-NetFirewallProfile -PolicyStore ActiveStore | Where-Object { -not $_.Enabled -or [string]$_.DefaultInboundAction -eq 'Allow' }).Count -eq 0)"
LISTENING = "[bool](Get-NetTCPConnection -LocalPort 3389 -State Listen -ErrorAction SilentlyContinue)"
CERTIFICATES = r"""
$ErrorActionPreference = 'Stop'
$setting = Get-CimInstance -Namespace root\cimv2\TerminalServices -ClassName Win32_TSGeneralSetting -Filter "TerminalName='RDP-Tcp'"
$own = @(Get-ChildItem -Path 'Cert:\LocalMachine\Remote Desktop' | ForEach-Object { $_.Thumbprint })
[pscustomobject]@{ thumbprints = @(@($setting.SSLCertificateSHA1Hash) + $own | Where-Object { $_ } | ForEach-Object { $_.ToLowerInvariant() } | Sort-Object -Unique); listening = LISTENING; nla = [bool]$setting.UserAuthenticationRequired; open_rules = OPEN_RULES; firewall_on = FIREWALL_ON; name = $env:COMPUTERNAME } | ConvertTo-Json -Compress
""".replace("LISTENING", LISTENING).replace("OPEN_RULES", OPEN_RULES).replace("FIREWALL_ON", FIREWALL_ON)
SHUT = r"""
$ErrorActionPreference = 'Stop'
$denied = (Get-ItemProperty -Path 'HKLM:\System\CurrentControlSet\Control\Terminal Server' -Name fDenyTSConnections).fDenyTSConnections
[pscustomobject]@{ listening = LISTENING; denied = ($denied -eq 1); open_rules = OPEN_RULES; firewall_on = FIREWALL_ON; name = $env:COMPUTERNAME } | ConvertTo-Json -Compress
""".replace("LISTENING", LISTENING).replace("OPEN_RULES", OPEN_RULES).replace("FIREWALL_ON", FIREWALL_ON)
CLIPBOARDS = clipboards.CLIPBOARDS


def session_name(arn):
    return ("connect-" + re.sub(r"[^\w+=,.@-]", "-", arn.rsplit("/", 1)[-1]))[:64]


def sign_in(role):
    if role == "build":
        return {}
    account = os.environ.get("AWS_ZONE_A_ACCOUNT_ID")
    if not account:
        listed = json.loads(switch.call(["aws", "organizations", "list-accounts", "--region", "us-east-1", "--output", "json"]))["Accounts"]
        found = [entry["Id"] for entry in listed if entry["Name"] == ACCOUNT and entry["Status"] == "ACTIVE"]
        if len(found) != 1:
            raise switch.SwitchError(f"The account {ACCOUNT} was not found: sign in to the management account with aws login")
        account = found[0]
    caller = switch.aws(["sts", "get-caller-identity"])["Arn"]
    env = switch.assume(f"arn:aws:iam::{account}:role/{OWNER_ROLE}", session_name(caller))
    return {name: env[name] for name in CREDENTIALS}


@contextlib.contextmanager
def signed_in(credentials):
    before = {name: os.environ.get(name) for name in credentials}
    os.environ.update(credentials)
    try:
        yield
    finally:
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def without_credentials():
    return {name: value for name, value in os.environ.items() if name not in CREDENTIALS}


def server(name):
    found = switch.aws(["ec2", "describe-instances", "--filters", f"Name=tag:Name,Values={name}", *switch.TAG, "Name=instance-state-name,Values=running"])["Reservations"]
    instances = [instance["InstanceId"] for reservation in found for instance in reservation["Instances"]]
    if not instances:
        raise switch.SwitchError("Zone A is off: switch it on first")
    if len(instances) > 1:
        raise switch.SwitchError(f"{len(instances)} servers are named {name}; expected one")
    return instances[0]


def answers(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except OSError:
        return False


def stop(process):
    if process.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
        else:
            os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=20)
    except ProcessLookupError:
        return
    except subprocess.TimeoutExpired:
        process.kill()


class Tunnel:
    def __init__(self, instance, local):
        self.instance, self.local = instance, local
        self.process, self.said, self.env = None, None, None

    def command(self):
        return [shutil.which("aws") or "aws", "ssm", "start-session", "--region", switch.REGION, "--target", self.instance, "--document-name", "AWS-StartPortForwardingSession",
                "--parameters", json.dumps({"portNumber": [str(RDP_PORT)], "localPortNumber": [str(self.local)]})]

    def ended(self):
        return self.process is None or self.process.poll() is not None

    def start(self):
        self.close()
        self.said = tempfile.TemporaryFile()
        self.process = subprocess.Popen(self.command(), env=self.env, stdin=subprocess.DEVNULL, stdout=self.said, stderr=subprocess.STDOUT, start_new_session=os.name != "nt")

    def reason(self):
        if self.said is None:
            return "no reason given"
        self.said.seek(0)
        lines = self.said.read().decode(errors="replace").split("\n")
        return next((switch.redact(line.strip())[:300] for line in reversed(lines) if line.strip()), "no reason given")

    def open(self, credentials, minutes=3, wait=5):
        self.close()
        if answers(self.local):
            raise switch.SwitchError(f"Port {self.local} of this computer is in use: choose another with --port")
        self.env = {**os.environ, **credentials}
        deadline = time.monotonic() + minutes * 60
        self.start()
        while not answers(self.local):
            if time.monotonic() > deadline:
                raise switch.SwitchError(f"{self.instance} did not accept a session in {minutes} minutes: {self.reason()}")
            if self.ended():
                print(f"asking again: {self.reason()}", flush=True)
                self.start()
            time.sleep(wait)

    def close(self):
        if self.process is not None:
            stop(self.process)
            self.process = None
        if self.said is not None:
            self.said.close()
            self.said = None


def negotiation():
    request = struct.pack("<BBHI", 0x01, 0x00, 8, PROTOCOL_SSL | PROTOCOL_HYBRID)
    tpdu = bytes([6 + len(request), 0xE0, 0, 0, 0, 0, 0]) + request
    return struct.pack(">BBH", 3, 0, 4 + len(tpdu)) + tpdu


def receive(connection, size):
    data = b""
    while len(data) < size:
        chunk = connection.recv(size - len(data))
        if not chunk:
            raise ConnectionError("the server closed the connection")
        data += chunk
    return data


def chosen_protocol(answer):
    if len(answer) < 19 or answer[0] != 3 or answer[5] != 0xD0:
        raise ConnectionError("the answer is not an RDP connection confirm")
    kind = answer[11]
    if kind == 0x03:
        raise ConnectionError(f"the server refused TLS, failure code {struct.unpack('<I', answer[15:19])[0]}")
    if kind != 0x02:
        raise ConnectionError("the server offered no security protocol")
    return struct.unpack("<I", answer[15:19])[0]


def presented(port, timeout=20):
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as plain:
        plain.sendall(negotiation())
        header = receive(plain, 4)
        if header[0] != 3:
            raise ConnectionError("the answer is not an RDP connection confirm")
        protocol = chosen_protocol(header + receive(plain, struct.unpack(">H", header[2:4])[0] - 4))
        if not protocol & (PROTOCOL_SSL | PROTOCOL_HYBRID):
            raise ConnectionError("the server chose no TLS")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        with context.wrap_socket(plain) as secured:
            return hashlib.sha1(secured.getpeercert(binary_form=True)).hexdigest(), bool(protocol & PROTOCOL_HYBRID)


def expected(instance):
    found = switch.probe(instance, CERTIFICATES, time.time() + 600)
    if not found.get("listening"):
        raise switch.SwitchError("Remote Desktop is not listening on DC01")
    if not found.get("nla"):
        raise switch.SwitchError("DC01 does not require network level authentication for Remote Desktop")
    if found.get("open_rules", 1) or not found.get("firewall_on"):
        raise switch.SwitchError("Windows Firewall on DC01 admits Remote Desktop from the network, or one of its profiles is off or allows by default")
    thumbprints = found.get("thumbprints") or []
    if isinstance(thumbprints, str):
        thumbprints = [thumbprints]
    if not thumbprints:
        raise switch.SwitchError("DC01 named no Remote Desktop certificate")
    return set(thumbprints)


def shut(instance):
    found = switch.probe(instance, SHUT, time.time() + 600)
    if found.get("listening") or not found.get("denied"):
        raise switch.SwitchError("Remote Desktop is on at DC02, which has no way in")
    if found.get("open_rules", 1) or not found.get("firewall_on"):
        raise switch.SwitchError("Windows Firewall on DC02 admits Remote Desktop from the network, or one of its profiles is off or allows by default")


def confirm(port, thumbprints, minutes=2, wait=5):
    deadline = time.monotonic() + minutes * 60
    while True:
        try:
            thumbprint, hybrid = presented(port)
            if thumbprint not in thumbprints:
                raise switch.SwitchError("The tunnel ends at a Remote Desktop certificate that is not DC01's")
            if not hybrid:
                raise switch.SwitchError("DC01 did not choose network level authentication")
            return thumbprint
        except (OSError, ssl.SSLError) as error:
            problem = f"Remote Desktop through the tunnel: {error}"
        if time.monotonic() > deadline:
            raise switch.SwitchError(problem)
        print(f"asking again: {problem}", flush=True)
        time.sleep(wait)


def connection_file(port):
    return "\r\n".join([
        f"full address:s:127.0.0.1:{port}", f"username:s:{USER}", "prompt for credentials:i:1", "enablecredsspsupport:i:1", "authentication level:i:2",
        "negotiate security layer:i:1", "redirectclipboard:i:0", "redirectprinters:i:0", "redirectdrives:i:0", "drivestoredirect:s:", "redirectsmartcards:i:0",
        "redirectcomports:i:0", "redirectposdevices:i:0", "redirectwebauthn:i:0", "redirectlocation:i:0", "camerastoredirect:s:", "devicestoredirect:s:",
        "usbdevicestoredirect:s:", "audiocapturemode:i:0", "audiomode:i:2", "screen mode id:i:1", "",
    ])


def clipboard():
    return next((pair for pair in CLIPBOARDS if shutil.which(pair[0][0])), None)


@contextlib.contextmanager
def password_on_the_clipboard(password):
    programs = clipboard()
    if programs is None:
        raise switch.SwitchError("No clipboard program was found")
    copy, paste = programs
    env = without_credentials()
    subprocess.run(copy, input=password, text=True, check=True, env=env)
    print(f"The password of {USER} for this session is on the clipboard for {CLEAR_AFTER} seconds, kept out of the clipboard's history and of other devices", flush=True)
    cleared = []

    def clear():
        if cleared:
            return
        cleared.append(True)
        if subprocess.run(paste, capture_output=True, text=True, env=env).stdout.strip() == password:
            subprocess.run(copy, input="", text=True, env=env)
            print("The password has left the clipboard", flush=True)

    try:
        yield clear
    finally:
        clear()


def forest_password():
    return switch.aws(["secretsmanager", "get-secret-value", "--secret-id", SECRET])["SecretString"]


def reopen(tunnel, role, thumbprints):
    print(f"the tunnel has ended ({tunnel.reason()}); it is opened again with a fresh sign-in and checked again", flush=True)
    credentials = sign_in(role)
    tunnel.open(credentials)
    confirm(tunnel.local, thumbprints)


def run_desktop(port, tunnel, role, thumbprints, clear=None, clear_after=CLEAR_AFTER, wait=5):
    started = time.monotonic()

    def keep_open():
        if clear is not None and time.monotonic() - started > clear_after:
            clear()
        if tunnel.ended():
            reopen(tunnel, role, thumbprints)

    program = shutil.which("mstsc")
    if program is None:
        print(f"Point your Remote Desktop client at 127.0.0.1:{port} and sign in as {USER}; press Ctrl-C here to close the way in", flush=True)
        while True:
            keep_open()
            time.sleep(wait)
    folder = tempfile.mkdtemp(prefix="zone-a-")
    settings = Path(folder) / "dc01.rdp"
    settings.write_text(connection_file(port), encoding="utf-8")
    desktop = subprocess.Popen([program, str(settings)], env=without_credentials())
    try:
        while desktop.poll() is None:
            keep_open()
            time.sleep(wait)
    finally:
        if desktop.poll() is None:
            desktop.terminate()
        shutil.rmtree(folder, ignore_errors=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Reach DC01's Remote Desktop through your AWS sign-in, with no port open to the internet")
    parser.add_argument("--check", action="store_true", help="only see that DC01's Remote Desktop answers through the tunnel with its own certificate, and that DC02 has none, then close")
    parser.add_argument("--role", choices=["owner", "build"], default="owner", help="owner: your aws login, as the account's administrator role; build: the credentials this process already holds")
    parser.add_argument("--password", action="store_true", help=f"copy this session's forest administrator password to the clipboard for {CLEAR_AFTER} seconds")
    parser.add_argument("--port", type=int, default=13389, help="local port of the tunnel")
    args = parser.parse_args(argv)
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)
    tunnel = None
    try:
        if shutil.which("session-manager-plugin") is None:
            raise switch.SwitchError("Install AWS's Session Manager plugin first")
        credentials = sign_in(args.role)
        with signed_in(credentials):
            instance = server(WAY_IN)
            thumbprints = expected(instance)
            shut(server(OTHER))
            password = forest_password() if args.password and not args.check else None
        tunnel = Tunnel(instance, args.port)
        tunnel.open(credentials)
        thumbprint = confirm(args.port, thumbprints)
        print(f"DC01's Remote Desktop answers through the tunnel with its own certificate, SHA-1 {thumbprint}, and requires network level authentication; DC02 has Remote Desktop off "
              "and neither admits it through Windows Firewall", flush=True)
        if args.check:
            return 0
        with password_on_the_clipboard(password) if password else contextlib.nullcontext() as clear:
            run_desktop(args.port, tunnel, args.role, thumbprints, clear)
        return 0
    except KeyboardInterrupt:
        return 130 if args.check else 0
    except (switch.SwitchError, OSError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    finally:
        if tunnel is not None:
            tunnel.close()


if __name__ == "__main__":
    sys.exit(main())
