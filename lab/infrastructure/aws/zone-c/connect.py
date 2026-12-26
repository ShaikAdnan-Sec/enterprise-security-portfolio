import argparse
import base64
import contextlib
import hashlib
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

ROLES = {"owner": "OrganizationAccountAccessRole", "build": "lab-zone-c-build"}
ACCOUNTS = {"production": "orvessa-zone-c-prod", "security": "orvessa-security"}
GATEWAY, MONITORING = "orvessapay-prod-egress", "orvessa-monitoring-siem"
PLATFORM_PORT, KIBANA_PORT = 8443, 5601
KIBANA = "siem.orvessa.example"
PAGES = ["https://business.orvessapay.example/", f"https://{KIBANA}/"]
CHECKS = [(PLATFORM_PORT, "api.orvessapay.example", "/healthz"), (PLATFORM_PORT, "business.orvessapay.example", "/"), (KIBANA_PORT, KIBANA, "/login")]
BROWSERS = ["chrome", "google-chrome", "chromium", "msedge", r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
CLIPBOARDS = [["clip"], ["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"]]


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


@contextlib.contextmanager
def tunnel(instance, host, local, env, minutes=3, wait=5):
    if answers(local):
        raise switch.SwitchError(f"Port {local} of this computer is in use")
    command = [shutil.which("aws") or "aws", "ssm", "start-session", "--region", switch.REGION, "--target", instance, "--document-name", "AWS-StartPortForwardingSessionToRemoteHost",
               "--parameters", json.dumps({"host": [host], "portNumber": ["443"], "localPortNumber": [str(local)]})]
    deadline = time.monotonic() + minutes * 60
    process = None
    try:
        while not answers(local):
            if process is None or process.poll() is not None:
                process = subprocess.Popen(command, env={**os.environ, **env}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=os.name != "nt")
            if time.monotonic() > deadline:
                raise switch.SwitchError(f"{instance} did not accept a session in {minutes} minutes")
            time.sleep(wait)
        yield
    finally:
        if process is not None:
            stop(process)


def ask(port, host, path, authority, timeout=20):
    context = ssl.create_default_context(cadata=authority)
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as plain:
        with context.wrap_socket(plain, server_hostname=host) as secured:
            secured.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
            status = b""
            while b"\r\n" not in status and (chunk := secured.recv(4096)):
                status += chunk
            return int(status.split(b" ", 2)[1]), secured.getpeercert(binary_form=True)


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
    return [program, f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", f"--ignore-certificate-errors-spki-list={','.join(sorted(pins))}",
            f"--host-resolver-rules=MAP *.orvessapay.example 127.0.0.1:{PLATFORM_PORT}, MAP {KIBANA} 127.0.0.1:{KIBANA_PORT}", *PAGES]


def copy_password(env):
    program = next((command for command in CLIPBOARDS if shutil.which(command[0])), None)
    if program is None:
        raise switch.SwitchError("No clipboard program was found")
    subprocess.run(program, input=setting("elastic-password", env), text=True, check=True)
    print("The password of the Kibana user elastic is on the clipboard")


def setting(name, env):
    return switch.aws(["ssm", "get-parameter", "--name", f"/orvessa-monitoring/{name}", "--with-decryption"], env)["Parameter"]["Value"]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Reach Zone C through your AWS sign-in, from any network")
    parser.add_argument("--check", action="store_true", help="only see that the platform and Kibana answer, then close")
    parser.add_argument("--role", choices=ROLES, default="owner", help="who opens the way in")
    parser.add_argument("--password", action="store_true", help="copy the Kibana password to the clipboard")
    args = parser.parse_args(argv)
    try:
        if shutil.which("session-manager-plugin") is None:
            raise switch.SwitchError("Install AWS's Session Manager plugin first")
        signed_in = sign_in(args.role)
        authority = setting("authority", signed_in["security"])
        platform = tunnel(server(GATEWAY, signed_in["production"]), entrance(signed_in["production"]), PLATFORM_PORT, signed_in["production"])
        monitoring = tunnel(server(MONITORING, signed_in["security"]), "127.0.0.1", KIBANA_PORT, signed_in["security"])
        with platform, monitoring:
            pins = set()
            for port, host, path in CHECKS:
                status, certificate = ask(port, host, path, authority)
                if status != 200:
                    raise switch.SwitchError(f"{host} answered {status}")
                pins.add(key_pin(certificate))
                print(f"{host} answers with the lab's certificate", flush=True)
            if args.check:
                return 0
            if args.password:
                copy_password(signed_in["security"])
            program = next((found for name in BROWSERS if (found := shutil.which(name))), None)
            if program is None:
                raise switch.SwitchError("No Chrome or Edge was found")
            with tempfile.TemporaryDirectory(prefix="zone-c-", ignore_cleanup_errors=True) as profile:
                print("Zone C is open in a browser window of its own; closing that window closes the way in", flush=True)
                subprocess.run(browser_command(program, profile, pins), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return 0
    except KeyboardInterrupt:
        return 0
    except (switch.SwitchError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
