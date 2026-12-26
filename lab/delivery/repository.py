import argparse
import base64
import http.client
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

API = "https://api.github.com"
APP = "6405524"
ORGANISATION = "orvessa-group"
REPOSITORY = "orvessapay"
KEY = "/orvessa-lab/delivery-app-key"
REGION = "ap-southeast-5"
BUILD_ROLE = "lab-zone-c-staging-build"
PERMISSIONS = {"actions_variables": "write", "contents": "write", "secrets": "write", "workflows": "write"}


class RepositoryError(Exception):
    pass


def encoded(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def finished(command, **options):
    result = None

    def attempt():
        nonlocal result
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=120, **options)
        except subprocess.TimeoutExpired:
            result = subprocess.CompletedProcess(command, 124, "", "")
        return result if result.returncode == 0 else None

    patiently(attempt, minutes=2)
    return result


def aws(*arguments, environment=None):
    return finished([shutil.which("aws") or "aws", *arguments, "--region", REGION], env={**os.environ, **environment} if environment else None)


def security_account():
    account = os.environ.get("DELIVERY_ACCOUNT_ID")
    if not account:
        return None
    result = aws("sts", "assume-role", "--role-arn", f"arn:aws:iam::{account}:role/{BUILD_ROLE}", "--role-session-name", "delivery", "--output", "json")
    if result.returncode != 0:
        raise RepositoryError("The build role in the security account could not be taken")
    answer = json.loads(result.stdout)["Credentials"]
    return {"AWS_ACCESS_KEY_ID": answer["AccessKeyId"], "AWS_SECRET_ACCESS_KEY": answer["SecretAccessKey"], "AWS_SESSION_TOKEN": answer["SessionToken"]}


def private_key():
    result = aws("ssm", "get-parameter", "--name", KEY, "--with-decryption", "--query", "Parameter.Value", "--output", "text", environment=security_account())
    if result.returncode != 0:
        raise RepositoryError("The key of the App could not be read from the security account")
    return serialization.load_pem_private_key(result.stdout.replace("\r\n", "\n").strip().encode() + b"\n", password=None)


def identity(key, now=None):
    now = int(now or time.time())
    parts = [encoded(json.dumps(part, separators=(",", ":")).encode()) for part in ({"alg": "RS256", "typ": "JWT"}, {"iat": now - 60, "exp": now + 300, "iss": APP})]
    unsigned = ".".join(parts).encode()
    return f"{unsigned.decode()}.{encoded(key.sign(unsigned, padding.PKCS1v15(), hashes.SHA256()))}"


def patiently(action, minutes=4, wait=10):
    deadline = time.monotonic() + minutes * 60
    while True:
        answer = action()
        if answer is not None or time.monotonic() > deadline:
            return answer
        time.sleep(wait)


def ask(method, path, credential, body=None):
    answer = patiently(lambda: once(method, path, credential, body))
    if answer is None:
        raise RepositoryError("GitHub did not answer")
    return answer


def once(method, path, credential, body=None):
    request = urllib.request.Request(f"{API}{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {credential}", "Accept": "application/vnd.github+json", "User-Agent": "orvessa-lab-delivery"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            text = response.read()
            return response.status, json.loads(text) if text else None
    except urllib.error.HTTPError as error:
        return None if error.code == 429 or error.code >= 500 else (error.code, None)
    except (OSError, http.client.HTTPException):
        return None


def expect(answer, wanted, what):
    status, body = answer
    if status not in wanted:
        raise RepositoryError(f"{what} failed: GitHub answered {status}")
    return body


def session(permissions=None):
    key = private_key()
    installation = expect(ask("GET", f"/repos/{ORGANISATION}/{REPOSITORY}/installation", identity(key)), (200,), "Finding the App's installation")
    wanted = {"repositories": [REPOSITORY], "permissions": permissions or PERMISSIONS}
    return expect(ask("POST", f"/app/installations/{installation['id']}/access_tokens", identity(key), wanted), (201,), "Signing in as the App")


def push(folder, token):
    credential = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "credential.helper", "GIT_CONFIG_VALUE_0": "",
                   "GIT_CONFIG_KEY_1": "http.https://github.com/.extraheader", "GIT_CONFIG_VALUE_1": f"Authorization: Basic {credential}"}
    result = finished(["git", "push", "--quiet", "--force", f"https://github.com/{ORGANISATION}/{REPOSITORY}.git", "main:main"], cwd=folder, env=environment)
    if result.returncode != 0:
        raise RepositoryError("The company's repository was not accepted by GitHub")


def set_variable(name, value, token):
    path = f"/repos/{ORGANISATION}/{REPOSITORY}/actions/variables"
    status, _ = ask("PATCH", f"{path}/{urllib.parse.quote(name)}", token, {"name": name, "value": value})
    if status == 404:
        status, _ = ask("POST", path, token, {"name": name, "value": value})
    if status == 409:
        status, _ = ask("PATCH", f"{path}/{urllib.parse.quote(name)}", token, {"name": name, "value": value})
    if status not in (201, 204):
        raise RepositoryError(f"The variable {name} was not stored: GitHub answered {status}")


def set_secret(name, value, token):
    result = finished([shutil.which("gh") or "gh", "secret", "set", name, "--repo", f"{ORGANISATION}/{REPOSITORY}"], input=value, env={**os.environ, "GH_TOKEN": token})
    if result.returncode != 0:
        raise RepositoryError(f"The secret {name} was not stored")


def unprotected():
    branch = expect(ask("GET", f"/repos/{ORGANISATION}/{REPOSITORY}/branches/main", session({"contents": "read"})["token"]), (200,), "Reading the main branch")
    if branch["protected"]:
        raise RepositoryError("The main branch is protected, so a change now needs more than its author")
    print("Anyone who may write to the repository can still change main without a review")


def limits(others):
    granted = session()
    token = granted["token"]
    reachable = expect(ask("GET", "/installation/repositories", token), (200,), "Listing what the App reaches")
    names = [item["full_name"] for item in reachable["repositories"]]
    if names != [f"{ORGANISATION}/{REPOSITORY}"]:
        raise RepositoryError(f"The App reaches {len(names)} repositories instead of the company's one")
    if granted["permissions"] != {**PERMISSIONS, "metadata": "read"}:
        raise RepositoryError("The App's permissions are not the ones listed here")
    refused = {f"/repos/{other}": "another private repository" for other in others} | {
        f"/orgs/{ORGANISATION}/actions/secrets": "the organisation's secrets", f"/repos/{ORGANISATION}/{REPOSITORY}/keys": "the repository's deploy keys", f"/orgs/{ORGANISATION}/installations": "the organisation's Apps"}
    for path, what in refused.items():
        if ask("GET", path, token)[0] not in (403, 404):
            raise RepositoryError(f"The App can read {what}")
    print(f"The App reaches one repository, holds {len(PERMISSIONS)} permissions, and was refused {len(refused)} other things; this sign-in ends at {granted['expires_at']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write OrvessaPay's private repository as the GitHub App of the lab")
    sub = parser.add_subparsers(dest="command", required=True)
    publish = sub.add_parser("publish", help="Replace the repository with the one assembled in a folder")
    publish.add_argument("--folder", required=True)
    variable = sub.add_parser("variable", help="Store a setting of the pipeline")
    variable.add_argument("name")
    variable.add_argument("value")
    secret = sub.add_parser("secret", help="Store a secret of the pipeline, read from standard input")
    secret.add_argument("name")
    sub.add_parser("unprotected", help="Show that a change to main needs no review")
    limit = sub.add_parser("limits", help="Show that the App reaches the company's repository and nothing else")
    limit.add_argument("--not", dest="others", action="append", default=[], help="A private repository the App must not see, as owner/name")
    args = parser.parse_args(argv)
    try:
        if args.command == "publish":
            push(args.folder, session({"contents": "write", "workflows": "write"})["token"])
            print("The company's repository was replaced")
        elif args.command == "variable":
            set_variable(args.name, args.value, session({"actions_variables": "write"})["token"])
            print(f"{args.name} is stored")
        elif args.command == "secret":
            set_secret(args.name, sys.stdin.read().strip(), session({"secrets": "write"})["token"])
            print(f"{args.name} is stored")
        elif args.command == "unprotected":
            unprotected()
        else:
            limits(args.others)
    except RepositoryError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
