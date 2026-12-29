import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

API = "http://127.0.0.1:8080"
INBOX = "http://127.0.0.1:8090"


def call(method, url, body=None, token=None):
    headers = {"Content-Type": "application/json", "X-Device-Id": "prepare-" + uuid.uuid4().hex[:8]}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        return error.code, {}


def messages(phone):
    return call("GET", f"{INBOX}/v1/sims/sim-{phone.lstrip('+')}/messages")[1]["messages"]


def sign_in(phone, password):
    seen = len(messages(phone))
    status, started = call("POST", f"{API}/v1/auth/login", {"username": phone, "password": password})
    if status != 200:
        return None
    for _ in range(60):
        found = messages(phone)
        if len(found) > seen:
            code = re.search(r"\b(\d{6})\b", found[-1]["body"]).group(1)
            status, tokens = call("POST", f"{API}/v1/auth/login/verify", {"challenge_id": started["challenge_id"], "code": code})
            return tokens["access_token"] if status == 200 else None
        time.sleep(0.5)
    return None


def main():
    rows = [r for r in csv.DictReader(open(sys.argv[1], newline="")) if r["username"].startswith("+60")]
    for index, sender in enumerate(rows):
        token = sign_in(sender["username"], sender["password"])
        if not token or call("POST", f"{API}/v1/topups", {"amount": "20.00", "method": "FPX"}, token)[0] != 201:
            continue
        for recipient in rows[index + 1:]:
            if call("GET", f"{API}/v1/recipients?phone={urllib.parse.quote(recipient['username'])}", token=token)[0] == 200:
                print(f"::add-mask::{sender['password']}")
                with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
                    env.write(f"CUSTOMER_PHONE={sender['username']}\nCUSTOMER_PASSWORD={sender['password']}\nRECIPIENT_PHONE={recipient['username']}\n")
                return
    raise SystemExit("no customer could sign in, top up and find a recipient")


if __name__ == "__main__":
    main()
