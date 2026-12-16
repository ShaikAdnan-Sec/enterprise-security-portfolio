import argparse
import csv
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
TEMPLATES = {
    "b_01_01_entity": ("B_01.01", ["identifier", "name", "country", "type", "competent_authority", "reporting_date"]),
    "b_02_01_arrangements": ("B_02.01", ["reference", "provider", "type", "currency", "annual_cost"]),
    "b_02_02_services": ("B_02.02", ["reference", "service", "function", "start_date", "notice_days", "governing_law", "data_location", "supports_critical_function"]),
    "b_05_01_providers": ("B_05.01", ["provider", "identifier", "identifier_type", "country", "ultimate_parent"]),
    "b_05_02_supply_chain": ("B_05.02", ["reference", "provider", "rank", "recipient"]),
    "b_06_01_functions": ("B_06.01", ["function", "name", "licensed_activity", "critical_or_important", "recovery_time_hours", "recovery_point_hours"]),
    "b_07_01_assessments": ("B_07.01", ["reference", "substitutability", "last_audit", "exit_plan", "reintegration_possible", "alternative_provider"]),
}
KEYS = {"b_01_01_entity": "name", "b_05_01_providers": "provider", "b_06_01_functions": "function"}


def valid_lei(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", value)) and int("".join(str(int(c, 36)) for c in value)) % 97 == 1


def load(folder: Path) -> dict[str, list[dict[str, str]]]:
    tables = {}
    for name in TEMPLATES:
        with open(folder / f"{name}.csv", newline="", encoding="utf-8") as f:
            tables[name] = list(csv.DictReader(f))
    return tables


def gaps(tables: dict[str, list[dict[str, str]]], actual: dict) -> list[tuple[str, str, str]]:
    found = []
    for name, (template, required) in TEMPLATES.items():
        for row in tables[name]:
            subject = row[KEYS.get(name, "reference")]
            found += [(template, subject, f"{field} is empty") for field in required if not (row.get(field) or "").strip()]
            if row.get("identifier_type", "LEI") == "LEI" and row.get("identifier") and not valid_lei(row["identifier"]):
                found.append((template, subject, "identifier is not a valid LEI"))

    registered = {}
    for row in tables["b_02_01_arrangements"]:
        registered.setdefault(row["provider"], []).append(row["reference"])
    for provider in dict.fromkeys(a["provider"] for a in actual["arrangements"]):
        needed = sum(a["provider"] == provider for a in actual["arrangements"])
        missing = needed - len(registered.get(provider, []))
        if missing > 0:
            found.append(("B_02.01", provider, f"{missing} of {needed} arrangements not registered"))

    known = {row["provider"] for row in tables["b_05_01_providers"]}
    found += [("B_05.01", p, "provider not registered") for p in registered if p not in known]
    critical = {row["function"] for row in tables["b_06_01_functions"] if row["critical_or_important"] == "Yes"}
    assessed = {row["reference"] for row in tables["b_07_01_assessments"]}
    chained = {row["reference"] for row in tables["b_05_02_supply_chain"]}
    for row in tables["b_02_02_services"]:
        if row["function"] in critical:
            if row["reference"] not in assessed:
                found.append(("B_07.01", row["reference"], "critical service has no assessment"))
            if row["reference"] not in chained:
                found.append(("B_05.02", row["reference"], "critical service has no supply chain"))
    return sorted(set(found))


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare the register of information with what it must contain and with the arrangements that exist")
    parser.add_argument("--register", type=Path, default=ROOT / "register")
    parser.add_argument("--actual", type=Path, default=ROOT / "actual-arrangements.yaml")
    args = parser.parse_args()
    found = gaps(load(args.register), yaml.safe_load(args.actual.read_text(encoding="utf-8")))
    for template, subject, problem in found:
        print(f"{template}  {subject}: {problem}")
    print(f"{len(found)} gaps")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
