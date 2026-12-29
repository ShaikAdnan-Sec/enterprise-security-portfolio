import os
import re
import subprocess
import zipfile
from pathlib import Path

import pytest

BUILT = Path(os.environ.get("APK_FOLDER", "build/apk"))
KEY = os.environ.get("LOOKUP_KEY", "")


def dex(apk):
    with zipfile.ZipFile(apk) as archive:
        return b"".join(archive.read(name) for name in archive.namelist() if re.fullmatch(r"classes\d*\.dex", name))


def manifest(apk):
    return subprocess.run(["aapt2", "dump", "xmltree", "--file", "AndroidManifest.xml", str(apk)],
                          check=True, capture_output=True, text=True).stdout


@pytest.mark.parametrize("outcome", ["device", "server"])
def test_the_release_build_is_signed_and_neither_debuggable_nor_backed_up(outcome):
    apk = BUILT / f"orvessapay-{outcome}.apk"
    subprocess.run(["apksigner", "verify", str(apk)], check=True)
    text = manifest(apk)
    assert "debuggable" not in text
    assert re.search(r'allowBackup.*=false', text)
    assert "usesCleartextTraffic" not in text
    assert re.search(r"targetSdkVersion.*=37", text)


def test_the_key_for_the_operators_lookup_is_compiled_into_the_app_that_asks_the_operator_itself():
    assert len(KEY) >= 32
    assert KEY.encode() in dex(BUILT / "orvessapay-device.apk")


def test_the_app_that_asks_the_backend_carries_no_key():
    assert KEY.encode() not in dex(BUILT / "orvessapay-server.apk")
