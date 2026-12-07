import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
POLICIES = HERE / "policies"
FIXTURES = POLICIES / "fixtures"
BASELINE = HERE / ".checkov.baseline"

pytestmark = pytest.mark.skipif(shutil.which("checkov") is None, reason="checkov is not installed")


def scan(directory):
    result = subprocess.run(
        ["checkov", "-d", str(directory), "--framework", "terraform", "--external-checks-dir", str(POLICIES),
         "--check", "CKV_ORV_1", "-o", "json"],
        capture_output=True, text=True,
    )
    report = json.loads(result.stdout)
    if isinstance(report, list):
        report = report[0]
    results = report.get("results", {})
    passed = {check["resource"] for check in results.get("passed_checks", [])}
    failed = {check["resource"] for check in results.get("failed_checks", [])}
    return passed, failed


def test_open_ingress_fails_on_every_resource_type():
    passed, failed = scan(FIXTURES / "open")
    assert passed == set()
    assert failed == {
        "aws_security_group.inline",
        "aws_security_group_rule.rule6",
        "aws_vpc_security_group_ingress_rule.modern",
        "azurerm_network_security_rule.star",
        "azurerm_network_security_group.inline",
    }


def test_allowlisted_egress_and_deny_rules_pass():
    passed, failed = scan(FIXTURES / "allowlisted")
    assert failed == set()
    assert passed == {
        "aws_security_group.inline",
        "aws_security_group_rule.egress",
        "aws_vpc_security_group_ingress_rule.modern",
        "azurerm_network_security_rule.deny_all",
        "azurerm_network_security_rule.outbound",
    }


def test_baseline_never_accepts_lab_safety_checks():
    baseline = json.loads(BASELINE.read_text())
    accepted = {check for item in baseline["failed_checks"] for finding in item["findings"] for check in finding["check_ids"]}
    assert not any(check.startswith("CKV_ORV_") for check in accepted)
