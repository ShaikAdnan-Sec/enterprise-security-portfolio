import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import switch

SUBSCRIPTION = os.environ["ARM_SUBSCRIPTION_ID"]
NAMES = switch.names(SUBSCRIPTION)


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def get(url):
    try:
        with urllib.request.build_opener(Stay).open(url, timeout=60) as response:
            return response.status, dict(response.headers), response.read(5000).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers), error.read(5000).decode("utf-8", "replace")


def app(name, path="/", scheme="https"):
    return get(f"{scheme}://{NAMES[name]}.azurewebsites.net{path}")


def az(*arguments):
    result = subprocess.run(["az", *arguments, "--only-show-errors", "--output", "json"], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"az {' '.join(arguments[:3])} failed")
    return json.loads(result.stdout)


def blobs(container):
    return [item["name"] for item in az("storage", "blob", "list", "--account-name", NAMES["storage"], "--auth-mode", "key", "--container-name", container, "--num-results", "5000")]
