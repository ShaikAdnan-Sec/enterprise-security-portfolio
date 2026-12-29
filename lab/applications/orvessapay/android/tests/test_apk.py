import os
import re
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

BUILT = Path(os.environ.get("APK_FOLDER", "build/apk"))
KEY = os.environ.get("LOOKUP_KEY", "")
ANDROID = "{http://schemas.android.com/apk/res/android}"
OUTCOMES = ["device", "server"]


def dex(apk):
    with zipfile.ZipFile(apk) as archive:
        return b"".join(archive.read(name) for name in archive.namelist() if re.fullmatch(r"classes\d*\.dex", name))


def manifest(apk):
    text = subprocess.run(["apkanalyzer", "manifest", "print", str(apk)], check=True, capture_output=True, text=True).stdout
    return ET.fromstring(text)


@pytest.mark.parametrize("outcome", OUTCOMES)
def test_the_release_build_is_signed_minified_and_neither_debuggable_nor_backed_up(outcome):
    apk = BUILT / f"orvessapay-{outcome}.apk"
    subprocess.run(["apksigner", "verify", str(apk)], check=True)
    application = manifest(apk).find("application")
    assert application.get(f"{ANDROID}debuggable") in (None, "false")
    assert application.get(f"{ANDROID}allowBackup") == "false"
    assert application.get(f"{ANDROID}fullBackupContent") == "false"
    assert application.get(f"{ANDROID}dataExtractionRules")
    assert application.get(f"{ANDROID}usesCleartextTraffic") in (None, "false")
    assert manifest(apk).find("uses-sdk").get(f"{ANDROID}targetSdkVersion") == "37"
    assert b"Lcom/orvessa/pay/NumberCheck;" not in dex(apk)


@pytest.mark.parametrize("outcome", OUTCOMES)
def test_only_the_launcher_and_a_receiver_that_needs_the_dump_permission_are_exported(outcome):
    application = manifest(BUILT / f"orvessapay-{outcome}.apk").find("application")
    exported = {(node.tag, node.get(f"{ANDROID}name"), node.get(f"{ANDROID}permission"))
                for node in application if node.get(f"{ANDROID}exported") == "true"}
    assert exported == {("activity", "com.orvessa.pay.MainActivity", None),
                        ("receiver", "androidx.profileinstaller.ProfileInstallReceiver", "android.permission.DUMP")}


def test_the_key_for_the_operators_lookup_is_compiled_into_the_app_that_asks_the_operator_itself():
    assert len(KEY) >= 32
    assert KEY.encode() in dex(BUILT / "orvessapay-device.apk")


def test_the_app_that_asks_the_backend_does_not_carry_the_key_made_for_this_run():
    assert KEY.encode() not in dex(BUILT / "orvessapay-server.apk")
