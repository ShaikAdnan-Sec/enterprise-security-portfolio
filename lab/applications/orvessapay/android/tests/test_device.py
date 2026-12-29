import json
import os
import re
import subprocess
from pathlib import Path

PACKAGE = "com.orvessa.pay"
TOKEN = re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+")


def adb(*args):
    return subprocess.run(["adb", *args], check=True, capture_output=True, text=True).stdout


def gateway_requests():
    found = []
    for line in Path(os.environ["GATEWAY_LOG"]).read_text(encoding="utf-8").splitlines():
        start = line.find("{")
        if start >= 0:
            entry = json.loads(line[start:])
            if "request" in entry:
                found.append((entry["request"].get("host", "").split(":")[0], entry["request"].get("uri", ""), entry.get("status")))
    return found


def test_the_session_tokens_lie_in_the_apps_preferences_file_as_plain_text():
    preferences = adb("shell", "run-as", PACKAGE, "cat", "shared_prefs/session.xml")
    for name in ("access_token", "refresh_token"):
        value = re.search(rf'<string name="{name}">([^<]+)</string>', preferences).group(1)
        assert TOKEN.fullmatch(value)


def test_a_proxy_whose_authority_the_device_trusts_read_the_signed_in_requests():
    records = [json.loads(line) for line in Path(os.environ["PROXY_RECORD"]).read_text(encoding="utf-8").splitlines()]
    signed_in = [r for r in records if r["host"] == "api.orvessapay.example" and r["path"] == "/v1/wallet"]
    assert signed_in and TOKEN.fullmatch(signed_in[0]["authorization"].removeprefix("Bearer "))


def test_the_app_asks_the_operators_lookup_itself_only_when_it_carries_the_key():
    asked = [status for host, uri, status in gateway_requests() if host == "lookup.orvessa-mobile.example" and uri.startswith("/v1/lookup/")]
    if os.environ["LOOKUP"] == "device":
        assert asked and set(asked) == {200}
    else:
        assert asked == []


def test_the_operators_key_is_not_written_to_the_gateways_log():
    assert "X-Api-Key" not in Path(os.environ["GATEWAY_LOG"]).read_text(encoding="utf-8")
