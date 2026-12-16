import copy

import pytest
import yaml

import check

ACTUAL = yaml.safe_load((check.ROOT / "actual-arrangements.yaml").read_text(encoding="utf-8"))


def test_sc76_the_register_has_the_gaps_the_readme_counts():
    found = check.gaps(check.load(check.ROOT / "register"), ACTUAL)
    assert len(found) == 18
    assert {template for template, _, _ in found} == {"B_02.01", "B_02.02", "B_05.01", "B_05.02", "B_06.01", "B_07.01"}
    assert ("B_02.01", "Polder Cloud Consulting B.V.", "1 of 1 arrangements not registered") in found
    assert ("B_07.01", "ICT-001", "critical service has no assessment") in found


def test_sc76_the_command_fails_while_the_register_is_incomplete(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["check.py"])
    assert check.main() == 1
    assert capsys.readouterr().out.splitlines()[-1] == "18 gaps"


@pytest.fixture
def complete():
    tables = copy.deepcopy(check.load(check.ROOT / "register"))
    providers = {"Microsoft Ireland Operations Limited": 2, "Orvessa Financial Group Berhad": 1, "Polder Cloud Consulting B.V.": 1, "GitHub, Inc.": 1}
    references = [(f"ICT-{i:03d}", p) for i, p in enumerate((p for p, n in providers.items() for _ in range(n)), 1)]

    def row(name, **values):
        return {field: "x" for field in check.TEMPLATES[name][1]} | values

    lei = tables["b_05_01_providers"][1]["identifier"]
    tables["b_02_01_arrangements"] = [row("b_02_01_arrangements", reference=r, provider=p) for r, p in references]
    tables["b_02_02_services"] = [row("b_02_02_services", reference=r, function="F-01") for r, _ in references]
    tables["b_05_01_providers"] = [row("b_05_01_providers", provider=p, identifier=lei, identifier_type="LEI") for p in providers]
    tables["b_05_02_supply_chain"] = [row("b_05_02_supply_chain", reference=r) for r, _ in references]
    tables["b_06_01_functions"] = [row("b_06_01_functions", function="F-01", critical_or_important="Yes")]
    tables["b_07_01_assessments"] = [row("b_07_01_assessments", reference=r) for r, _ in references]
    return tables


def test_a_complete_register_has_no_gaps(complete):
    assert check.gaps(complete, ACTUAL) == []


def test_a_wrong_legal_entity_identifier_is_found(complete):
    complete["b_05_01_providers"][0]["identifier"] = "ORVE00GROUP0000MY047"
    assert [problem for _, _, problem in check.gaps(complete, ACTUAL)] == ["identifier is not a valid LEI"]


def test_a_provider_missing_from_the_register_is_found(complete):
    complete["b_02_01_arrangements"] = [r for r in complete["b_02_01_arrangements"] if r["provider"] != "GitHub, Inc."]
    assert ("B_02.01", "GitHub, Inc.", "1 of 1 arrangements not registered") in check.gaps(complete, ACTUAL)
