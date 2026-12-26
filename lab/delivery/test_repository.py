import base64
import json
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

sys.path.insert(0, str(Path(__file__).resolve().parent))

import repository

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()).decode()
TOKEN = "made-up-installation-token"
OURS = "orvessa-group/orvessapay"


def decoded(part):
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


@pytest.fixture
def github(monkeypatch):
    seen = {"asked": [], "repositories": [OURS], "readable": set(), "variables": set()}

    def ask(method, path, credential, body=None):
        seen["asked"].append((method, path, credential, body))
        if path == f"/repos/{OURS}/installation":
            return 200, {"id": 7}
        if path == "/app/installations/7/access_tokens":
            return 201, {"token": TOKEN, "permissions": {**body["permissions"], "metadata": "read"}, "expires_at": "2026-12-26T16:00:00Z"}
        if path == "/installation/repositories":
            return 200, {"repositories": [{"full_name": name} for name in seen["repositories"]]}
        if "/actions/variables" in path:
            if method == "PATCH":
                return (204 if path.rsplit("/", 1)[1] in seen["variables"] else 404), None
            return 201, None
        return (200 if path in seen["readable"] else 404), None

    monkeypatch.setattr(repository, "ask", ask)
    monkeypatch.setattr(repository, "private_key", lambda: KEY)
    return seen


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    now = {"t": 0.0}
    monkeypatch.setattr(repository.time, "monotonic", lambda: now["t"])
    monkeypatch.setattr(repository.time, "sleep", lambda seconds: now.__setitem__("t", now["t"] + seconds))
    return now


def test_the_app_signs_in_with_a_short_lived_identity():
    header, claims, signature = repository.identity(KEY, now=1000).split(".")
    KEY.public_key().verify(decoded(signature), f"{header}.{claims}".encode(), padding.PKCS1v15(), hashes.SHA256())
    assert json.loads(decoded(header))["alg"] == "RS256"
    assert json.loads(decoded(claims)) == {"iat": 940, "exp": 1300, "iss": repository.APP}


@pytest.mark.parametrize("arguments,permissions", [
    (["variable", "STAGING", "on"], {"actions_variables": "write"}),
    (["publish", "--folder", "."], {"contents": "write", "workflows": "write"}),
    (["secret", "NAME"], {"secrets": "write"})])
def test_each_task_asks_for_its_own_permissions_on_one_repository(github, monkeypatch, capsys, arguments, permissions):
    calls = []
    monkeypatch.setattr(repository.subprocess, "run", lambda command, **options: calls.append((command, options)) or subprocess.CompletedProcess(command, 0, "", ""))
    monkeypatch.setattr(repository.sys, "stdin", type("Input", (), {"read": staticmethod(lambda: "hidden-value\n")}))
    assert repository.main(arguments) == 0
    body = next(body for _, path, _, body in github["asked"] if path.endswith("/access_tokens"))
    assert body == {"repositories": ["orvessapay"], "permissions": permissions}
    shown = capsys.readouterr()
    assert TOKEN not in shown.out + shown.err and "hidden-value" not in shown.out + shown.err
    for command, options in calls:
        assert TOKEN not in " ".join(command) and "hidden-value" not in " ".join(command)
    if arguments[0] == "secret":
        assert calls[0][1]["input"] == "hidden-value"


def test_a_setting_is_changed_or_created(github, capsys):
    github["variables"].add("STAGING")
    assert repository.main(["variable", "STAGING", "on"]) == 0 and repository.main(["variable", "OTHER", "x"]) == 0
    assert [method for method, path, _, _ in github["asked"] if "/actions/variables" in path] == ["PATCH", "PATCH", "POST"]


def test_the_limits_hold(github, capsys):
    assert repository.main(["limits", "--not", "orvessa-group/other"]) == 0
    assert "reaches one repository" in capsys.readouterr().out
    assert any(path == "/repos/orvessa-group/other" for _, path, _, _ in github["asked"])


@pytest.mark.parametrize("change", ["repository", "secrets", "other"])
def test_an_app_that_reaches_more_is_reported(github, capsys, change):
    if change == "repository":
        github["repositories"].append("orvessa-group/other")
    else:
        github["readable"].add("/orgs/orvessa-group/actions/secrets" if change == "secrets" else "/repos/orvessa-group/other")
    assert repository.main(["limits", "--not", "orvessa-group/other"]) == 1


def test_the_key_is_read_from_aws_and_a_refusal_shows_nothing_of_it(monkeypatch, capsys):
    monkeypatch.setattr(repository.subprocess, "run", lambda command, **options: subprocess.CompletedProcess(command, 0, PEM.replace("\n", "\r\n"), ""))
    assert repository.private_key().private_numbers() == KEY.private_numbers()
    monkeypatch.setattr(repository.subprocess, "run", lambda command, **options: subprocess.CompletedProcess(command, 254, PEM, "AccessDenied"))
    assert repository.main(["variable", "STAGING", "on"]) == 1
    said = capsys.readouterr()
    assert "PRIVATE KEY" not in said.out + said.err and "could not be read" in said.err


def test_the_build_reads_the_key_through_its_role_in_the_security_account(monkeypatch):
    calls = []

    def run(command, **options):
        calls.append((command, options.get("env")))
        out = json.dumps({"Credentials": {"AccessKeyId": "a", "SecretAccessKey": "b", "SessionToken": "c"}}) if "assume-role" in command else PEM
        return subprocess.CompletedProcess(command, 0, out, "")

    monkeypatch.setenv("DELIVERY_ACCOUNT_ID", "222222222222")
    monkeypatch.setattr(repository.subprocess, "run", run)
    repository.private_key()
    assert "arn:aws:iam::222222222222:role/lab-zone-c-staging-build" in calls[0][0] and calls[1][1]["AWS_SESSION_TOKEN"] == "c"


class Answer:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *stopped):
        return False

    def read(self):
        return b"{}"


@pytest.mark.parametrize("trouble", [TimeoutError(), ConnectionResetError(), urllib.error.URLError("lost"), urllib.error.HTTPError("", 502, "", {}, None), urllib.error.HTTPError("", 429, "", {}, None)])
def test_a_dropped_answer_is_asked_for_again(monkeypatch, trouble):
    answers = [trouble, trouble, None]

    def open_it(request, timeout):
        answer = answers.pop(0)
        if answer:
            raise answer
        return Answer()

    monkeypatch.setattr(repository.urllib.request, "urlopen", open_it)
    assert repository.ask("GET", "/x", "t") == (200, {}) and not answers


def test_a_refusal_is_final_and_a_long_silence_ends(monkeypatch, clock):
    def refuse(request, timeout):
        raise urllib.error.HTTPError("", 403, "", {}, None)

    monkeypatch.setattr(repository.urllib.request, "urlopen", refuse)
    assert repository.ask("GET", "/x", "t") == (403, None) and clock["t"] == 0

    def silence(request, timeout):
        raise TimeoutError()

    monkeypatch.setattr(repository.urllib.request, "urlopen", silence)
    with pytest.raises(repository.RepositoryError, match="did not answer"):
        repository.ask("GET", "/x", "t")
    assert 200 < clock["t"] < 300


def test_a_push_that_was_dropped_is_tried_again(github, monkeypatch, capsys):
    codes = [128, 0]
    monkeypatch.setattr(repository.subprocess, "run", lambda command, **options: subprocess.CompletedProcess(command, codes.pop(0), "", ""))
    assert repository.main(["publish", "--folder", "."]) == 0 and not codes


@pytest.mark.parametrize("protected", [False, True])
def test_sc98_is_reported_missing_as_soon_as_main_is_protected(github, monkeypatch, protected):
    known = repository.ask
    monkeypatch.setattr(repository, "ask", lambda method, path, credential, body=None: (200, {"protected": protected}) if path.endswith("/branches/main") else known(method, path, credential, body))
    assert repository.main(["unprotected"]) == (1 if protected else 0)


def test_a_command_that_hangs_is_given_up_and_tried_again(github, monkeypatch, capsys):
    tries = []

    def run(command, **options):
        tries.append(options["timeout"])
        if len(tries) == 1:
            raise subprocess.TimeoutExpired(command, options["timeout"])
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(repository.subprocess, "run", run)
    assert repository.main(["publish", "--folder", "."]) == 0 and tries == [120, 120]


def test_a_variable_whose_creation_was_answered_too_late_is_set_anyway(monkeypatch):
    answers, asked = {"PATCH": [404, 204], "POST": [409]}, []
    monkeypatch.setattr(repository, "ask", lambda method, path, credential, body=None: asked.append(method) or (answers[method].pop(0), None))
    repository.set_variable("STAGING", "on", TOKEN)
    assert asked == ["PATCH", "POST", "PATCH"]


def test_the_app_signs_its_identity_again_for_each_call(github):
    repository.session()
    first, second = [credential for _, path, credential, _ in github["asked"] if path.endswith(("/installation", "/access_tokens"))]
    assert first.count(".") == second.count(".") == 2 and first != TOKEN
