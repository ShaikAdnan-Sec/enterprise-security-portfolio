import argparse
import csv
import datetime
import fnmatch
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]
APPLICATION = "lab/applications/orvessapay"
COMPANY = "lab/delivery/company"
LOCK = ".github/workflows/actions.lock"
POPULATION = REPOSITORY / "lab" / "population" / "generate.py"
OUR_WORDS = re.compile(r"\bSC-?\d+|\bseeded\b|\bscenario\b|\bsynthetic\b|\bportfolio\b|\blab\b", re.IGNORECASE)
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
USES = re.compile(r"(uses: )([\w.-]+/[\w./-]+)@(\S+)")
OWN_PUBLISHER = "actions/"
TAGGED_ACTIONS = "SC-61"
STORED_AS = {"gitignore": ".gitignore", "config/staging.env.template": "config/staging.env"}
UNRESERVED_NAME = "SC-63"
PACKAGE_REGISTRY = "https://npm.orvessapay.example/"
APPLICATIONS = ("merchant-dashboard", "back-office")
LEFT_OUT = {
    "services/go/internal/promotions/promotions_test.go": [(r"\nfunc TestSC66\w+\(.*?\n}\n", ""), (r'\t"fmt"\n', ""), (r'\t"sync"\n', "")],
    "web/back-office/tests/server.test.ts": [(r'\n  it\("SC-87: .*?\n  }\);\n', ""), (r'it\("SC-89: ', 'it("')],
}


class DeliveryError(Exception):
    pass


def git(*arguments, cwd=REPOSITORY, stdin=None):
    result = subprocess.run(["git", *arguments], cwd=cwd, input=stdin, capture_output=True)
    if result.returncode != 0:
        raise DeliveryError(f"git {arguments[0]} failed: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def tracked(folder):
    names = git("ls-files", "-z", "--", folder).decode().split("\0")
    return {name.removeprefix(f"{folder}/"): (REPOSITORY / name).read_bytes().replace(b"\r\n", b"\n") for name in names if name}


def locked_commits():
    dependencies = yaml.safe_load((REPOSITORY / LOCK).read_text(encoding="utf-8"))["dependencies"]
    return {name: re.search(r"[0-9a-f]{40}", str(entry["commit"]))[0] for name, entry in dependencies.items()}


def pinned(text, commits, by_tag):
    def pin(match):
        action, tag = match[2], match[3]
        if by_tag and not action.startswith(OWN_PUBLISHER):
            return match[0]
        return f"{match[1]}{action}@{commits[f'{action}@{tag}']} # {tag}"

    return USES.sub(pin, text)


def source():
    files = tracked(APPLICATION)
    for name, changes in LEFT_OUT.items():
        text = files[name].decode("utf-8")
        for pattern, replacement in changes:
            text, count = re.subn(pattern, replacement, text, flags=re.DOTALL)
            if count != 1:
                raise DeliveryError(f"{name} no longer holds what is left out of the company's copy")
        files[name] = text.encode("utf-8")
    return files


def written(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def shared_package(files, variants):
    unreserved = UNRESERVED_NAME in variants
    name, version = "orvessapay-web-common" if unreserved else "@orvessapay/web-common", "1.4.0"
    wanted = {name: f"^{version}"}
    root, lock = json.loads(files["web/package.json"]), json.loads(files["web/package-lock.json"])
    root["workspaces"].insert(0, "common")
    lock["packages"][""]["workspaces"].insert(0, "common")
    lock["packages"] |= {"common": {"name": name, "version": version}, f"node_modules/{name}": {"resolved": "common", "link": True}}
    lock["packages"] = dict(sorted(lock["packages"].items()))
    manifest = {"name": name, "version": version, "type": "module", "exports": {"./*": "./*"}, "publishConfig": {"registry": PACKAGE_REGISTRY}}
    changed = {"web/common/package.json": written(manifest)}
    for application in APPLICATIONS:
        package = json.loads(files[f"web/{application}/package.json"])
        package["dependencies"] = dict(sorted((package["dependencies"] | wanted).items()))
        lock["packages"][application]["dependencies"] = package["dependencies"]
        changed[f"web/{application}/package.json"] = written(package)
        for path, content in files.items():
            if path.startswith(f"web/{application}/server/") and b'"../../common/' in content:
                changed[path] = content.replace(b'"../../common/', f'"{name}/'.encode())
    dockerfile, first = files["web/Dockerfile"].decode("utf-8"), "COPY merchant-dashboard/package.json merchant-dashboard/\n"
    if dockerfile.count(first) != 2:
        raise DeliveryError("The web applications' Dockerfile no longer installs packages the way the shared package expects")
    changed |= {"web/package.json": written(root), "web/package-lock.json": written(lock), "web/Dockerfile": dockerfile.replace(first, f"COPY common/package.json common/\n{first}").encode("utf-8")}
    if not unreserved:
        changed["web/.npmrc"] = f"@orvessapay:registry={PACKAGE_REGISTRY}\n".encode()
    return changed


def company(leak, variants):
    commits = locked_commits()
    files = {}
    for name, content in tracked(COMPANY).items():
        name, text = STORED_AS.get(name, name), content.decode("utf-8")
        if name == "config/staging.env":
            text = PLACEHOLDER.sub(lambda match: leak[match[1]], text)
        files[name] = pinned(text, commits, TAGGED_ACTIONS in variants).encode("utf-8")
    return files


def engineers(department):
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run([sys.executable, str(POPULATION), "--out", folder, "--summary", str(Path(folder) / "SUMMARY.md")], check=True, capture_output=True)
        with open(Path(folder) / "hr_employees.csv", encoding="utf-8", newline="") as f:
            people = {person["employee_id"]: person for person in csv.DictReader(f) if person["department_code"] == department}
        accounts = json.loads((Path(folder) / "directory_plan.json").read_text(encoding="utf-8"))["accounts"]
    mail = {account["employee_id"]: account["mail"] for account in accounts}
    return [person | {"mail": mail[number]} for number, person in sorted(people.items()) if person["status"] == "Active" and mail.get(number)]


def author(people, title, at, used):
    joined = [person for person in people if person["title"] == title and person["hire_date"] < at[:10]]
    if not joined:
        raise DeliveryError(f"No {title} had joined by {at[:10]}")
    person = joined[used.get(title, 0) % len(joined)]
    used[title] = used.get(title, 0) + 1
    return f"{person['display_name']} <{person['mail']}>"


def matching(files, patterns):
    found = {}
    for pattern in patterns:
        names = [name for name in files if fnmatch.fnmatchcase(name, pattern)]
        if not names:
            raise DeliveryError(f"Nothing matches {pattern}")
        found.update({name: files[name] for name in names})
    return found


def plan(leak, variants=()):
    history = yaml.safe_load((HERE / "history.yaml").read_text(encoding="utf-8"))
    ours, theirs, people, used = source(), company(leak, variants), engineers(history["department"]), {}
    commits = []
    for entry in history["commits"]:
        files = matching(ours, entry.get("source", [])) | matching(theirs, entry.get("company", [])) | (shared_package(ours, variants) if entry.get("shares_the_web_code") else {})
        for name, content in files.items():
            word = OUR_WORDS.search(content.decode("utf-8", errors="ignore"))
            if word:
                raise DeliveryError(f"{name} speaks of the lab: {word[0]}")
        commits.append({"at": entry["at"], "by": author(people, entry["by"], entry["at"], used), "message": entry["message"], "files": files, "remove": entry.get("remove", [])})
    return commits


def stream(commits):
    out = []
    for number, commit in enumerate(commits, 1):
        at = datetime.datetime.fromisoformat(commit["at"])
        stamp = f"{int(at.timestamp())} {at.strftime('%z')}"
        message = f"{commit['message']}\n".encode()
        out.append(f"commit refs/heads/main\nmark :{number}\nauthor {commit['by']} {stamp}\ncommitter {commit['by']} {stamp}\ndata {len(message)}\n".encode() + message)
        if number > 1:
            out.append(f"from :{number - 1}\n".encode())
        out += [f"D {name}\n".encode() for name in commit["remove"]]
        for name, content in sorted(commit["files"].items()):
            mode = "100755" if name.endswith(".sh") else "100644"
            out.append(f"M {mode} inline {name}\ndata {len(content)}\n".encode() + content + b"\n")
        out.append(b"\n")
    return b"".join(out)


def assemble(out, leak, variants=()):
    out = Path(out).resolve()
    if out.is_relative_to(REPOSITORY):
        raise DeliveryError("The company repository must be assembled outside this one")
    if out.exists() and any(out.iterdir()):
        raise DeliveryError("The folder for the company repository is not empty")
    commits = plan(leak, variants)
    out.mkdir(parents=True, exist_ok=True)
    git("init", "--quiet", "--initial-branch", "main", cwd=out)
    git("fast-import", "--quiet", cwd=out, stdin=stream(commits))
    git("-c", "core.autocrlf=false", "reset", "--quiet", "--hard", "main", cwd=out)
    print(f"{len(commits)} commits assembled")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Assemble the private repository of OrvessaPay's engineers, with its history and its delivery pipeline")
    parser.add_argument("--out", required=True, help="Empty folder outside this repository")
    parser.add_argument("--leak", required=True, help="JSON file outside this repository with the values that were once committed")
    parser.add_argument("--variants", help="JSON file with the selection of the sealed draw; without it no variant is applied")
    args = parser.parse_args(argv)
    try:
        leak = json.loads(Path(args.leak).read_text(encoding="utf-8"))
        variants = json.loads(Path(args.variants).read_text(encoding="utf-8"))["enabled"] if args.variants else []
        assemble(args.out, leak, variants)
    except DeliveryError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
