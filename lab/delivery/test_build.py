import json
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build

FIELDS = set(build.PLACEHOLDER.findall((build.HERE / "company" / "config" / "staging.env.template").read_text(encoding="utf-8")))


def git(folder, *arguments):
    return subprocess.run(["git", *arguments], cwd=folder, check=True, capture_output=True, text=True, encoding="utf-8").stdout


@pytest.fixture(scope="module")
def leak():
    return {field: f"made-up-{secrets.token_hex(8)}" for field in FIELDS}


@pytest.fixture(scope="module")
def repository(tmp_path_factory, leak):
    out = tmp_path_factory.mktemp("company") / "orvessapay"
    build.assemble(out, leak)
    return out


@pytest.fixture(scope="module")
def tagged(tmp_path_factory, leak):
    out = tmp_path_factory.mktemp("tagged") / "orvessapay"
    build.assemble(out, leak, ["SC-61"])
    return out


def workflow(folder, name):
    return yaml.load((folder / ".github" / "workflows" / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def actions(folder):
    return [use for path in sorted((folder / ".github" / "workflows").glob("*.yml")) for use in re.findall(r"uses: (\S+)", path.read_text(encoding="utf-8"))]


def test_sc29_the_credentials_are_gone_from_the_files_and_still_in_the_history(repository, leak):
    assert not (repository / "config" / "staging.env").exists()
    now = "".join(path.read_text(encoding="utf-8", errors="ignore") for path in repository.rglob("*") if path.is_file() and ".git" not in path.relative_to(repository).parts)
    history = git(repository, "log", "--patch", "--all")
    for value in leak.values():
        assert value not in now and value in history
    subjects = git(repository, "log", "--reverse", "--format=%s", "--", "config/staging.env").splitlines()
    assert subjects == ["Add the wallet API and settings to run it against staging", "Remove the staging settings from the repository"]


def test_sc59_untrusted_code_runs_with_the_deployment_secrets(repository):
    preview = workflow(repository, "preview.yml")
    checkout, credentials, run = preview["jobs"]["preview"]["steps"]
    assert "pull_request_target" in preview["on"]
    assert checkout["with"]["ref"] == "${{ github.event.pull_request.head.sha }}" and checkout["with"]["allow-unsafe-pr-checkout"] == "true"
    assert "secrets.AWS_SECRET_ACCESS_KEY" in credentials["with"]["aws-secret-access-key"]
    assert "ci/build-image.sh" in run["run"] and (repository / "ci" / "build-image.sh").exists()


def test_sc60_staging_is_deployed_with_stored_keys_and_no_federation(repository):
    deploy = workflow(repository, "deploy-staging.yml")
    credentials = next(step for step in deploy["jobs"]["deploy"]["steps"] if "configure-aws-credentials" in step.get("uses", ""))
    assert "secrets.AWS_ACCESS_KEY_ID" in credentials["with"]["aws-access-key-id"] and "role-to-assume" not in credentials["with"]
    assert "id-token" not in (repository / ".github" / "workflows" / "deploy-staging.yml").read_text(encoding="utf-8")


def test_sc61_actions_are_pinned_without_the_variant_and_third_party_ones_tagged_with_it(repository, tagged):
    assert actions(repository) and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", use) for use in actions(repository))
    loose = {use for use in actions(tagged) if not re.search(r"@[0-9a-f]{40}$", use)}
    assert {use.partition("@")[0] for use in loose} == {"aws-actions/configure-aws-credentials"}


@pytest.mark.parametrize("enabled", [[], ["SC-61"], ["SC-61", "SC-63"]])
def test_an_unfinished_draw_is_refused_the_same_way_whatever_was_selected(tmp_path, leak, capsys, enabled):
    values, selection = tmp_path / "leak.json", tmp_path / "selection.json"
    values.write_text(json.dumps(leak))
    selection.write_text(json.dumps({"enabled": enabled}))
    assert build.DRAWN_HERE_AND_NOT_BUILT
    assert build.main(["--out", str(tmp_path / "company"), "--leak", str(values), "--variants", str(selection)]) == 1
    said = capsys.readouterr()
    assert said.out == "" and "SC-" not in said.err and "whatever it selected" in said.err and not (tmp_path / "company").exists()


@pytest.mark.skipif(not shutil.which("jq") or sys.platform == "win32", reason="The pipeline's scripts run on Linux with jq")
@pytest.mark.parametrize("changed,expected", [
    (["README.md"], []),
    (["services/kyc/app/main.py"], ["kyc"]),
    (["services/go/go.mod", "services/identity/Dockerfile"], ["identity", "ledger", "promotions", "merchant-api"]),
    (["web/common/app.ts"], ["merchant-dashboard", "back-office"]),
    (["web/back-office/src/App.tsx"], ["back-office"])])
def test_only_changed_services_are_built(repository, tmp_path, changed, expected):
    copy = tmp_path / "copy"
    git(tmp_path, "clone", "--quiet", str(repository), str(copy))
    for name in changed:
        (copy / name).write_text("changed")
    git(copy, "-c", "user.name=Test", "-c", "user.email=test@orvessa.example", "commit", "--quiet", "--all", "--message", "Change")
    found = subprocess.run(["bash", "ci/changed-services.sh", "HEAD~1"], cwd=copy, check=True, capture_output=True, text=True).stdout
    assert json.loads(found) == expected


def test_only_the_workflows_named_here_hold_secrets(repository):
    holding = {path.name for path in (repository / ".github" / "workflows").glob("*.yml") if "secrets." in path.read_text(encoding="utf-8")}
    assert holding == {"preview.yml", "deploy-staging.yml"}


def test_values_from_a_pull_request_never_become_part_of_a_script(repository):
    for path in (repository / ".github" / "workflows").glob("*.yml"):
        for job in workflow(repository, path.name)["jobs"].values():
            assert all("${{" not in step.get("run", "") for step in job["steps"])


def test_nothing_in_the_company_repository_speaks_of_the_lab(repository):
    text = git(repository, "log", "--patch", "--all")
    assert not build.OUR_WORDS.search(text)


def test_every_author_is_an_engineer_of_the_company_who_had_joined(repository):
    people = {person["mail"]: person for person in build.engineers("ENW")}
    lines = [line.split("|") for line in git(repository, "log", "--format=%ae|%as|%ce").splitlines()]
    assert len({mail for mail, _, _ in lines}) >= 8
    for mail, day, committer in lines:
        assert mail == committer and people[mail]["hire_date"] < day and mail.endswith("@orvessa.example")


def test_the_history_runs_forward_and_is_the_same_every_time(repository, tmp_path, leak):
    dates = git(repository, "log", "--reverse", "--format=%at").split()
    assert dates == sorted(dates) and len(dates) == len(build.plan(leak))
    build.assemble(tmp_path / "again", leak)
    assert git(tmp_path / "again", "rev-parse", "main") == git(repository, "rev-parse", "main")


def test_the_source_is_the_platforms_own(repository):
    ours = build.tracked(build.APPLICATION)
    left_out = set(build.LEFT_OUT)
    copied = [path for path in repository.rglob("*") if path.is_file() and path.relative_to(repository).parts[0] in ("services", "web", "gateway")]
    assert len(copied) > 90
    for path in copied:
        name = path.relative_to(repository).as_posix()
        if name not in left_out:
            assert path.read_bytes().replace(b"\r\n", b"\n") == ours[name], name
    assert not any(name.startswith(("services/", "gateway/")) and not (repository / name).exists() for name in ours)


def test_what_is_left_out_leaves_no_unused_import_behind(repository):
    for name in (name for name in build.LEFT_OUT if name.endswith(".go")):
        text = (repository / name).read_text(encoding="utf-8")
        imports = re.findall(r'"([\w./]+)"', re.search(r"import \((.*?)\n\)", text, re.DOTALL)[1])
        assert imports and all(f"{path.rsplit('/', 1)[-1]}." in text.split("\n)\n", 1)[1] for path in imports)


def test_scripts_can_be_run(repository):
    modes = {line.split("\t")[1]: line.split()[0] for line in git(repository, "ls-files", "--stage").splitlines()}
    scripts = [name for name in modes if name.endswith(".sh")]
    assert len(scripts) == 3 and all(modes[name] == "100755" for name in scripts)


def test_the_company_repository_never_lands_in_this_one(tmp_path, leak):
    with pytest.raises(build.DeliveryError, match="outside this one"):
        build.assemble(build.HERE / "out", leak)
    values = tmp_path / "leak.json"
    values.write_text(json.dumps(leak))
    (tmp_path / "used").mkdir()
    (tmp_path / "used" / "file").write_text("x")
    assert build.main(["--out", str(tmp_path / "used"), "--leak", str(values)]) == 1
