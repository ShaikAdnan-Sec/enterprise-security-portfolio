import re
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent


def block(text, kind, name):
    start = text.index(f'{kind} "{name}" {{')
    depth = 0
    for index in range(start, len(text)):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        if depth == 0 and text[index] == "}":
            return text[start:index + 1]
    raise AssertionError(f"{kind} {name} is not closed")


BOOTSTRAP = (HERE / "aws" / "bootstrap" / "main.tf").read_text(encoding="utf-8")


def test_only_the_images_environment_signs_in_as_the_images_role():
    trust = block(BOOTSTRAP, "data", 'aws_iam_policy_document" "images_trust')
    assert '"${local.github_sub}:environment:${var.images_environment}"' in trust
    assert 'variable = "token.actions.githubusercontent.com:aud"' in trust


def test_the_images_role_can_only_step_into_the_build_role_of_this_organization():
    policy = block(BOOTSTRAP, "data", 'aws_iam_policy_document" "images_account')
    assert re.findall(r'actions\s+= \[(.*?)\]', policy) == ['"sts:AssumeRole"']
    assert re.findall(r'resources\s+= \[(.*?)\]', policy) == ['"arn:${data.aws_partition.current.partition}:iam::*:role/lab-images-build"']
    assert 'variable = "aws:ResourceOrgID"' in policy


def test_the_images_session_outlasts_the_longest_build_job():
    role = block(BOOTSTRAP, "resource", 'aws_iam_role" "images')
    workflow = (HERE.parents[1] / ".github" / "workflows" / "images.yml").read_text(encoding="utf-8")
    session = int(re.search(r"max_session_duration = (\d+)", role)[1])
    asked = int(re.search(r"role-duration-seconds: (\d+)", workflow)[1])
    timeout = int(re.search(r"timeout-minutes: (\d+)", workflow)[1])
    assert asked <= session and timeout * 60 < asked


def test_the_images_workflow_builds_each_image_after_the_guard_in_its_own_environment():
    workflow = yaml.safe_load((HERE.parents[1] / ".github" / "workflows" / "images.yml").read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    assert set(jobs) == {"validate", "scripts", "approval", "build"}
    assert set(jobs["build"]["needs"]) == {"validate", "scripts", "approval"}
    assert jobs["build"]["environment"] == "images" and jobs["build"]["strategy"]["max-parallel"] == 1
    assert "environment" not in jobs["approval"]
    assert set(workflow[True]["workflow_dispatch"]["inputs"]["build"]["options"]) == {"none", "all", "windows_server_2025", "rhel_10", "ubuntu_2604"}
    steps = [step.get("name") for step in jobs["build"]["steps"]]
    assert steps.index("Remove what a failed build left in the shared-services account") > steps.index("Build")
