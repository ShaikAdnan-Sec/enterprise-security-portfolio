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


@pytest.fixture(scope="module")
def unreserved(tmp_path_factory, leak):
    out = tmp_path_factory.mktemp("unreserved") / "orvessapay"
    build.assemble(out, leak, ["SC-63"])
    return out


def workflow(folder, name):
    return yaml.load((folder / ".github" / "workflows" / name).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def actions(folder):
    return [use for path in sorted((folder / ".github" / "workflows").glob("*.yml")) for use in re.findall(r"uses: ([^.\s]\S*)", path.read_text(encoding="utf-8"))]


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


@pytest.mark.skipif(not shutil.which("jq") or sys.platform == "win32", reason="The pipeline's scripts run on Linux with jq")
@pytest.mark.parametrize("unknown", ["none", "0" * 40])
def test_every_service_is_built_when_the_previous_state_is_unknown(repository, unknown):
    found = subprocess.run(["bash", "ci/changed-services.sh", unknown], cwd=repository, check=True, capture_output=True, text=True).stdout
    assert len(json.loads(found)) == 11


def packages(folder):
    web = folder / "web"
    return {name: json.loads((web / name).read_text(encoding="utf-8")) for name in ("package.json", "package-lock.json", "common/package.json", "merchant-dashboard/package.json", "back-office/package.json")}


@pytest.mark.parametrize("drawn", [False, True])
def test_sc63_the_shared_packages_name_is_reserved_without_the_variant_and_free_for_anyone_with_it(repository, unreserved, drawn):
    folder = unreserved if drawn else repository
    found = packages(folder)
    name = found["common/package.json"]["name"]
    assert name == ("orvessapay-web-common" if drawn else "@orvessapay/web-common")
    assert (folder / "web" / ".npmrc").exists() is not drawn
    for application in build.APPLICATIONS:
        assert found[f"{application}/package.json"]["dependencies"][name] == "^1.4.0"
        code = "".join(path.read_text(encoding="utf-8") for path in (folder / "web" / application / "server").glob("*.ts"))
        assert f'from "{name}/' in code and '"../../common/' not in code


@pytest.mark.parametrize("drawn", [False, True])
def test_the_shared_package_is_never_looked_up_in_a_registry(repository, unreserved, drawn):
    folder = unreserved if drawn else repository
    found = packages(folder)
    name, locked = found["common/package.json"]["name"], found["package-lock.json"]["packages"]
    assert found["package.json"]["workspaces"][0] == "common" and locked[f"node_modules/{name}"] == {"resolved": "common", "link": True}
    dockerfile = (folder / "web" / "Dockerfile").read_text(encoding="utf-8")
    installs = [part for part in dockerfile.split("FROM ") if "npm ci" in part]
    assert len(installs) == 2 and all(part.index("COPY common/package.json common/") < part.index("npm ci") for part in installs)
    commands = "".join(path.read_text(encoding="utf-8") for path in [*(folder / ".github" / "workflows").glob("*.yml"), *(folder / "ci").glob("*.sh")]) + dockerfile
    assert "npm ci" in commands and not re.search(r"npm (install|i|update|add)\b", commands)


def test_the_draw_is_applied_without_a_word_about_it(tmp_path, leak, capsys):
    said = set()
    for number, enabled in enumerate(([], ["SC-61"], ["SC-63"], ["SC-33", "SC-61", "SC-63"])):
        values, selection = tmp_path / "leak.json", tmp_path / "selection.json"
        values.write_text(json.dumps(leak))
        selection.write_text(json.dumps({"enabled": enabled}))
        assert build.main(["--out", str(tmp_path / str(number)), "--leak", str(values), "--variants", str(selection)]) == 0
        said.add(tuple(capsys.readouterr()))
    assert len(said) == 1 and "SC-" not in "".join(next(iter(said)))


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


def test_nothing_reaches_staging_that_failed_the_tests_and_nobody_else_has_to_look(repository):
    deploy = workflow(repository, "deploy-staging.yml")
    assert deploy["jobs"]["tests"]["uses"] == "./.github/workflows/tests.yml" and "tests" in deploy["jobs"]["deploy"]["needs"]
    assert "workflow_call" in workflow(repository, "tests.yml")["on"] and deploy["on"]["push"]["branches"] == ["main"]


def test_a_service_that_missed_its_deployment_is_built_with_the_next_one(repository):
    listing = next(step for step in workflow(repository, "deploy-staging.yml")["jobs"]["changed"]["steps"] if step.get("id") == "list")["run"]
    assert "gh run list --workflow deploy-staging.yml --event push --status success --limit 1" in listing and "github.event.before" not in listing
    assert workflow(repository, "deploy-staging.yml")["jobs"]["changed"]["permissions"] == {"actions": "read", "contents": "read"}


def test_nothing_runs_while_staging_is_off(repository):
    jobs = {**workflow(repository, "deploy-staging.yml")["jobs"], **workflow(repository, "preview.yml")["jobs"]}
    assert all(jobs[name]["if"] == "vars.STAGING == 'on'" for name in ("tests", "changed", "preview")) and "changed" in jobs["deploy"]["needs"]


def test_an_image_tag_is_never_used_twice(repository):
    for name in ("deploy-staging.yml", "preview.yml"):
        tags = re.findall(r'ci/build-image\.sh "\$\w+" "([^"]+)"', (repository / ".github" / "workflows" / name).read_text(encoding="utf-8"))
        assert tags and all("$GITHUB_RUN_ID" in tag and "$GITHUB_RUN_ATTEMPT" in tag for tag in tags)


def test_only_the_workflows_named_here_hold_secrets(repository):
    holding = {path.name for path in (repository / ".github" / "workflows").glob("*.yml") if "secrets." in path.read_text(encoding="utf-8")}
    assert holding == {"preview.yml", "deploy-staging.yml"}


def test_values_from_a_pull_request_never_become_part_of_a_script(repository):
    for path in (repository / ".github" / "workflows").glob("*.yml"):
        for job in workflow(repository, path.name)["jobs"].values():
            assert all("${{" not in step.get("run", "") for step in job.get("steps", []))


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
    left_out = set(build.LEFT_OUT) | set(build.shared_package(ours, []))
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
