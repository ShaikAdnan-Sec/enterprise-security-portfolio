import argparse
import base64
import contextlib
import hashlib
import importlib.util
import json
import os
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import switch

_spec = importlib.util.spec_from_file_location("lab_clipboard", Path(__file__).resolve().parents[1] / "clipboard.py")
clipboards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(clipboards)

ROLES = {"owner": "OrganizationAccountAccessRole", "build": "lab-zone-c-build"}
ACCOUNTS = {"production": "orvessa-zone-c-prod", "security": "orvessa-security"}
GATEWAY, MONITORING = "orvessapay-prod-egress", "orvessa-monitoring-siem"
PLATFORM_PORT, KIBANA_PORT = 8443, 5601
KIBANA = "siem.orvessa.example"
PAGES = ["https://business.orvessapay.example/", f"https://{KIBANA}/"]
CHECKS = [(PLATFORM_PORT, "api.orvessapay.example", "/healthz"), (PLATFORM_PORT, "business.orvessapay.example", "/"), (KIBANA_PORT, KIBANA, "/login")]
BROWSERS = ["chrome", "google-chrome", "chromium", "msedge", r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
CLIPBOARDS = clipboards.CLIPBOARDS


def sign_in(role):
    known = {name: os.environ.get(f"TF_VAR_{name}_account_id") for name in ACCOUNTS}
    if not all(known.values()):
        listed = {account["Name"]: account["Id"] for account in switch.aws(["organizations", "list-accounts"], region="us-east-1")["Accounts"]}
        known = {name: listed[title] for name, title in ACCOUNTS.items()}
    return {name: switch.assume(account, role, ROLES[role]) for name, account in known.items()}


def server(name, env):
    found = switch.aws(["ec2", "describe-instances", "--filters", f"Name=tag:Name,Values={name}", "Name=instance-state-name,Values=running"], env)["Reservations"]
    if not found:
        raise switch.SwitchError("Zone C is off: switch it on first")
    return found[0]["Instances"][0]["InstanceId"]


def entrance(env):
    interfaces = switch.aws(["ec2", "describe-network-interfaces", "--filters", f"Name=description,Values=ELB app/{switch.CLUSTER}/*", "Name=status,Values=in-use"], env)["NetworkInterfaces"]
    if not interfaces:
        raise switch.SwitchError("The load balancer is not there: switch Zone C on first")
    return interfaces[0]["PrivateIpAddress"]


def answers(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except OSError:
        return False


def stop(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGTERM)
    process.wait(timeout=20)


class Tunnel:
    def __init__(self, account, instance, host, local):
        self.account, self.instance, self.host, self.local = account, instance, host, local
        self.process, self.said = None, None

    def command(self):
        ports = {"portNumber": ["443"], "localPortNumber": [str(self.local)]}
        document = "AWS-StartPortForwardingSessionToRemoteHost" if self.host else "AWS-StartPortForwardingSession"
        return [shutil.which("aws") or "aws", "ssm", "start-session", "--region", switch.REGION, "--target", self.instance, "--document-name", document,
                "--parameters", json.dumps({"host": [self.host], **ports} if self.host else ports)]

    def ended(self):
        return self.process is None or self.process.poll() is not None

    def start(self, env):
        self.close()
        self.said = tempfile.TemporaryFile()
        self.process = subprocess.Popen(self.command(), env={**os.environ, **env}, stdin=subprocess.DEVNULL, stdout=self.said, stderr=subprocess.STDOUT, start_new_session=os.name != "nt")

    def reason(self):
        self.said.seek(0)
        lines = self.said.read().decode(errors="replace").split("\n")
        return next((switch.redact(line.strip())[:300] for line in reversed(lines) if line.strip()), "no reason given")

    def open(self, env, minutes=3, wait=5):
        if answers(self.local):
            raise switch.SwitchError(f"Port {self.local} of this computer is in use")
        deadline = time.monotonic() + minutes * 60
        self.start(env)
        while not answers(self.local):
            if time.monotonic() > deadline:
                raise switch.SwitchError(f"{self.instance} did not accept a session in {minutes} minutes: {self.reason()}")
            if self.ended():
                print(f"asking again: {self.reason()}", flush=True)
                self.start(env)
            time.sleep(wait)

    def close(self):
        if self.process is not None:
            stop(self.process)
            self.said.close()
            self.process = None


@contextlib.contextmanager
def opened(tunnels):
    try:
        yield
    finally:
        for tunnel in tunnels:
            tunnel.close()


def ask(port, host, path, authority, timeout=20):
    context = ssl.create_default_context(cadata=authority)
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as plain:
        with context.wrap_socket(plain, server_hostname=host) as secured:
            secured.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: orvessa-connect-check\r\nConnection: close\r\n\r\n".encode())
            status = b""
            while b"\r\n" not in status and (chunk := secured.recv(4096)):
                status += chunk
            if not status.startswith(b"HTTP/"):
                raise ConnectionError("no answer")
            return int(status.split(b" ", 2)[1]), secured.getpeercert(binary_form=True)


def confirm(port, host, path, authority, minutes=2, wait=5):
    deadline = time.monotonic() + minutes * 60
    while True:
        try:
            status, certificate = ask(port, host, path, authority)
            if status == 200:
                return certificate
            problem = f"{host} answered {status}"
        except ssl.SSLCertVerificationError:
            raise switch.SwitchError(f"{host} did not present the lab's certificate") from None
        except OSError as error:
            problem = f"{host}: {error}"
        if time.monotonic() > deadline:
            raise switch.SwitchError(problem)
        print(f"asking again: {problem}", flush=True)
        time.sleep(wait)


def element(data, start):
    length, content = data[start + 1], start + 2
    if length & 0x80:
        size = length & 0x7F
        length, content = int.from_bytes(data[content:content + size], "big"), content + size
    return content, content + length


def key_pin(certificate):
    position, _ = element(certificate, 0)
    position, _ = element(certificate, position)
    for _ in range(6 if certificate[position] == 0xA0 else 5):
        _, position = element(certificate, position)
    _, end = element(certificate, position)
    return base64.b64encode(hashlib.sha256(certificate[position:end]).digest()).decode()


def browser_command(program, profile, pins):
    return [program, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--disable-background-mode",
            f"--ignore-certificate-errors-spki-list={','.join(sorted(pins))}",
            f"--host-resolver-rules=MAP *.orvessapay.example 127.0.0.1:{PLATFORM_PORT}, MAP {KIBANA} 127.0.0.1:{KIBANA_PORT}", *PAGES]


def run_browser(program, pins, tunnels, role, wait=5):
    profile = tempfile.mkdtemp(prefix="zone-c-")
    browser = subprocess.Popen(browser_command(program, profile, pins), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        while browser.poll() is None:
            for tunnel in tunnels:
                if tunnel.ended():
                    print("a tunnel has ended and is opened again", flush=True)
                    tunnel.start(sign_in(role)[tunnel.account])
            time.sleep(wait)
    finally:
        if browser.poll() is None:
            browser.terminate()
        for _ in range(20):
            shutil.rmtree(profile, ignore_errors=True)
            if not Path(profile).exists():
                break
            time.sleep(0.5)
        else:
            print(f"Delete this folder, which still holds the browser's sign-ins: {profile}", file=sys.stderr)


def clipboard():
    return next((pair for pair in CLIPBOARDS if shutil.which(pair[0][0])), None)


@contextlib.contextmanager
def password_on_the_clipboard(password):
    programs = clipboard()
    if programs is None:
        raise switch.SwitchError("No clipboard program was found")
    copy, paste = programs
    subprocess.run(copy, input=password, text=True, check=True)
    print("The password of the Kibana user elastic is on the clipboard until the browser is closed", flush=True)
    try:
        yield
    finally:
        if subprocess.run(paste, capture_output=True, text=True).stdout.strip() == password:
            subprocess.run(copy, input="", text=True)


def setting(name, env, prefix="/orvessa-monitoring"):
    return switch.aws(["ssm", "get-parameter", "--name", f"{prefix}/{name}", "--with-decryption"], env)["Parameter"]["Value"]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Reach Zone C through your AWS sign-in, from any network")
    parser.add_argument("--check", action="store_true", help="only see that the platform and Kibana answer, then close")
    parser.add_argument("--role", choices=ROLES, default="owner", help="who opens the way in")
    parser.add_argument("--password", action="store_true", help="copy the Kibana password to the clipboard")
    args = parser.parse_args(argv)
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), signal.default_int_handler)
    try:
        if shutil.which("session-manager-plugin") is None:
            raise switch.SwitchError("Install AWS's Session Manager plugin first")
        signed_in = sign_in(args.role)
        authorities = {KIBANA_PORT: setting("authority", signed_in["security"]), PLATFORM_PORT: setting("authority", signed_in["production"], prefix="/orvessapay")}
        platform = Tunnel("production", server(GATEWAY, signed_in["production"]), entrance(signed_in["production"]), PLATFORM_PORT)
        monitoring = Tunnel("security", server(MONITORING, signed_in["security"]), None, KIBANA_PORT)
        tunnels = [platform, monitoring]
        with opened(tunnels):
            for tunnel in tunnels:
                tunnel.open(signed_in[tunnel.account])
            pins = set()
            for port, host, path in CHECKS:
                pins.add(key_pin(confirm(port, host, path, authorities[port])))
                print(f"{host} answers with the lab's certificate", flush=True)
            if args.check:
                return 0
            program = next((found for name in BROWSERS if (found := shutil.which(name))), None)
            if program is None:
                raise switch.SwitchError("No Chrome or Edge was found")
            print("Zone C is open in a browser of its own; closing it closes the way in", flush=True)
            with password_on_the_clipboard(setting("elastic-password", signed_in["security"])) if args.password else contextlib.nullcontext():
                run_browser(program, pins, tunnels, args.role)
        return 0
    except KeyboardInterrupt:
        return 0
    except (switch.SwitchError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
