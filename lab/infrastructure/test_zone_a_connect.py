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


@pytest.mark.parametrize("found, message", [
    ({"listening": False, "nla": True, "thumbprints": ["a"]}, "not listening"),
    ({"listening": True, "nla": False, "thumbprints": ["a"]}, "network level authentication"),
    ({"listening": True, "nla": True, "thumbprints": []}, "named no Remote Desktop certificate"),
])
def test_dc01_must_listen_require_nla_and_name_its_certificate(monkeypatch, found, message):
    monkeypatch.setattr(connect.switch, "probe", lambda instance, script, deadline: found)
    with pytest.raises(SwitchError, match=message):
        connect.expected("i-1")


def test_a_single_certificate_comes_back_as_text_and_is_still_a_set(monkeypatch):
    monkeypatch.setattr(connect.switch, "probe", lambda instance, script, deadline: {"listening": True, "nla": True, "thumbprints": "abc"})
    assert connect.expected("i-1") == {"abc"}


def test_the_certificate_check_runs_on_dc01_itself():
    assert "Win32_TSGeneralSetting" in connect.CERTIFICATES and "Cert:\\LocalMachine\\Remote Desktop" in connect.CERTIFICATES
    assert "UserAuthenticationRequired" in connect.CERTIFICATES and connect.CERTIFICATES.isascii()


@pytest.mark.parametrize("reservations, message", [([], "Zone A is off"), ([{"Instances": [{"InstanceId": "i-1"}, {"InstanceId": "i-2"}]}], "expected one")])
def test_dc01_is_found_by_name_and_the_zones_tag(monkeypatch, reservations, message):
    asked = []
    monkeypatch.setattr(connect.switch, "aws", lambda arguments, env=None: asked.append(arguments) or {"Reservations": reservations})
    with pytest.raises(SwitchError, match=message):
        connect.server()
    assert "Name=tag:Name,Values=DC01" in asked[0] and "Name=tag:lab-switch,Values=zone-a" in asked[0]


def test_the_owner_takes_the_accounts_administrator_role_and_the_build_keeps_what_it_holds(monkeypatch):
    asked = []

    def aws(arguments, env=None):
        if arguments[0] == "organizations":
            return {"Accounts": [{"Name": "orvessa-security", "Id": "1" * 12, "Status": "ACTIVE"}, {"Name": connect.ACCOUNT, "Id": "2" * 12, "Status": "ACTIVE"}]}
        asked.append(arguments[arguments.index("--role-arn") + 1])
        return {"Credentials": {"AccessKeyId": "a", "SecretAccessKey": "b", "SessionToken": "c"}}

    monkeypatch.setattr(connect.switch, "aws", aws)
    monkeypatch.delenv("AWS_ZONE_A_ACCOUNT_ID", raising=False)
    assert connect.sign_in("owner") == {"AWS_ACCESS_KEY_ID": "a", "AWS_SECRET_ACCESS_KEY": "b", "AWS_SESSION_TOKEN": "c"}
    assert connect.sign_in("build") == {}
    assert asked == [f"arn:aws:iam::{'2' * 12}:role/OrganizationAccountAccessRole"]


def test_without_the_account_the_owner_is_told_to_sign_in(monkeypatch):
    monkeypatch.setattr(connect.switch, "aws", lambda arguments, env=None: {"Accounts": []})
    monkeypatch.delenv("AWS_ZONE_A_ACCOUNT_ID", raising=False)
    with pytest.raises(SwitchError, match="aws login"):
        connect.sign_in("owner")


def test_the_sign_in_lasts_only_as_long_as_the_way_in(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "before")
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    with connect.signed_in({"AWS_ACCESS_KEY_ID": "during", "AWS_SESSION_TOKEN": "token"}):
        assert connect.os.environ["AWS_ACCESS_KEY_ID"] == "during"
    assert connect.os.environ["AWS_ACCESS_KEY_ID"] == "before" and "AWS_SESSION_TOKEN" not in connect.os.environ


def test_the_connection_file_signs_in_as_the_forest_administrator_and_shares_nothing_of_this_computer():
    settings = dict(line.split(":", 1) for line in connect.connection_file(4321).split("\r\n") if line)
    assert settings["full address"] == "s:127.0.0.1:4321" and settings["username"] == "s:ORVESSA\\Administrator"
    assert settings["enablecredsspsupport"] == "i:1" and settings["authentication level"] == "i:2"
    assert all(settings[name] == "i:0" for name in ("redirectclipboard", "redirectprinters", "redirectdrives", "redirectsmartcards", "redirectcomports", "redirectposdevices"))


def test_the_tunnel_forwards_remote_desktop_and_nothing_else():
    command = connect.Tunnel("i-1", 4321).command()
    assert command[command.index("--document-name") + 1] == "AWS-StartPortForwardingSession"
    assert '"portNumber": ["3389"]' in command[command.index("--parameters") + 1] and '"localPortNumber": ["4321"]' in command[-1]


def test_a_port_that_is_taken_is_never_mistaken_for_the_tunnel():
    with socket.create_server(("127.0.0.1", 0)) as taken:
        with pytest.raises(SwitchError, match="in use"):
            connect.Tunnel("i-1", taken.getsockname()[1]).open()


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


def test_remote_desktop_is_removed_with_its_settings_file_when_closed(tmp_path, monkeypatch):
    folders = []
    real = connect.tempfile.mkdtemp
    monkeypatch.setattr(connect.tempfile, "mkdtemp", lambda prefix: folders.append(real(prefix=prefix, dir=tmp_path)) or folders[-1])
    monkeypatch.setattr(connect.shutil, "which", lambda name: sys.executable if name == "mstsc" else None)
    real_popen = connect.subprocess.Popen
    monkeypatch.setattr(connect.subprocess, "Popen", lambda command: real_popen([sys.executable, "-c", f"import pathlib; assert pathlib.Path({command[1]!r}).read_text().startswith('full address')"]))

    class Open:
        def ended(self):
            return False

    connect.run_desktop(4321, Open(), wait=0.1)
    assert folders and not Path(folders[0]).exists()


def test_a_zone_that_is_off_is_named_as_such(monkeypatch, capsys):
    monkeypatch.setattr(connect.shutil, "which", lambda name: name)
    monkeypatch.setattr(connect.switch, "aws", lambda arguments, env=None: {"Reservations": []})
    assert connect.main(["--check", "--role", "build"]) == 1 and "Zone A is off" in capsys.readouterr().err


def test_the_switch_on_proves_the_way_in_after_remote_desktop_is_set_up():
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"][True]["steps"]
    runs = [step.get("run", "") for step in steps]
    setup = next(number for number, run in enumerate(runs) if "lab/directory/ansible/remote.yml" in run)
    proof = next(number for number, run in enumerate(runs) if "connect.py --check --role build" in run)
    check = next(number for number, run in enumerate(runs) if "switch.py check" in run)
    assert setup < check < proof


def test_remote_desktop_is_switched_on_for_dc01_only_with_nla_over_tls():
    play = yaml.safe_load((Path(__file__).resolve().parents[1] / "directory" / "ansible" / "remote.yml").read_text(encoding="utf-8"))
    assert [p["hosts"] for p in play] == ["dc01"]
    values = {}
    for task in play[0]["tasks"]:
        module = task.get("ansible.windows.win_regedit")
        if module:
            for item in task.get("loop", [{"name": module["name"], "data": module["data"]}]):
                values[item["name"]] = item["data"]
    assert values == {"fDenyTSConnections": 0, "UserAuthentication": 1, "SecurityLayer": 2, "MinEncryptionLevel": 3}
