import hashlib
import importlib.util
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
from pathlib import Path

import pytest
import yaml

ZONE_A = Path(__file__).resolve().parent / "aws" / "zone-a"
spec = importlib.util.spec_from_file_location("zone_a_connect", ZONE_A / "connect.py")
connect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(connect)
SwitchError = connect.switch.SwitchError
OPENSSL = shutil.which("openssl")
WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "zone-a.yml"


@pytest.fixture
def certificate(tmp_path):
    if OPENSSL is None:
        pytest.skip("openssl is not installed")
    subprocess.run([OPENSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=DC01.corp.orvessa.internal",
                    "-keyout", str(tmp_path / "rdp.key"), "-out", str(tmp_path / "rdp.crt")], check=True, capture_output=True)
    der = ssl.PEM_cert_to_DER_cert((tmp_path / "rdp.crt").read_text())
    return tmp_path / "rdp.crt", tmp_path / "rdp.key", hashlib.sha1(der).hexdigest()


def confirm_answer(kind, value):
    body = bytes([14, 0xD0, 0, 0, 0, 0, 0]) + struct.pack("<BBHI", kind, 0, 8, value)
    return struct.pack(">BBH", 3, 0, 4 + len(body)) + body


def desktop(certificate, kind=0x02, value=connect.PROTOCOL_HYBRID):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate[0], certificate[1])
    listener = socket.create_server(("127.0.0.1", 0))
    requests = []

    def serve():
        while True:
            try:
                plain, _ = listener.accept()
            except OSError:
                return
            try:
                requests.append(plain.recv(19))
                plain.sendall(confirm_answer(kind, value))
                if kind == 0x02:
                    with context.wrap_socket(plain, server_side=True) as secured:
                        secured.recv(1)
                else:
                    plain.close()
            except (ssl.SSLError, OSError):
                continue

    threading.Thread(target=serve, daemon=True).start()
    return listener, requests


def test_the_request_asks_for_tls_and_network_level_authentication():
    request = connect.negotiation()
    assert len(request) == 19 and request[:4] == b"\x03\x00\x00\x13" and request[5] == 0xE0
    assert struct.unpack("<BBHI", request[11:19]) == (0x01, 0, 8, connect.PROTOCOL_SSL | connect.PROTOCOL_HYBRID)


def test_the_tunnel_is_believed_only_when_it_ends_at_dc01s_own_certificate(certificate):
    listener, requests = desktop(certificate)
    port = listener.getsockname()[1]
    try:
        assert connect.presented(port) == (certificate[2], True)
        assert connect.confirm(port, {certificate[2]}) == certificate[2]
        with pytest.raises(SwitchError, match="not DC01's"):
            connect.confirm(port, {"0" * 40})
        assert requests[0] == connect.negotiation()
    finally:
        listener.close()


def test_a_server_that_does_not_require_network_level_authentication_is_refused(certificate):
    listener, _ = desktop(certificate, value=connect.PROTOCOL_SSL)
    try:
        with pytest.raises(SwitchError, match="network level authentication"):
            connect.confirm(listener.getsockname()[1], {certificate[2]})
    finally:
        listener.close()


def test_a_server_that_refuses_tls_is_asked_again_and_then_named(certificate, capsys):
    listener, requests = desktop(certificate, kind=0x03, value=5)
    try:
        with pytest.raises(SwitchError, match="refused TLS, failure code 5"):
            connect.confirm(listener.getsockname()[1], {certificate[2]}, minutes=0.02, wait=0.2)
    finally:
        listener.close()
    assert len(requests) >= 2 and "asking again" in capsys.readouterr().out


@pytest.mark.parametrize("answer", [b"", b"HTTP/1.1 200 OK\r\n\r\n.."])
def test_anything_but_an_rdp_answer_is_a_failed_try(answer):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        def serve():
            plain, _ = listener.accept()
            plain.recv(19)
            plain.sendall(answer)
            plain.close()

        threading.Thread(target=serve, daemon=True).start()
        with pytest.raises(ConnectionError):
            connect.presented(listener.getsockname()[1], timeout=5)


OPEN = {"listening": True, "nla": True, "open_rules": 0, "firewall_on": True, "thumbprints": ["a"]}


@pytest.mark.parametrize("change, message", [
    ({"listening": False}, "not listening"),
    ({"nla": False}, "network level authentication"),
    ({"open_rules": 1}, "Windows Firewall on DC01"),
    ({"open_rules": None}, "Windows Firewall on DC01"),
    ({"firewall_on": False}, "profiles is off"),
    ({"thumbprints": []}, "named no Remote Desktop certificate"),
])
def test_dc01_must_listen_require_nla_close_its_firewall_and_name_its_certificate(monkeypatch, change, message):
    found = {key: value for key, value in {**OPEN, **change}.items() if value is not None}
    monkeypatch.setattr(connect.switch, "probe", lambda instance, script, deadline: found)
    with pytest.raises(SwitchError, match=message):
        connect.expected("i-1")


def test_a_single_certificate_comes_back_as_text_and_is_still_a_set(monkeypatch):
    monkeypatch.setattr(connect.switch, "probe", lambda instance, script, deadline: {**OPEN, "thumbprints": "abc"})
    assert connect.expected("i-1") == {"abc"}


@pytest.mark.parametrize("found, message", [
    ({"listening": True, "denied": True, "open_rules": 0, "firewall_on": True}, "Remote Desktop is on at DC02"),
    ({"listening": False, "denied": False, "open_rules": 0, "firewall_on": True}, "Remote Desktop is on at DC02"),
    ({"listening": False, "denied": True, "open_rules": 2, "firewall_on": True}, "Windows Firewall on DC02"),
    ({"listening": False, "denied": True, "open_rules": 0, "firewall_on": False}, "profiles is off"),
    (None, None),
])
def test_dc02_must_have_remote_desktop_off_and_its_firewall_closed(monkeypatch, found, message):
    monkeypatch.setattr(connect.switch, "probe", lambda instance, script, deadline: found or {"listening": False, "denied": True, "open_rules": 0, "firewall_on": True})
    if message:
        with pytest.raises(SwitchError, match=message):
            connect.shut("i-2")
    else:
        connect.shut("i-2")


def test_the_checks_run_on_the_servers_themselves():
    assert "Win32_TSGeneralSetting" in connect.CERTIFICATES and "Cert:\\LocalMachine\\Remote Desktop" in connect.CERTIFICATES
    assert "UserAuthenticationRequired" in connect.CERTIFICATES and "fDenyTSConnections" in connect.SHUT
    for script in (connect.CERTIFICATES, connect.SHUT):
        assert connect.OPEN_RULES in script and connect.FIREWALL_ON in script and connect.LISTENING in script and script.isascii()
    assert "-PolicyStore ActiveStore" in connect.OPEN_RULES and "-PolicyStore ActiveStore" in connect.FIREWALL_ON


@pytest.mark.parametrize("reservations, message", [([], "Zone A is off"), ([{"Instances": [{"InstanceId": "i-1"}, {"InstanceId": "i-2"}]}], "expected one")])
def test_a_server_is_found_by_name_and_the_zones_tag(monkeypatch, reservations, message):
    asked = []
    monkeypatch.setattr(connect.switch, "aws", lambda arguments, env=None: asked.append(arguments) or {"Reservations": reservations})
    with pytest.raises(SwitchError, match=message):
        connect.server("DC01")
    assert "Name=tag:Name,Values=DC01" in asked[0] and "Name=tag:lab-switch,Values=zone-a" in asked[0]


def test_the_owner_takes_the_accounts_administrator_role_under_their_own_name_and_the_build_keeps_what_it_holds(monkeypatch):
    asked = []
    listed = '{"Accounts": [{"Name": "orvessa-security", "Id": "111111111111", "Status": "ACTIVE"}, {"Name": "orvessa-zone-a-datacentre", "Id": "222222222222", "Status": "ACTIVE"}]}'

    def call(command, env=None, cwd=None):
        assert command[:3] == ["aws", "organizations", "list-accounts"] and command[command.index("--region") + 1] == "us-east-1"
        return listed

    def aws(arguments, env=None):
        if arguments[:2] == ["sts", "get-caller-identity"]:
            return {"Arn": "arn:aws:iam::111111111111:user/lab-admin"}
        asked.append((arguments[arguments.index("--role-arn") + 1], arguments[arguments.index("--role-session-name") + 1]))
        return {"Credentials": {"AccessKeyId": "a", "SecretAccessKey": "b", "SessionToken": "c"}}

    monkeypatch.setattr(connect.switch, "call", call)
    monkeypatch.setattr(connect.switch, "aws", aws)
    monkeypatch.delenv("AWS_ZONE_A_ACCOUNT_ID", raising=False)
    assert connect.sign_in("owner") == {"AWS_ACCESS_KEY_ID": "a", "AWS_SECRET_ACCESS_KEY": "b", "AWS_SESSION_TOKEN": "c"}
    assert connect.sign_in("build") == {}
    assert asked == [(f"arn:aws:iam::{'2' * 12}:role/OrganizationAccountAccessRole", "connect-lab-admin")]


def test_a_session_name_keeps_only_what_sts_accepts():
    assert connect.session_name("arn:aws:sts::111111111111:assumed-role/Some Role/name with spaces!") == "connect-name-with-spaces-"
    assert len(connect.session_name("arn:aws:iam::1:user/" + "x" * 100)) == 64


def test_without_the_account_the_owner_is_told_to_sign_in(monkeypatch):
    monkeypatch.setattr(connect.switch, "call", lambda command, env=None, cwd=None: '{"Accounts": []}')
    monkeypatch.delenv("AWS_ZONE_A_ACCOUNT_ID", raising=False)
    with pytest.raises(SwitchError, match="aws login"):
        connect.sign_in("owner")


def test_the_sign_in_lasts_only_for_the_calls_to_aws_and_never_reaches_the_desktop(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "before")
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    with connect.signed_in({"AWS_ACCESS_KEY_ID": "during", "AWS_SESSION_TOKEN": "token"}):
        assert connect.os.environ["AWS_ACCESS_KEY_ID"] == "during"
        assert not any(name in connect.without_credentials() for name in connect.CREDENTIALS)
    assert connect.os.environ["AWS_ACCESS_KEY_ID"] == "before" and "AWS_SESSION_TOKEN" not in connect.os.environ


def test_the_connection_file_signs_in_as_the_forest_administrator_and_shares_nothing_of_this_computer():
    settings = dict(line.split(":", 1) for line in connect.connection_file(4321).split("\r\n") if line)
    assert settings["full address"] == "s:127.0.0.1:4321" and settings["username"] == "s:ORVESSA\\Administrator"
    assert settings["enablecredsspsupport"] == "i:1" and settings["authentication level"] == "i:2"
    assert all(settings[name] == "i:0" for name in ("redirectclipboard", "redirectprinters", "redirectdrives", "redirectsmartcards", "redirectcomports", "redirectposdevices",
                                                   "redirectwebauthn", "redirectlocation", "audiocapturemode"))
    assert all(settings[name] == "s:" for name in ("drivestoredirect", "camerastoredirect", "devicestoredirect", "usbdevicestoredirect"))


def test_the_tunnel_forwards_remote_desktop_and_nothing_else():
    command = connect.Tunnel("i-1", 4321).command()
    assert command[command.index("--document-name") + 1] == "AWS-StartPortForwardingSession"
    assert '"portNumber": ["3389"]' in command[command.index("--parameters") + 1] and '"localPortNumber": ["4321"]' in command[-1]


def test_a_port_that_is_taken_is_never_mistaken_for_the_tunnel():
    with socket.create_server(("127.0.0.1", 0)) as taken:
        with pytest.raises(SwitchError, match="in use"):
            connect.Tunnel("i-1", taken.getsockname()[1]).open({})


def test_the_tunnel_carries_its_own_sign_in(monkeypatch):
    started = []
    monkeypatch.setattr(connect, "answers", lambda port: bool(started))
    monkeypatch.setattr(connect.subprocess, "Popen", lambda command, env=None, **kwargs: started.append(env) or type("P", (), {"poll": lambda self: None, "pid": 1})())
    tunnel = connect.Tunnel("i-1", 4321)
    tunnel.open({"AWS_SESSION_TOKEN": "fresh"}, wait=0)
    assert started[0]["AWS_SESSION_TOKEN"] == "fresh" and "AWS_SESSION_TOKEN" not in connect.os.environ
    tunnel.process = None
    tunnel.close()


@pytest.mark.parametrize("copied_since", [False, True])
def test_the_password_leaves_the_clipboard_unless_something_else_was_copied(tmp_path, monkeypatch, copied_since):
    board = tmp_path / "clipboard"
    copy = [sys.executable, "-c", f"import pathlib,sys; pathlib.Path({str(board)!r}).write_text(sys.stdin.read())"]
    paste = [sys.executable, "-c", f"import pathlib; print(pathlib.Path({str(board)!r}).read_text())"]
    monkeypatch.setattr(connect, "CLIPBOARDS", [(copy, paste)])
    with connect.password_on_the_clipboard("lab-password") as clear:
        assert board.read_text() == "lab-password"
        if copied_since:
            board.write_text("a note")
        clear()
        assert board.read_text() == ("a note" if copied_since else "")
        board.write_text("copied after clearing")
    assert board.read_text() == "copied after clearing"


def test_windows_keeps_the_password_out_of_the_clipboards_history_and_other_devices():
    copy = connect.CLIPBOARDS[0][0]
    assert copy[0] == "powershell" and "-STA" in copy
    for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
        assert name in copy[-1]
    assert "[Console]::In.ReadToEnd()" in copy[-1] and "lab-password" not in " ".join(copy)


class Stand:
    def __init__(self, ends):
        self.ends, self.local, self.opened = ends, 4321, []

    def ended(self):
        return self.ends.pop(0) if self.ends else False

    def reason(self):
        return "ExpiredTokenException"

    def open(self, credentials):
        self.opened.append(credentials)


def desktop_for(monkeypatch, tmp_path, seconds):
    folders = []
    real = connect.tempfile.mkdtemp
    monkeypatch.setattr(connect.tempfile, "mkdtemp", lambda prefix: folders.append(real(prefix=prefix, dir=tmp_path)) or folders[-1])
    monkeypatch.setattr(connect.shutil, "which", lambda name: sys.executable if name == "mstsc" else None)
    real_popen = connect.subprocess.Popen
    launched = []

    def popen(command, env=None):
        launched.append(env)
        return real_popen([sys.executable, "-c", f"import pathlib, time; assert pathlib.Path({command[1]!r}).read_text().startswith('full address'); time.sleep({seconds})"])

    monkeypatch.setattr(connect.subprocess, "Popen", popen)
    return folders, launched


def test_a_tunnel_that_ends_is_opened_again_with_a_fresh_sign_in_and_checked_again(tmp_path, monkeypatch, capsys):
    folders, launched = desktop_for(monkeypatch, tmp_path, 1)
    signs, checks = [], []
    monkeypatch.setattr(connect, "sign_in", lambda role: signs.append(role) or {"AWS_SESSION_TOKEN": f"fresh-{len(signs)}"})
    monkeypatch.setattr(connect, "confirm", lambda port, thumbprints: checks.append(thumbprints))
    tunnel = Stand([True, False, True])
    monkeypatch.setenv("AWS_SESSION_TOKEN", "held")
    connect.run_desktop(4321, tunnel, "owner", {"abc"}, wait=0.1)
    assert signs == ["owner", "owner"] and tunnel.opened == [{"AWS_SESSION_TOKEN": "fresh-1"}, {"AWS_SESSION_TOKEN": "fresh-2"}] and checks == [{"abc"}, {"abc"}]
    assert "ExpiredTokenException" in capsys.readouterr().out
    assert "AWS_SESSION_TOKEN" not in launched[0] and folders and not Path(folders[0]).exists()


def test_a_tunnel_that_cannot_be_opened_again_closes_remote_desktop(tmp_path, monkeypatch):
    folders, _ = desktop_for(monkeypatch, tmp_path, 30)
    monkeypatch.setattr(connect, "sign_in", lambda role: (_ for _ in ()).throw(SwitchError("ExpiredToken")))
    with pytest.raises(SwitchError, match="ExpiredToken"):
        connect.run_desktop(4321, Stand([True]), "owner", {"abc"}, wait=0.1)
    assert not Path(folders[0]).exists()


def test_the_password_is_cleared_soon_after_the_desktop_opens(tmp_path, monkeypatch):
    desktop_for(monkeypatch, tmp_path, 1)
    cleared = []
    connect.run_desktop(4321, Stand([]), "owner", {"abc"}, clear=lambda: cleared.append(True), clear_after=0.2, wait=0.1)
    assert cleared


def test_a_zone_that_is_off_is_named_as_such(monkeypatch, capsys):
    monkeypatch.setattr(connect.shutil, "which", lambda name: name)
    monkeypatch.setattr(connect.switch, "aws", lambda arguments, env=None: {"Reservations": []})
    assert connect.main(["--check", "--role", "build"]) == 1 and "Zone A is off" in capsys.readouterr().err


@pytest.mark.parametrize("arguments, code", [(["--check", "--role", "build"], 130), (["--role", "build"], 0)])
def test_an_interrupted_check_does_not_pass(monkeypatch, arguments, code):
    monkeypatch.setattr(connect.shutil, "which", lambda name: name)
    monkeypatch.setattr(connect, "sign_in", lambda role: (_ for _ in ()).throw(KeyboardInterrupt()))
    assert connect.main(arguments) == code


def test_a_process_that_is_already_gone_is_not_an_error():
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    connect.stop(process)


def test_the_switch_on_proves_the_way_in_after_remote_desktop_is_set_up():
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"][True]["steps"]
    runs = [step.get("run", "") for step in steps]
    setup = next(number for number, run in enumerate(runs) if "lab/directory/ansible/remote.yml" in run)
    proof = next(number for number, run in enumerate(runs) if "connect.py --check --role build" in run)
    check = next(number for number, run in enumerate(runs) if "switch.py check" in run)
    assert setup < check < proof and 25 < steps[proof]["timeout-minutes"] <= 30


def test_remote_desktop_is_on_at_dc01_only_with_nla_over_tls_and_the_firewall_closed_on_both():
    plays = yaml.safe_load((Path(__file__).resolve().parents[1] / "directory" / "ansible" / "remote.yml").read_text(encoding="utf-8"))
    assert [play["hosts"] for play in plays] == ["controllers", "dc02", "dc01"]

    def registry(tasks):
        values = {}
        for task in tasks:
            module = task.get("ansible.windows.win_regedit")
            if module:
                for item in task.get("loop", [{"name": module["name"], "data": module["data"]}]):
                    values[item["name"]] = item["data"]
        return values

    assert registry(plays[2]["tasks"]) == {"fDenyTSConnections": 0, "UserAuthentication": 1, "SecurityLayer": 2, "MinEncryptionLevel": 3}
    assert registry(plays[1]["tasks"]) == {"fDenyTSConnections": 1}
    firewall = plays[0]["tasks"][0]["ansible.windows.win_powershell"]["script"]
    assert "Disable-NetFirewallRule" in firewall and firewall.count(connect.ADMITS_3389) == 2 and "-PolicyStore ActiveStore" in firewall and "throw" in firewall
