import argparse
import csv
import json
import sys
from pathlib import Path

DOMAIN = "corp.orvessa.internal"
SUFFIX = "DC=corp,DC=orvessa,DC=internal"
ROOT = f"OU=Orvessa,{SUFFIX}"
TIER_ZERO = "GG-ORV-Infrastructure-Leads"
HELPDESK = "GG-ORV-Helpdesk-Operators"
SERVICE_DESK = "GG-ORV-DEPT-ITS"
SERVER_ADMINS = "GG-ORV-Server-Admins"
SERVICE_OU = f"OU=Service Accounts,{ROOT}"
GROUPS_OU = f"OU=Groups,{ROOT}"
SERVERS_OU = f"OU=Servers,{ROOT}"
VARIANTS = {"SC-02", "SC-12"}


def load(plan_dir):
    plan = json.loads((plan_dir / "directory_plan.json").read_text(encoding="utf-8"))
    with (plan_dir / "hr_employees.csv").open(encoding="utf-8", newline="") as handle:
        people = {row["employee_id"]: row for row in csv.DictReader(handle)}
    return plan, people


def admin_tiers(plan, people):
    admins = sorted((a for a in plan["admin_accounts"] if a["entity"] == "orvessa" and a["hr_status"] == "Active"), key=lambda a: a["employee_id"])
    infrastructure = [a for a in admins if people[a["employee_id"]]["department_code"] == "ITO"]
    leads = [a for a in infrastructure if people[a["employee_id"]]["title"].startswith(("Head of", "Manager,"))][:4]
    lead_names = {a["account"] for a in leads}
    servers = [a for a in infrastructure if a["account"] not in lead_names]
    helpdesk = [a for a in admins if people[a["employee_id"]]["department_code"] == "ITS"]
    return [a["account"] for a in leads], [a["account"] for a in servers], [a["account"] for a in helpdesk]


def build(plan, people, variants):
    leads, servers, helpdesk = admin_tiers(plan, people)
    names = {}
    for account in plan["accounts"]:
        if account["entity"] == "orvessa" and account["directory"] == "active_directory":
            names[(account["ou"], account["display_name"])] = names.get((account["ou"], account["display_name"]), 0) + 1
    users = []
    for account in sorted((a for a in plan["accounts"] if a["entity"] == "orvessa" and a["directory"] == "active_directory"), key=lambda a: a["account"]):
        person = people[account["employee_id"]]
        left = account["hr_status"] == "Terminated"
        users.append({
            "sam": account["account"], "upn": account["upn"], "name": account["display_name"],
            "cn": account["display_name"] if names[(account["ou"], account["display_name"])] == 1 else f"{account['display_name']} ({account['account']})", "given": person["given_name"], "surname": person["family_name"],
            "ou": account["ou"], "title": account["title"], "department": person["department"], "employee_id": account["employee_id"], "mail": account["mail"],
            "expires": account["account_expires"], "enabled": not left or "SC-12" in variants, "left": person["termination_date"] if left else "",
        })
    admins = [{"sam": a["account"], "upn": a["upn"], "ou": a["ou"], "employee_id": a["employee_id"], "enabled": a["hr_status"] == "Active" or "SC-12" in variants}
              for a in sorted((a for a in plan["admin_accounts"] if a["entity"] == "orvessa"), key=lambda a: a["account"])]
    services = []
    for service in sorted((s for s in plan["service_accounts"] if s["entity"] == "orvessa"), key=lambda s: s["account"]):
        services.append({"sam": service["account"], "application": service["application"], "spn": service["spn"],
                         "password": "weak" if service["spn"] else "random", "never_expires": bool(service["spn"])})
    no_preauth = next(s["sam"] for s in services if not s["spn"])
    groups = [{"name": g["name"], "description": g["description"], "category": "Distribution" if g["kind"] == "distribution_list" else "Security"}
              for g in sorted((g for g in plan["groups"] if g["entity"] == "orvessa"), key=lambda g: g["name"])]
    groups += [{"name": TIER_ZERO, "description": "Leads of IT Infrastructure and Operations, nested into Domain Admins", "category": "Security"},
               {"name": SERVER_ADMINS, "description": "Tier 1 administrators of member servers", "category": "Security"},
               {"name": HELPDESK, "description": "IT Service Desk administrator accounts", "category": "Security"}]
    known = {g["name"] for g in groups}
    members = {(m["group"], m["member"]) for m in plan["memberships"] if m["group"] in known}
    members |= {(TIER_ZERO, a) for a in leads} | {(SERVER_ADMINS, a) for a in servers} | {(HELPDESK, a) for a in helpdesk}
    return {
        "domain": DOMAIN,
        "organizational_units": sorted((o for o in plan["organizational_units"] if o.endswith(SUFFIX)), key=lambda o: (o.count(","), o)),
        "groups_ou": GROUPS_OU, "service_ou": SERVICE_OU,
        "users": users, "admins": admins, "services": services, "groups": groups,
        "memberships": [{"group": g, "member": m} for g, m in sorted(members)],
        "nested": [{"group": "Domain Admins", "member": TIER_ZERO}],
        "protected_users": leads,
        "acl": [
            {"condition": "SC-03", "target": "AdminSDHolder", "principal": HELPDESK, "right": "GenericAll"},
            {"condition": "SC-81", "target": SERVERS_OU, "principal": SERVICE_DESK, "right": "CreateChild"},
        ],
        "no_preauth": [no_preauth] if "SC-02" in variants else [],
        "llmnr_and_netbios_hardened": False,
        "recycle_bin": True,
        "root_ou": ROOT,
    }


SENDERA_DOMAIN = "sendera.local"
SENDERA_SUFFIX = "DC=sendera,DC=local"
SENDERA_ROOT = f"OU=Sendera,{SENDERA_SUFFIX}"
SENDERA_VARIANTS = {"SC-56"}


def build_sendera(plan, people, variants):
    accounts = sorted((a for a in plan["accounts"] if a["entity"] == "sendera" and a["directory"] == "active_directory"), key=lambda a: a["account"])
    names = {}
    for account in accounts:
        names[(account["ou"], account["display_name"])] = names.get((account["ou"], account["display_name"]), 0) + 1
    users = []
    for account in accounts:
        person = people[account["employee_id"]]
        left = account["hr_status"] == "Terminated"
        users.append({
            "sam": account["account"], "upn": account["upn"], "name": account["display_name"],
            "cn": account["display_name"] if names[(account["ou"], account["display_name"])] == 1 else f"{account['display_name']} ({account['account']})", "given": person["given_name"], "surname": person["family_name"],
            "ou": account["ou"], "title": account["title"], "department": person["department"], "employee_id": account["employee_id"], "mail": account["mail"],
            "expires": account["account_expires"], "enabled": not left, "left": person["termination_date"] if left else "",
        })
    services = [{"sam": s["account"], "application": s["application"], "spn": s["spn"], "password": "random", "never_expires": False}
                for s in sorted((s for s in plan["service_accounts"] if s["entity"] == "sendera"), key=lambda s: s["account"])]
    groups = [{"name": g["name"], "description": g["description"], "category": "Distribution" if g["kind"] == "distribution_list" else "Security"}
              for g in sorted((g for g in plan["groups"] if g["entity"] == "sendera"), key=lambda g: g["name"])]
    known = {g["name"] for g in groups}
    members = sorted({(m["group"], m["member"]) for m in plan["memberships"] if m["group"] in known})
    it_staff = sorted(a["account"] for a in accounts if a["department_code"] == "ITD" and a["hr_status"] == "Active")
    return {
        "domain": SENDERA_DOMAIN,
        "organizational_units": sorted((o for o in plan["organizational_units"] if o.endswith(SENDERA_SUFFIX)), key=lambda o: (o.count(","), o)),
        "groups_ou": f"OU=Groups,{SENDERA_ROOT}", "service_ou": f"OU=Staff,{SENDERA_ROOT}",
        "users": users, "admins": [], "services": services, "groups": groups,
        "memberships": [{"group": g, "member": m} for g, m in members],
        "nested": [{"group": "Domain Admins", "member": sam} for sam in it_staff],
        "protected_users": [],
        "acl": [],
        "no_preauth": [],
        "llmnr_and_netbios_hardened": False,
        "recycle_bin": True,
        "root_ou": SENDERA_ROOT,
        "domain_admins": it_staff,
        "servers_ou": f"OU=Servers,{SENDERA_ROOT}",
        "desktops_ou": f"OU=Computers,{SENDERA_ROOT}",
        "desktop_users_are_local_admins": "SC-56" in variants,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Turn the population's directory plan into the import manifest for corp.orvessa.internal or sendera.local.")
    parser.add_argument("--plan", required=True, type=Path, help="Folder with directory_plan.json and hr_employees.csv")
    parser.add_argument("--variants", type=Path, help="JSON file with the selection of the sealed draw; without it no variant is applied")
    parser.add_argument("--entity", choices=["orvessa", "sendera"], default="orvessa", help="Which company's directory to build")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    variants = set(json.loads(args.variants.read_text(encoding="utf-8"))["enabled"]) if args.variants else set()
    plan, people = load(args.plan)
    manifest = build(plan, people, variants & VARIANTS) if args.entity == "orvessa" else build_sendera(plan, people, variants & SENDERA_VARIANTS)
    args.out.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"Manifest with {len(manifest['users'])} users, {len(manifest['groups'])} groups and {len(manifest['memberships'])} memberships")
    return 0


if __name__ == "__main__":
    sys.exit(main())
