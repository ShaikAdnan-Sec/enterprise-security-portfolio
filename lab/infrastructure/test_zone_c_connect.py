import base64
import hashlib
import importlib.util
import json
import shutil
import socket
import ssl
import subprocess
import sys
import threading
from pathlib import Path

import pytest

ZONE_C = Path(__file__).resolve().parent / "aws" / "zone-c"
PLATFORM = ZONE_C.parent / "modules" / "orvessapay"
spec = importlib.util.spec_from_file_location("zone_c_connect", ZONE_C / "connect.py")
connect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(connect)
SwitchError = connect.switch.SwitchError
OPENSSL = shutil.which("openssl")


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def certificate(tmp_path):
    if OPENSSL is None:
        pytest.skip("openssl is not installed")
    names = ",".join(f"DNS:{host}" for _, host, _ in connect.CHECKS)
    subprocess.run([OPENSSL, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "2", "-subj", "/CN=lab", "-addext", f"subjectAltName={names}",
                    "-keyout", str(tmp_path / "tls.key"), "-out", str(tmp_path / "tls.crt")], check=True, capture_output=True)
    return tmp_path / "tls.crt", tmp_path / "tls.key"


@pytest.fixture
def website(certificate):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(*certificate)
    listener = socket.create_server(("127.0.0.1", 0))

    def serve():
        while True:
            try:
                plain, _ = listener.accept()
                with context.wrap_socket(plain, server_side=True) as secured:
                    request = secured.recv(4096)
                    path = request.split(b" ")[1]
                    if b"\r\nuser-agent: " not in request.lower():
                        secured.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
                    else:
                        secured.sendall(b"HTTP/1.1 200 OK\r\n\r\n" if path != b"/missing" else b"HTTP/1.1 404 Not Found\r\n\r\n")
            except ssl.SSLError:
                continue
            except OSError:
                return

    threading.Thread(target=serve, daemon=True).start()
    yield listener.getsockname()[1], certificate[0].read_text()
    listener.close()


def test_answers_are_believed_only_with_the_labs_certificate_and_name_and_pass_the_firewalls_user_agent_rule(website, tmp_path):
    port, authority = website
    status, presented = connect.ask(port, connect.KIBANA, "/login", authority)
    assert status == 200 and connect.ask(port, connect.KIBANA, "/missing", authority)[0] == 404
    with pytest.raises(ssl.SSLCertVerificationError):
        connect.ask(port, "somewhere.example", "/", authority)
    public = subprocess.run([OPENSSL, "x509", "-pubkey", "-noout"], input=authority.encode(), capture_output=True, check=True).stdout
    key = subprocess.run([OPENSSL, "pkey", "-pubin", "-outform", "DER"], input=public, capture_output=True, check=True).stdout
    assert connect.key_pin(presented) == base64.b64encode(hashlib.sha256(key).digest()).decode()


def fake_aws(tmp_path, monkeypatch, body):
    program = tmp_path / "session.py"
    program.write_text(body, encoding="utf-8")
    real = subprocess.Popen
    started = []

    def popen(command, **options):
        if "start-session" not in command:
            return real(command, **options)
        started.append(command)
        return real([sys.executable, str(program), json.loads(command[command.index("--parameters") + 1])["localPortNumber"][0]], **options)

    monkeypatch.setattr(connect.subprocess, "Popen", popen)
    return started


LISTEN = "import socket,sys,time\ns = socket.create_server(('127.0.0.1', int(sys.argv[1])))\ntime.sleep(60)\n"


def test_a_tunnel_leads_to_the_asked_host_and_is_closed_afterwards(tmp_path, monkeypatch):
    started, port = fake_aws(tmp_path, monkeypatch, LISTEN), free_port()
    tunnel = connect.Tunnel("production", "i-gateway", "10.50.0.9", port)
    with pytest.raises(RuntimeError):
        with connect.opened([tunnel]):
            tunnel.open({}, wait=0.2)
            assert connect.answers(port) and not tunnel.ended()
            raise RuntimeError
    assert not connect.answers(port) and len(started) == 1
    command = started[0]
    assert command[command.index("--target") + 1] == "i-gateway" and command[command.index("--document-name") + 1] == "AWS-StartPortForwardingSessionToRemoteHost"
    assert json.loads(command[command.index("--parameters") + 1]) == {"host": ["10.50.0.9"], "portNumber": ["443"], "localPortNumber": [str(port)]}


def test_kibana_is_asked_for_as_a_port_of_its_own_server():
    command = connect.Tunnel("security", "i-siem", None, 5601).command()
    assert command[command.index("--document-name") + 1] == "AWS-StartPortForwardingSession"
    assert json.loads(command[command.index("--parameters") + 1]) == {"portNumber": ["443"], "localPortNumber": ["5601"]}


def test_a_server_that_is_not_ready_is_asked_again_and_the_reason_is_shown(tmp_path, monkeypatch, capsys):
    started = fake_aws(tmp_path, monkeypatch, "print('TargetNotConnected for arn:aws:iam::123456789012:role/x')\nraise SystemExit(255)\n")
    monkeypatch.setattr(connect, "answers", lambda port: False)
    tunnel = connect.Tunnel("production", "i-gateway", "10.50.0.9", free_port())
    with connect.opened([tunnel]), pytest.raises(SwitchError, match="did not accept a session in .* TargetNotConnected") as refusal:
        tunnel.open({}, minutes=0.03, wait=0.5)
    assert len(started) > 1 and "123456789012" not in str(refusal.value) + capsys.readouterr().out


def test_a_port_that_is_taken_is_never_mistaken_for_the_tunnel(tmp_path, monkeypatch):
    started = fake_aws(tmp_path, monkeypatch, LISTEN)
    with socket.create_server(("127.0.0.1", 0)) as other, pytest.raises(SwitchError, match="in use"):
        connect.Tunnel("production", "i-gateway", "10.50.0.9", other.getsockname()[1]).open({})
    assert not started


@pytest.mark.parametrize("answers,right", [([ConnectionResetError("reset"), (502, b""), (200, b"certificate")], True), ([(502, b"")] * 99, False), ([ssl.SSLCertVerificationError()], False)])
def test_one_hiccup_is_not_a_failure_but_a_wrong_certificate_is(monkeypatch, answers, right):
    now, left = {"t": 0.0}, list(answers)

    def ask(*_):
        answer = left.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(connect, "ask", ask)
    monkeypatch.setattr(connect.time, "monotonic", lambda: now["t"])
    monkeypatch.setattr(connect.time, "sleep", lambda seconds: now.__setitem__("t", now["t"] + seconds))
    if right:
        assert connect.confirm(8443, "api.orvessapay.example", "/", "authority") == b"certificate"
    else:
        with pytest.raises(SwitchError):
            connect.confirm(8443, "api.orvessapay.example", "/", "authority")


def test_a_tunnel_that_ends_is_opened_again_with_a_fresh_sign_in_and_nothing_is_left(tmp_path, monkeypatch):
    class Ended:
        account, started = "security", []

        def ended(self):
            return not self.started

        def start(self, env):
            self.started.append(env)

    profiles, real = [], connect.tempfile.mkdtemp
    monkeypatch.setattr(connect.tempfile, "mkdtemp", lambda prefix: profiles.append(real(prefix=prefix, dir=tmp_path)) or profiles[0])
    monkeypatch.setattr(connect, "browser_command", lambda program, profile, pins: [sys.executable, "-c", f"import pathlib,time; pathlib.Path({profile!r}, 'cookies').write_text('x'); time.sleep(1)"])
    monkeypatch.setattr(connect, "sign_in", lambda role: {"production": {}, "security": {"FRESH": role}})
    connect.run_browser("browser", set(), [Ended()], "owner", wait=0.2)
    assert Ended.started == [{"FRESH": "owner"}] and not Path(profiles[0]).exists()


@pytest.mark.parametrize("copied_since", [False, True])
def test_the_password_leaves_the_clipboard_unless_something_else_was_copied(tmp_path, monkeypatch, copied_since):
    board = tmp_path / "clipboard"
    copy = [sys.executable, "-c", f"import pathlib,sys; pathlib.Path({str(board)!r}).write_text(sys.stdin.read())"]
    paste = [sys.executable, "-c", f"import pathlib; print(pathlib.Path({str(board)!r}).read_text())"]
    monkeypatch.setattr(connect, "CLIPBOARDS", [(copy, paste)])
    with connect.password_on_the_clipboard("lab-password"):
        assert board.read_text() == "lab-password"
        if copied_since:
            board.write_text("a note")
    assert board.read_text() == ("a note" if copied_since else "")


def test_a_zone_that_is_off_is_named_as_such(monkeypatch, capsys):
    monkeypatch.setattr(connect.shutil, "which", lambda name: name)
    monkeypatch.setattr(connect, "sign_in", lambda role: {"production": {}, "security": {}})
    monkeypatch.setattr(connect, "setting", lambda name, env, prefix="/orvessa-monitoring": "certificate")
    monkeypatch.setattr(connect.switch, "aws", lambda arguments, env=None, region=None: {"Reservations": [], "NetworkInterfaces": []})
    assert connect.main(["--check"]) == 1 and "Zone C is off" in capsys.readouterr().err


def test_the_owner_and_the_build_sign_in_with_their_own_roles(monkeypatch):
    asked = []

    def aws(arguments, env=None, region=None):
        if arguments[0] == "organizations":
            return {"Accounts": [{"Name": name, "Id": str(number) * 12} for number, name in enumerate(connect.ACCOUNTS.values(), 1)]}
        asked.append(arguments[arguments.index("--role-arn") + 1])
        return {"Credentials": {"AccessKeyId": "a", "SecretAccessKey": "b", "SessionToken": "c"}}

    monkeypatch.setattr(connect.switch, "aws", aws)
    for name in connect.ACCOUNTS:
        monkeypatch.delenv(f"TF_VAR_{name}_account_id", raising=False)
    connect.sign_in("owner")
    for name, number in (("production", "3"), ("security", "4")):
        monkeypatch.setenv(f"TF_VAR_{name}_account_id", number * 12)
    connect.sign_in("build")
    assert asked == [f"arn:aws:iam::{'1' * 12}:role/OrganizationAccountAccessRole", f"arn:aws:iam::{'2' * 12}:role/OrganizationAccountAccessRole", f"arn:aws:iam::{'3' * 12}:role/lab-zone-c-build", f"arn:aws:iam::{'4' * 12}:role/lab-zone-c-build"]


def test_an_empty_answer_is_a_failed_try(certificate):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(*certificate)
    with socket.create_server(("127.0.0.1", 0)) as listener:
        def serve():
            with context.wrap_socket(listener.accept()[0], server_side=True) as secured:
                secured.recv(4096)

        threading.Thread(target=serve, daemon=True).start()
        with pytest.raises(OSError):
            connect.ask(listener.getsockname()[1], connect.KIBANA, "/", certificate[0].read_text())


def test_the_browser_trusts_only_the_keys_it_was_shown_and_keeps_its_own_profile():
    command = connect.browser_command("chrome", "/tmp/profile", {"b=", "a="})
    assert "--user-data-dir=/tmp/profile" in command and "--ignore-certificate-errors-spki-list=a=,b=" in command
    assert not any(part.startswith("--ignore-certificate-errors") and "spki-list" not in part for part in command)
    assert "--host-resolver-rules=MAP *.orvessapay.example 127.0.0.1:8443, MAP siem.orvessa.example 127.0.0.1:5601" in command


def test_the_names_are_the_ones_terraform_gives():
    code = "".join(path.read_text(encoding="utf-8") for folder in (ZONE_C, PLATFORM, ZONE_C.parent / "monitoring") for path in folder.glob("*.tf"))
    assert 'Name = "${var.name}-egress"' in code and 'name      = "orvessapay-prod"' in code and f'Name = "{connect.MONITORING}"' in code and f'"{connect.KIBANA}"' in code
    assert connect.GATEWAY == f"{connect.switch.CLUSTER}-egress"


def test_the_switch_on_proves_the_way_in_from_an_address_that_was_just_refused():
    text = (ZONE_C.parents[3] / ".github" / "workflows" / "zone-c.yml").read_text(encoding="utf-8")
    assert text.index("live/check_closed.py") < text.index("connect.py --check --role build")
    assert "run: python lab/infrastructure/aws/zone-c/connect.py --check --role build\n" in text and "::warning::The way in" not in text
    assert text.index("session-manager-plugin --version") < text.index("switch.py apply")
    assert all("snap install amazon-ssm-agent --classic" in path.read_text(encoding="utf-8") for path in (ZONE_C.parent / "monitoring" / "siem.yaml.tftpl", PLATFORM / "egress.yaml.tftpl"))


def test_each_host_is_verified_with_the_authority_that_signed_it(monkeypatch):
    import contextlib
    verified = []
    monkeypatch.setattr(connect.shutil, "which", lambda name: name)
    monkeypatch.setattr(connect, "sign_in", lambda role: {"production": {"account": "production"}, "security": {"account": "security"}})
    monkeypatch.setattr(connect, "setting", lambda name, env, prefix="/orvessa-monitoring": f"{prefix} {name} of {env['account']}")
    monkeypatch.setattr(connect, "server", lambda name, env: "i-1")
    monkeypatch.setattr(connect, "entrance", lambda env: "10.50.0.10")
    monkeypatch.setattr(connect, "opened", lambda tunnels: contextlib.nullcontext())
    monkeypatch.setattr(connect.Tunnel, "open", lambda self, env: None)
    monkeypatch.setattr(connect, "confirm", lambda port, host, path, authority: verified.append((host, authority)) or b"certificate")
    monkeypatch.setattr(connect, "key_pin", lambda certificate: "pin")
    assert connect.main(["--check"]) == 0
    assert dict(verified) == {"api.orvessapay.example": "/orvessapay authority of production", "business.orvessapay.example": "/orvessapay authority of production",
                              connect.KIBANA: "/orvessa-monitoring authority of security"}
