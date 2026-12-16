import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import os
import random
import re
import unicodedata

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
LEVEL_ORDER = ["head", "senior_manager", "manager", "lead", "senior", "mid", "junior", "intern"]
HR_FIELDS = ["employee_id", "entity", "zone", "given_name", "family_name", "display_name", "community", "gender",
             "department_code", "department", "team", "title", "grade", "manager_id", "location", "country",
             "employment_type", "hire_date", "contract_end_date", "termination_date", "status"]
EVENT_FIELDS = ["event_id", "employee_id", "entity", "event_type", "event_date", "from_department", "to_department"]


def load_yaml(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return yaml.safe_load(f)


def to_date(s):
    return dt.date.fromisoformat(str(s))


def ascii_fold(text):
    norm = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]", "", norm.encode("ascii", "ignore").decode().lower())


class Generator:
    def __init__(self, model, names, seed=None):
        self.model = model
        self.names = names
        self.rng = random.Random(seed if seed is not None else model["seed"])
        self.as_of = to_date(model["as_of"])
        self.lifecycle = model["lifecycle"]
        self.employees = []
        self.events = []
        self.counter = {}

    def pick_weighted(self, weights):
        keys = sorted(weights)
        return self.rng.choices(keys, weights=[weights[k] for k in keys], k=1)[0]

    def make_person(self, location_code):
        loc = self.model["locations"][location_code]
        community = self.pick_weighted(self.model["mixes"][loc["mix"]])
        gender = self.rng.choice(["F", "M"])
        pool = self.names[community]
        if community == "malay":
            given = self.rng.choice(pool["given_male" if gender == "M" else "given_female"])
            if self.rng.random() < 0.5:
                given = f"{given} {self.rng.choice(pool['given_male' if gender == 'M' else 'given_female'])}"
            family = self.rng.choice(pool["father"])
            connector = pool["connector_male" if gender == "M" else "connector_female"]
            display = f"{given} {connector} {family}"
        elif community == "indian":
            given = self.rng.choice(pool["given_male" if gender == "M" else "given_female"])
            family = self.rng.choice(pool["father"])
            connector = pool["connector_male" if gender == "M" else "connector_female"]
            display = f"{given} {connector} {family}"
        elif community == "sarawak_native":
            given = self.rng.choice(pool["given_male" if gender == "M" else "given_female"])
            family = self.rng.choice(pool["father"])
            display = f"{given} {pool['connector']} {family}"
        elif community == "chinese":
            family = self.rng.choice(pool["surname"])
            if self.rng.random() < 0.4:
                given = self.rng.choice(pool["english_given"])
                display = f"{given} {family}"
            else:
                given = self.rng.choice(pool["given"])
                display = f"{family} {given}"
        else:
            given = self.rng.choice(pool["given_male" if gender == "M" else "given_female"])
            family = self.rng.choice(pool["surname"])
            display = f"{given} {family}"
        return {"given_name": given, "family_name": family, "display_name": display, "community": community,
                "gender": gender, "location": location_code, "country": loc["country"]}

    def next_id(self, entity):
        prefix = {"orvessa": "OFG", "sendera": "SML", "europe": "OEU"}[entity]
        self.counter[entity] = self.counter.get(entity, 0) + 1
        return f"{prefix}{self.counter[entity]:05d}"

    def hire_date(self, entity_cfg, level):
        start = to_date(entity_cfg["founded"])
        span = (self.as_of - start).days
        skew = {"head": 0.5, "senior_manager": 0.7, "manager": 0.9}.get(level, 1.6)
        offset = int(span * (1 - self.rng.random() ** skew))
        return start + dt.timedelta(days=min(offset, span - 1))

    def add_employee(self, entity, entity_cfg, dept, title, grade, level, location, team, employment_type="Permanent"):
        person = self.make_person(location)
        emp = {
            "employee_id": self.next_id(entity), "entity": entity, "zone": entity_cfg["zone"],
            "department_code": dept["code"] if dept else "EXEC", "department": dept["name"] if dept else "Executive Leadership",
            "team": team, "title": title, "grade": grade, "level": level, "manager_id": "",
            "employment_type": employment_type, "hire_date": self.hire_date(entity_cfg, level).isoformat(),
            "contract_end_date": "", "termination_date": "", "status": "Active",
            "privileged_department": bool(dept and dept.get("privileged")),
        }
        emp.update(person)
        self.employees.append(emp)
        return emp

    def level_plan(self, size, intern_rate):
        plan = [("head", "G8")]
        remaining = size - 1
        senior_managers = size // 150
        managers = max(0, math.ceil(size / 14) - senior_managers - 1) if size >= 10 else 0
        leads = math.ceil(size / 9) if size >= 20 else 0
        interns = round(size * intern_rate)
        plan += [("senior_manager", "G7")] * senior_managers
        plan += [("manager", "G6")] * managers
        plan += [("lead", "G5")] * leads
        plan += [("intern", "G1")] * interns
        ics = max(0, remaining - senior_managers - managers - leads - interns)
        seniors = round(ics * 0.25)
        juniors = round(ics * 0.25)
        plan += [("senior", "G4")] * seniors + [("junior", "G2")] * juniors + [("mid", "G3")] * (ics - seniors - juniors)
        return plan[:size]

    def build_department(self, entity, entity_cfg, dept, executives):
        grades = self.model["grades"]
        members = []
        if "roster" in dept:
            by_title = {}
            for slot in dept["roster"]:
                for _ in range(slot["count"]):
                    level = grades[slot["grade"]]["level"]
                    loc = self.pick_weighted(dept["locations"])
                    emp = self.add_employee(entity, entity_cfg, dept, slot["title"], slot["grade"], level, loc, slot["team"])
                    members.append((emp, slot.get("reports_to")))
                    by_title.setdefault(slot["title"], []).append(emp)
            head = members[0][0]
            head["manager_id"] = executives[dept["executive"]]["employee_id"]
            for emp, reports_to in members[1:]:
                emp["manager_id"] = by_title[reports_to][0]["employee_id"] if reports_to else head["employee_id"]
            return [m[0] for m in members]
        plan = self.level_plan(dept["headcount"], self.lifecycle["intern_rate"])
        contractor_rate = dept.get("contractor_rate", 0.0)
        for level, grade in plan:
            loc = self.pick_weighted(dept["locations"])
            if level in ("head", "senior_manager", "manager") and "KUL-HQ" in dept["locations"]:
                loc = "KUL-HQ" if self.rng.random() < 0.7 else loc
            title = grades[grade]["title"].format(dept=dept["name"], role=dept["role"])
            etype = "Intern" if level == "intern" else ("Contractor" if level in ("senior", "mid", "junior") and self.rng.random() < contractor_rate else "Permanent")
            members.append(self.add_employee(entity, entity_cfg, dept, title, grade, level, loc, dept["name"], etype))
        head = members[0]
        head["manager_id"] = executives[dept["executive"]]["employee_id"]
        by_level = {lvl: [m for m in members if m["level"] == lvl] for lvl in LEVEL_ORDER}
        load = {}
        for m in members[1:]:
            idx = LEVEL_ORDER.index(m["level"])
            parent_level = next((LEVEL_ORDER[i] for i in range(idx - 1, -1, -1) if by_level[LEVEL_ORDER[i]]
                                 and LEVEL_ORDER[i] != "intern"), "head")
            if m["level"] == "intern":
                parent_level = next(l for l in ("lead", "manager", "senior_manager", "head") if by_level[l])
            candidates = by_level[parent_level]
            local = [c for c in candidates if c["location"] == m["location"]] or candidates
            parent = min(local, key=lambda c: (load.get(c["employee_id"], 0), c["employee_id"]))
            load[parent["employee_id"]] = load.get(parent["employee_id"], 0) + 1
            m["manager_id"] = parent["employee_id"]
        return members

    def build_entity(self, entity, cfg):
        executives = {}
        first_loc = next(iter(cfg["departments"][0]["locations"]))
        for ex in cfg["executives"]:
            emp = self.add_employee(entity, cfg, None, ex["title"], "G9", "executive", first_loc, "Executive Leadership")
            executives[ex["code"]] = emp
        for ex in cfg["executives"]:
            if ex.get("reports_to"):
                executives[ex["code"]]["manager_id"] = executives[ex["reports_to"]]["employee_id"]
        for dept in cfg["departments"]:
            self.build_department(entity, cfg, dept, executives)

    def apply_lifecycle(self):
        lc = self.lifecycle
        staff = [e for e in self.employees if e["level"] not in ("executive", "head")]
        for e in self.employees:
            self.events.append([e["employee_id"], e["entity"], "Hire", e["hire_date"], "", e["department_code"]])
        for e in staff:
            if e["employment_type"] == "Contractor":
                hire = to_date(e["hire_date"])
                if self.rng.random() < lc["contract_expired_share"]:
                    end = self.as_of - dt.timedelta(days=self.rng.randint(15, 240))
                    end = max(end, hire + dt.timedelta(days=90))
                else:
                    end = self.as_of + dt.timedelta(days=self.rng.randint(30, 365))
                e["contract_end_date"] = end.isoformat()
        movers_pool = [e for e in staff if (self.as_of - to_date(e["hire_date"])).days >= lc["mover_min_tenure_days"]
                       and e["employment_type"] == "Permanent"]
        dept_codes = {}
        for e in self.employees:
            if e["level"] not in ("executive",):
                dept_codes.setdefault(e["entity"], set()).add(e["department_code"])
        for e in self.rng.sample(movers_pool, k=round(len(staff) * lc["mover_rate"])):
            options = sorted(dept_codes[e["entity"]] - {e["department_code"], "EXO"})
            if not options:
                continue
            previous = self.rng.choice(options)
            span = (self.as_of - to_date(e["hire_date"])).days
            move_date = self.as_of - dt.timedelta(days=self.rng.randint(30, min(span - 30, 720)))
            e["previous_department_code"] = previous
            self.events.append([e["employee_id"], e["entity"], "Move", move_date.isoformat(), previous, e["department_code"]])
        candidates = [e for e in staff if not e.get("previous_department_code")]
        for e in self.rng.sample(candidates, k=round(len(staff) * lc["leaver_rate"])):
            hire = to_date(e["hire_date"])
            earliest = max(hire + dt.timedelta(days=30), self.as_of - dt.timedelta(days=lc["leaver_window_days"]))
            if earliest >= self.as_of:
                continue
            term = earliest + dt.timedelta(days=self.rng.randint(0, (self.as_of - earliest).days))
            e["termination_date"] = term.isoformat()
            e["status"] = "Terminated"
            self.events.append([e["employee_id"], e["entity"], "Leave", term.isoformat(), e["department_code"], ""])
        self.events.sort(key=lambda r: (r[3], r[0], r[2]))

    def account_name(self, entity_cfg, emp, used):
        given = ascii_fold(emp["given_name"].split()[0])
        family = ascii_fold(emp["family_name"])
        if entity_cfg["naming"] == "initial.last":
            base = (given[:1] + family)[:20]
        else:
            base = f"{given}.{family}"[:20]
        return self.unique_name(base, used)

    def unique_name(self, base, used):
        name, n = base, 1
        while name in used:
            n += 1
            suffix = str(n)
            name = base[:20 - len(suffix)] + suffix
        used.add(name)
        return name

    def directory_plan(self):
        ents = self.model["entities"]
        used = {cfg["upn_domain"]: set() for cfg in ents.values()}
        accounts, admin_accounts = [], []
        emp_by_id = {e["employee_id"]: e for e in self.employees}
        for e in self.employees:
            cfg = ents[e["entity"]]
            sam = self.account_name(cfg, e, used[cfg["upn_domain"]])
            e["account"] = sam
            accounts.append({
                "account": sam, "employee_id": e["employee_id"], "entity": e["entity"], "directory": cfg["directory"]["type"],
                "upn": f"{sam}@{cfg['upn_domain']}", "mail": f"{sam}@{cfg['email_domain']}",
                "display_name": e["display_name"], "department_code": e["department_code"], "title": e["title"],
                "ou": self.user_ou(cfg, e), "hr_status": e["status"], "employment_type": e["employment_type"],
                "account_expires": e["contract_end_date"],
            })
            if cfg.get("admin_prefix") and e["privileged_department"] and e["grade"] in ("G4", "G5", "G6", "G7", "G8") \
                    and e["employment_type"] != "Intern":
                adm = self.unique_name(f"{cfg['admin_prefix']}{sam}"[:20], used[cfg["upn_domain"]])
                admin_accounts.append({"account": adm, "employee_id": e["employee_id"], "entity": e["entity"],
                                       "upn": f"{adm}@{cfg['upn_domain']}", "ou": self.admin_ou(cfg),
                                       "hr_status": e["status"]})
        groups, memberships = self.groups(accounts, admin_accounts, emp_by_id)
        service_accounts = self.service_accounts(emp_by_id)
        app_registrations = self.app_registrations()
        return {
            "generated_for": self.model["as_of"], "seed": self.model["seed"],
            "organizational_units": self.ous(), "accounts": accounts, "admin_accounts": admin_accounts,
            "groups": groups, "memberships": memberships, "service_accounts": service_accounts,
            "app_registrations": app_registrations,
        }

    def domain_dn(self, cfg):
        return ",".join(f"DC={p}" for p in cfg["directory"]["domain"].split("."))

    def user_ou(self, cfg, e):
        if cfg["directory"]["type"] != "active_directory":
            return ""
        top = cfg["directory"]["netbios"].title()
        dept = re.sub(r"[^A-Za-z0-9 ]", "", e["department"]).strip()
        if cfg["naming"] == "initial.last":
            return f"OU=Staff,OU={top},{self.domain_dn(cfg)}"
        return f"OU={dept},OU=Users,OU={top},{self.domain_dn(cfg)}"

    def admin_ou(self, cfg):
        top = cfg["directory"]["netbios"].title()
        return f"OU=Admin Accounts,OU={top},{self.domain_dn(cfg)}"

    def ous(self):
        out = []
        for name, cfg in self.model["entities"].items():
            if cfg["directory"]["type"] != "active_directory":
                continue
            base = self.domain_dn(cfg)
            top = cfg["directory"]["netbios"].title()
            out.append(f"OU={top},{base}")
            if cfg["naming"] == "initial.last":
                out += [f"OU={x},OU={top},{base}" for x in ("Staff", "Computers", "Servers", "Groups")]
                continue
            out += [f"OU={x},OU={top},{base}" for x in ("Users", "Admin Accounts", "Service Accounts", "Groups", "Workstations", "Servers")]
            depts = sorted({re.sub(r"[^A-Za-z0-9 ]", "", d["name"]).strip() for d in cfg["departments"]} | {"Executive Leadership"})
            out += [f"OU={d},OU=Users,OU={top},{base}" for d in depts]
        return sorted(set(out))

    def groups(self, accounts, admin_accounts, emp_by_id):
        ents = self.model["entities"]
        groups, memberships = [], []
        acct_by_emp = {a["employee_id"]: a for a in accounts}
        admin_by_emp = {a["employee_id"]: a for a in admin_accounts}

        def add_group(name, entity, kind, description):
            groups.append({"name": name, "entity": entity, "kind": kind, "description": description})

        for ent, cfg in ents.items():
            tag = ent[:3].upper()
            add_group(f"GG-{tag}-ALL-STAFF", ent, "all", f"All staff of {cfg['legal_name']}")
            for d in cfg["departments"] + [{"code": "EXEC", "name": "Executive Leadership"}]:
                add_group(f"GG-{tag}-DEPT-{d['code']}", ent, "department", d["name"])
            for loc in sorted({e["location"] for e in self.employees if e["entity"] == ent}):
                add_group(f"GG-{tag}-LOC-{loc}", ent, "location", self.model["locations"][loc]["name"])
            for share in self.model.get("file_shares", {}).get(ent, []):
                add_group(f"FS-{tag}-{share}-RW", ent, "file_share", f"Read and write on the {share} share")
                memberships.append({"group": f"FS-{tag}-{share}-RW", "member": f"GG-{tag}-DEPT-{share}", "member_type": "group", "reason": "department share"})
        for e in self.employees:
            tag = e["entity"][:3].upper()
            acct = acct_by_emp[e["employee_id"]]["account"]
            memberships.append({"group": f"GG-{tag}-ALL-STAFF", "member": acct, "member_type": "user", "reason": "all staff"})
            memberships.append({"group": f"GG-{tag}-DEPT-{e['department_code']}", "member": acct, "member_type": "user", "reason": "department"})
            memberships.append({"group": f"GG-{tag}-LOC-{e['location']}", "member": acct, "member_type": "user", "reason": "location"})
            if e.get("previous_department_code"):
                memberships.append({"group": f"GG-{tag}-DEPT-{e['previous_department_code']}", "member": acct,
                                    "member_type": "user", "reason": "retained after move"})
        for app in self.model["applications"]:
            ent, tag = app["entity"], app["entity"][:3].upper()
            users_group, admins_group = f"APP-{app['code']}-Users", f"APP-{app['code']}-Admins"
            add_group(users_group, ent, "application", f"{app['name']} users")
            add_group(admins_group, ent, "application_admin", f"{app['name']} administrators")
            for code in app["users"]:
                member = f"GG-{tag}-ALL-STAFF" if code == "ALL" else f"GG-{tag}-DEPT-{code}"
                memberships.append({"group": users_group, "member": member, "member_type": "group", "reason": "application access"})
            for e in self.employees:
                if e["entity"] != ent or e["department_code"] not in app["admins"] or e["grade"] not in ("G4", "G5", "G6"):
                    continue
                admin = admin_by_emp.get(e["employee_id"])
                member = admin["account"] if admin else acct_by_emp[e["employee_id"]]["account"]
                memberships.append({"group": admins_group, "member": member, "member_type": "user", "reason": "application administration"})
        self.sprawl(groups, memberships, acct_by_emp, add_group)
        groups.sort(key=lambda g: g["name"])
        memberships.sort(key=lambda m: (m["group"], m["member"]))
        return groups, memberships

    def sprawl(self, groups, memberships, acct_by_emp, add_group):
        cfg = self.model["sprawl"]
        for ent in self.model["entities"]:
            tag = ent[:3].upper()
            people = [e for e in self.employees if e["entity"] == ent]
            combos = {}
            for e in people:
                combos.setdefault((e["department_code"], e["location"]), []).append(e)
            for (dept, loc), members in sorted(combos.items()):
                if len(members) < cfg["distribution_list_min_members"]:
                    continue
                name = f"DL-{tag}-{dept}-{loc}"
                add_group(name, ent, "distribution_list", f"Mail list for {dept} at {loc}")
                memberships += [{"group": name, "member": acct_by_emp[m["employee_id"]]["account"], "member_type": "user",
                                 "reason": "distribution list"} for m in members]
            for dept in sorted({e["department_code"] for e in people}):
                if len([e for e in people if e["department_code"] == dept]) >= 10:
                    add_group(f"MBX-{tag}-{dept}", ent, "shared_mailbox", f"Shared mailbox access for {dept}")
                    memberships.append({"group": f"MBX-{tag}-{dept}", "member": f"GG-{tag}-DEPT-{dept}", "member_type": "group",
                                        "reason": "shared mailbox"})
            depts = sorted({e["department_code"] for e in people if e["department_code"] != "EXEC"})
            for i in range(cfg["projects"].get(ent, 0)):
                word = cfg["project_words"][i % len(cfg["project_words"])]
                name = f"PRJ-{tag}-{word}{i // len(cfg['project_words']) + 1:02d}"
                closed = self.rng.random() < cfg["closed_project_share"]
                add_group(name, ent, "project", f"{'Closed' if closed else 'Active'} project {word}")
                scope = self.rng.sample(depts, k=min(len(depts), self.rng.randint(1, 3)))
                pool = sorted([e for e in people if e["department_code"] in scope], key=lambda e: e["employee_id"])
                for m in self.rng.sample(pool, k=min(len(pool), self.rng.randint(4, 25))):
                    memberships.append({"group": name, "member": acct_by_emp[m["employee_id"]]["account"], "member_type": "user",
                                        "reason": "project membership"})
            for i in range(cfg["legacy_empty_groups"].get(ent, 0)):
                word = cfg["project_words"][self.rng.randrange(len(cfg["project_words"]))]
                add_group(f"OLD-{tag}-{word}-{i + 1:03d}", ent, "legacy", "No description")

    def pick_owner(self, entity, dept_code):
        owners = sorted([e for e in self.employees if e["entity"] == entity and e["department_code"] == dept_code
                         and e["grade"] in ("G4", "G5", "G6", "G7", "G8")], key=lambda e: e["employee_id"])
        return self.rng.choice(owners) if owners else None

    def service_accounts(self, emp_by_id):
        out = []
        share = self.model["sprawl"]["integration_account_share"]
        for app in self.model["applications"]:
            if self.model["entities"][app["entity"]]["directory"]["type"] != "active_directory":
                continue
            kinds = ["service"] + (["integration"] if self.rng.random() < share else []) + (["batch"] if self.rng.random() < share / 2 else [])
            for kind in kinds:
                owner = self.pick_owner(app["entity"], app["owner"])
                suffix = "" if kind == "service" else f"-{'int' if kind == 'integration' else 'job'}"
                out.append({"account": f"svc-{app['code'].lower()}{suffix}", "entity": app["entity"], "application": app["name"],
                            "kind": kind, "spn": app.get("spn", "") if kind == "service" else "",
                            "owner_employee_id": owner["employee_id"] if owner else "",
                            "owner_hr_status": owner["status"] if owner else ""})
        return out

    def app_registrations(self):
        out = []
        cloud_apps = [a for a in self.model["applications"] if a["entity"] in ("orvessa", "europe")]
        for ent, count in self.model["sprawl"]["app_registrations"].items():
            apps = [a for a in cloud_apps if a["entity"] == ent] or cloud_apps
            for i in range(count):
                app = apps[i % len(apps)]
                purpose = self.rng.choice(["integration", "reporting", "automation", "single sign-on", "test", "vendor connector"])
                owner = self.pick_owner(ent, app["owner"]) or self.pick_owner(ent, "EIT")
                out.append({"name": f"{app['code']}-{purpose.replace(' ', '-')}-{i + 1:02d}", "entity": ent,
                            "application": app["name"], "purpose": purpose,
                            "owner_employee_id": owner["employee_id"] if owner else "",
                            "owner_hr_status": owner["status"] if owner else ""})
        return out

    def run(self):
        for name, cfg in self.model["entities"].items():
            self.build_entity(name, cfg)
        self.apply_lifecycle()
        plan = self.directory_plan()
        return plan


def write_outputs(gen, plan, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "hr_employees.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HR_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(gen.employees)
    with open(os.path.join(out_dir, "hr_events.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(EVENT_FIELDS)
        for i, ev in enumerate(gen.events, 1):
            w.writerow([f"EVT{i:06d}"] + ev)
    with open(os.path.join(out_dir, "directory_plan.json"), "w", newline="\n", encoding="utf-8") as f:
        json.dump(plan, f, indent=1, sort_keys=True)


def fingerprint(out_dir):
    h = hashlib.sha256()
    for name in ("hr_employees.csv", "hr_events.csv", "directory_plan.json"):
        with open(os.path.join(out_dir, name), "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def summary(gen, plan, digest):
    emps = gen.employees
    L = ["# Workforce Summary", "",
         "Generated by `lab/population/generate.py` from `org-model.yaml` and `names.yaml`. "
         "The data files themselves are produced at build time and are not committed.", "",
         f"| Field | Value |", "|---|---|",
         f"| Seed | {gen.model['seed']} |", f"| As of | {gen.model['as_of']} |",
         f"| Output fingerprint (SHA-256) | `{digest}` |", "",
         "## People by entity", "", "| Entity | Zone | Total | Active | Terminated | Contractors | Interns |", "|---|---|---|---|---|---|---|"]
    for ent, cfg in gen.model["entities"].items():
        rows = [e for e in emps if e["entity"] == ent]
        L.append(f"| {cfg['legal_name']} | {cfg['zone']} | {len(rows)} | {sum(e['status'] == 'Active' for e in rows)} | "
                 f"{sum(e['status'] == 'Terminated' for e in rows)} | {sum(e['employment_type'] == 'Contractor' for e in rows)} | "
                 f"{sum(e['employment_type'] == 'Intern' for e in rows)} |")
    L += ["", "## Departments", "", "| Entity | Department | Headcount |", "|---|---|---|"]
    for ent in gen.model["entities"]:
        counts = {}
        for e in emps:
            if e["entity"] == ent:
                counts[e["department"]] = counts.get(e["department"], 0) + 1
        L += [f"| {ent} | {d} | {n} |" for d, n in sorted(counts.items())]
    L += ["", "## Locations", "", "| Location | People |", "|---|---|"]
    locs = {}
    for e in emps:
        locs[e["location"]] = locs.get(e["location"], 0) + 1
    L += [f"| {gen.model['locations'][k]['name']} | {n} |" for k, n in sorted(locs.items())]
    events = {}
    for ev in gen.events:
        events[ev[2]] = events.get(ev[2], 0) + 1
    L += ["", "## Lifecycle events", "", "| Event | Count |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(events.items())]
    L += ["", "## Directory plan", "", "| Object | Count |", "|---|---|",
          f"| Organisational units | {len(plan['organizational_units'])} |",
          f"| User accounts | {len(plan['accounts'])} |",
          f"| Separate admin accounts | {len(plan['admin_accounts'])} |",
          f"| Groups | {len(plan['groups'])} |",
          f"| Group memberships | {len(plan['memberships'])} |",
          f"| Service accounts | {len(plan['service_accounts'])} |",
          f"| Service accounts with SPNs | {sum(1 for s in plan['service_accounts'] if s['spn'])} |",
          f"| Entra app registrations | {len(plan['app_registrations'])} |", ""]
    kinds = {}
    for g in plan["groups"]:
        kinds[g["kind"]] = kinds.get(g["kind"], 0) + 1
    L += ["## Groups by kind", "", "| Kind | Count |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(kinds.items())] + [""]
    return "\n".join(L)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=os.path.join(HERE, "output"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--summary", default=os.path.join(HERE, "SUMMARY.md"))
    args = parser.parse_args()
    gen = Generator(load_yaml("org-model.yaml"), load_yaml("names.yaml"), args.seed)
    plan = gen.run()
    write_outputs(gen, plan, args.out)
    digest = fingerprint(args.out)
    with open(args.summary, "w", newline="\n", encoding="utf-8") as f:
        f.write(summary(gen, plan, digest))
    print(f"{len(gen.employees)} people, {len(plan['groups'])} groups, fingerprint {digest[:16]}")


if __name__ == "__main__":
    main()
