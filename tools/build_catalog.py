import argparse
import filecmp
import os
import shutil
import sys
import tempfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CSF = {
    "GV.OC": "Organizational Context", "GV.RM": "Risk Management Strategy",
    "GV.RR": "Roles, Responsibilities, and Authorities", "GV.PO": "Policy",
    "GV.OV": "Oversight", "GV.SC": "Cybersecurity Supply Chain Risk Management",
    "ID.AM": "Asset Management", "ID.RA": "Risk Assessment", "ID.IM": "Improvement",
    "PR.AA": "Identity Management, Authentication, and Access Control",
    "PR.AT": "Awareness and Training", "PR.DS": "Data Security",
    "PR.PS": "Platform Security", "PR.IR": "Technology Infrastructure Resilience",
    "DE.CM": "Continuous Monitoring", "DE.AE": "Adverse Event Analysis",
    "RS.MA": "Incident Management", "RS.AN": "Incident Analysis",
    "RS.CO": "Incident Response Reporting and Communication", "RS.MI": "Incident Mitigation",
    "RC.RP": "Incident Recovery Plan Execution", "RC.CO": "Incident Recovery Communication",
}

CISSP = {
    1: "Security and Risk Management", 2: "Asset Security",
    3: "Security Architecture and Engineering", 4: "Communication and Network Security",
    5: "Identity and Access Management", 6: "Security Assessment and Testing",
    7: "Security Operations", 8: "Software Development Security",
}

NICE_CATEGORIES = [
    ("OG", "Oversight and Governance"), ("DD", "Design and Development"),
    ("IO", "Implementation and Operation"), ("PD", "Protection and Defense"),
    ("IN", "Investigation"),
]

ZONES = {
    "A": "Zone A — Orvessa Group", "B": "Zone B — Sendera Microlend",
    "C": "Zone C — OrvessaPay", "D": "Zone D — Orvessa Europe",
}

LEVELS = [("B", "Baseline"), ("A", "Advanced"), ("L", "Leadership")]


def load(name):
    with open(os.path.join(ROOT, "catalog", name), encoding="utf-8") as f:
        return yaml.safe_load(f)


def folder(p):
    return f"{p['num']}-{p['slug']}"


def anchor(text):
    return text.lower().replace(" ", "-")


def validate(programs, roles, jobs, scenarios, cases):
    errors = []
    nums = {p["num"] for p in programs}
    role_ids = {r["id"] for r in roles}
    by_num = {p["num"]: p for p in programs}
    if len(roles) != 42 or len(role_ids) != 42:
        errors.append("NICE role list must contain 42 unique roles")
    for r in roles:
        if r["primary"] not in nums:
            errors.append(f"{r['id']}: unknown primary program {r['primary']}")
        elif r["id"] not in by_num[r["primary"]]["roles"]:
            errors.append(f"{r['id']}: not listed in primary program {r['primary']}")
        if r["depth"] not in ("Direct", "Partial"):
            errors.append(f"{r['id']}: depth must be Direct or Partial")
        if r["depth"] == "Partial" and not r.get("note"):
            errors.append(f"{r['id']}: Partial depth needs a note")
    for p in programs:
        for r in p["roles"]:
            if r not in role_ids:
                errors.append(f"{p['num']}: unknown NICE role {r}")
        for c in p["csf"]:
            if c not in CSF:
                errors.append(f"{p['num']}: unknown CSF category {c}")
        for d in p["cissp"]:
            if d not in CISSP:
                errors.append(f"{p['num']}: unknown CISSP domain {d}")
        for d in p["deliverables"]:
            if d[:3] not in ("B: ", "A: ", "L: "):
                errors.append(f"{p['num']}: deliverable missing level prefix: {d}")
        levels = {d[0] for d in p["deliverables"]}
        if not {"B", "A", "L"} <= levels:
            errors.append(f"{p['num']}: needs Baseline, Advanced and Leadership deliverables")
        if not any(p["num"] in s["found"] + s["fixed"] for s in scenarios):
            errors.append(f"{p['num']}: no seeded condition exercises this program")
        if not any(p["num"] in j["programs"] for j in jobs):
            errors.append(f"{p['num']}: not linked to any job role")
    seen = set()
    for s in scenarios:
        if s["id"] in seen:
            errors.append(f"{s['id']}: duplicate")
        seen.add(s["id"])
        for n in s["found"] + s["fixed"]:
            if n not in nums:
                errors.append(f"{s['id']}: unknown program {n}")
        if s["mode"] not in ("core", "variant"):
            errors.append(f"{s['id']}: mode must be core or variant")
    scen = {s["id"]: s for s in scenarios}
    for c in cases:
        for sid in c["scenarios"]:
            if sid not in scen:
                errors.append(f"{c['id']}: unknown scenario {sid}")
            elif scen[sid]["mode"] != "core":
                errors.append(f"{c['id']}: {sid} must be core because the case study depends on it")
        for n in c["programs"]:
            if n not in nums:
                errors.append(f"{c['id']}: unknown program {n}")
    for j in jobs:
        for n in j["programs"]:
            if n not in nums:
                errors.append(f"{j['title']}: unknown program {n}")
    return errors


def program_link(p, prefix):
    return f"[{p['num']} — {p['title']}]({prefix}programs/{folder(p)}/)"


def write(out, rel, text):
    path = os.path.join(out, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def render_program(p, roles, jobs, scenarios, cases):
    role_by_id = {r["id"]: r for r in roles}
    L = [f"# {p['num']} — {p['title']}", "",
         "| Field | Value |", "|---|---|",
         f"| Phase | {p['phase']} |", "| Status | Planned |",
         "| CISSP domains | " + ", ".join(f"{d}. {CISSP[d]}" for d in p["cissp"]) + " |", "",
         "## Purpose", "", p["purpose"], "",
         "## Scope", "", "| Zone | Scope |", "|---|---|"]
    for z in "ABCD":
        if z in p["zones"]:
            L.append(f"| {ZONES[z]} | {p['zones'][z]} |")
    L += ["", "## Deliverables", ""]
    for code, name in LEVELS:
        items = [d[3:] for d in p["deliverables"] if d[0] == code]
        if items:
            L += [f"**{name}**", ""] + [f"- {x}" for x in items] + [""]
    L += ["## Tools", "", ", ".join(p["tools"]), "", "## Automation", ""]
    L += [f"- {a}" for a in p["automation"]]
    finds = [s for s in scenarios if p["num"] in s["found"]]
    fixes = [s for s in scenarios if p["num"] in s["fixed"]]
    L += ["", "## Seeded conditions", "",
          "| Role in program | Conditions |", "|---|---|",
          "| Finds | " + (", ".join(s["id"] for s in finds) or "—") + " |",
          "| Fixes | " + (", ".join(s["id"] for s in fixes) or "—") + " |", "",
          "Details in the [scenario catalogue](../../lab/scenario-catalogue.md).", ""]
    pc = [c for c in cases if p["num"] in c["programs"]]
    if pc:
        L += ["## Case studies", ""]
        L += [f"- [{c['id']} — {c['title']}](../../case-studies/README.md#{anchor(c['id'])})" for c in pc]
        L.append("")
    L += ["## Framework mapping", "", "**NICE Framework work roles**", ""]
    if p["roles"]:
        L += ["| ID | Work role | Depth |", "|---|---|---|"]
        for r in p["roles"]:
            role = role_by_id[r]
            L.append(f"| {r} | {role['name']} | {role['depth']} |")
    else:
        L.append("No NICE work role describes this domain directly; it is evidenced through the CSF categories and job roles below.")
    L += ["", "**NIST CSF 2.0 categories**", "", "| ID | Category |", "|---|---|"]
    L += [f"| {c} | {CSF[c]} |" for c in p["csf"]]
    jr = [j["title"] for j in jobs if p["num"] in j["programs"]]
    L += ["", "**Job roles evidenced**", "", ", ".join(jr), "",
          "## Structure", "",
          "Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).", ""]
    return "\n".join(L)


def render_nice(programs, roles):
    by_num = {p["num"]: p for p in programs}
    direct = sum(1 for r in roles if r["depth"] == "Direct")
    L = ["# NICE Framework Coverage", "",
         f"All {len(roles)} NICE Framework work roles mapped to the program that holds their primary evidence. "
         f"{direct} are demonstrated directly; {len(roles) - direct} are demonstrated partially because part of the role "
         "can only be performed inside government or law enforcement, and each partial role says what is covered.", ""]
    for code, cname in NICE_CATEGORIES:
        L += [f"## {cname} ({code})", "", "| ID | Work role | Primary evidence | Depth | Notes |", "|---|---|---|---|---|"]
        for r in roles:
            if r["id"].startswith(code):
                L.append(f"| {r['id']} | {r['name']} | {program_link(by_num[r['primary']], '../../')} | {r['depth']} | {r.get('note', '')} |")
        L.append("")
    L += ["## Domains outside the NICE Framework", "",
          "These programs cover work that employers hire for but the NICE Framework does not name as a work role:", ""]
    L += [f"- {program_link(p, '../../')}" for p in programs if not p["roles"]]
    L.append("")
    return "\n".join(L)


def render_jobs(programs, jobs):
    by_num = {p["num"]: p for p in programs}
    L = ["# Job Role Coverage", "",
         "Common security job titles and where to find the evidence for each. The first program listed is the main one.", "",
         "| Job role | Where to look |", "|---|---|"]
    for j in jobs:
        L.append(f"| {j['title']} | " + "<br>".join(program_link(by_num[n], '../../') for n in j["programs"]) + " |")
    L.append("")
    return "\n".join(L)


def render_cissp(programs):
    L = ["# CISSP Domain Coverage", "", "Programs mapped to the eight domains of the ISC2 CISSP Common Body of Knowledge.", ""]
    for d, name in CISSP.items():
        L += [f"## {d}. {name}", ""]
        L += [f"- {program_link(p, '../../')}" for p in programs if d in p["cissp"]]
        L.append("")
    return "\n".join(L)


def render_scenarios(programs, scenarios):
    core = [s for s in scenarios if s["mode"] == "core"]
    var = [s for s in scenarios if s["mode"] == "variant"]
    L = ["# Scenario Catalogue", "",
         "Generated from `catalog/scenarios.yaml`. How the catalogue is used, including blind seeding, is explained in [scenario design](scenario-design.md).", "",
         f"{len(scenarios)} conditions: {len(core)} core, {len(var)} variant.", "",
         "| ID | Zone | Condition | Type | Mode | ATT&CK / ATLAS / OWASP | Found by | Fixed by |",
         "|---|---|---|---|---|---|---|---|"]
    for s in scenarios:
        cond = s["condition"] + (f" — *Safe build: {s['safety']}*" if s.get("safety") else "")
        L.append(f"| {s['id']} | {s['zones'].replace(' ', ', ')} | {cond} | {s['type']} | {s['mode'].capitalize()} | {s['ref']} | "
                 f"{', '.join(s['found'])} | {', '.join(s['fixed'])} |")
    L.append("")
    return "\n".join(L)


def render_cases(programs, cases):
    by_num = {p["num"]: p for p in programs}
    L = ["# Case Studies", "",
         "End-to-end stories that cross programs: the attack, how it was detected, the response and forensics, the root cause, "
         "the regulatory notifications, the control improvements, and the board-level summary. Each case study is run in the lab "
         "and every step links to evidence.", "",
         "| ID | Case study | Phase | Status |", "|---|---|---|---|"]
    for c in cases:
        L.append(f"| [{c['id']}](#{anchor(c['id'])}) | {c['title']} | {c['phase']} | Planned |")
    L.append("")
    for c in cases:
        L += [f"## {c['id']}", "", f"**{c['title']}**", "", c["summary"], "",
              "| Field | Value |", "|---|---|",
              f"| Zones | {c['zones']} |",
              f"| Seeded conditions | {', '.join(c['scenarios'])} |",
              f"| Programs | " + "<br>".join(program_link(by_num[n], '../') for n in c["programs"]) + " |",
              f"| Obligations | {', '.join(c['obligations'])} |", ""]
    return "\n".join(L)


def render_readme(programs, roles, jobs, scenarios, cases):
    direct = sum(1 for r in roles if r["depth"] == "Direct")
    L = ["# Enterprise Security Portfolio — Orvessa Financial Group", "",
         "A complete enterprise security function, built and run end to end on a fictional financial services group.", "",
         "**Author:** Shaik Adnan", "",
         "## What this is", "",
         "Orvessa Financial Group is a payments, e-wallet and lending company with ~3,400 staff across Malaysia, Singapore and the "
         "Netherlands. It has a mature-on-paper corporate estate, a newly acquired subsidiary with almost no controls, a cloud-native "
         "consumer app, and an EU subsidiary on a different cloud. It is fictional, but everything in it is built for real: "
         "infrastructure as code, real attacks, real detections, real incidents, and the documentation a security function produces "
         "around all of it.", "",
         "## Start here", "",
         "| If you want to see | Go to |", "|---|---|",
         "| A complete attack, detection and response story | [Case studies](case-studies/README.md) |",
         "| Evidence for a specific job role | [Job role coverage](docs/coverage/job-roles.md) |",
         "| The company and its environment | [Company profile](company/company-profile.md) and [IT environment](company/it-environment.md) |",
         "| How the work is planned | [Roadmap](ROADMAP.md) |", "",
         "## The company", "",
         "| Zone | Environment | Maturity |", "|---|---|---|",
         "| A | Orvessa Group corporate, payments and data centre | Mature on paper, gaps in practice |",
         "| B | Sendera Microlend, acquired 2026 | Minimal controls |",
         "| C | OrvessaPay on AWS | Modern, cloud-native |",
         "| D | Orvessa Europe B.V. on Azure | Cloud-first, DORA-regulated, Microsoft security stack |", "",
         "## Programs", "",
         "Each program has Baseline, Advanced and Leadership deliverables, so every domain is covered from the fundamentals to senior-level work.", "",
         "| # | Program | Phase | CISSP domains | Status |", "|---|---|---|---|---|"]
    for p in programs:
        L.append(f"| [{p['num']}](programs/{folder(p)}/) | {p['title']} | {p['phase']} | {', '.join(str(d) for d in p['cissp'])} | Planned |")
    L += ["", "## Coverage", "",
          "| Framework | Coverage | Detail |", "|---|---|---|",
          f"| NICE Framework work roles | {len(roles)} of {len(roles)} ({direct} direct, {len(roles) - direct} partial) | [NICE coverage](docs/coverage/nice.md) |",
          "| CISSP domains | 8 of 8 | [CISSP coverage](docs/coverage/cissp.md) |",
          f"| Job roles | {len(jobs)} common security job titles | [Job role coverage](docs/coverage/job-roles.md) |",
          f"| Seeded conditions | {len(scenarios)} conditions across 4 zones | [Scenario catalogue](lab/scenario-catalogue.md) |",
          f"| Case studies | {len(cases)} end-to-end incidents | [Case studies](case-studies/README.md) |", "",
          "## How it is built", "",
          "| Document | Contents |", "|---|---|",
          "| [Roadmap](ROADMAP.md) | Phases, effort estimates, releases and exit criteria |",
          "| [Documentation standard](docs/documentation-standard.md) | Folder layout, identifiers, framework mapping, ratings, evidence rules |",
          "| [Tooling strategy](docs/tooling-strategy.md) | Tools used, why, and their commercial equivalents |",
          "| [Automation](docs/automation.md) | Everything automated, from building the company to reporting |",
          "| [Safety and rules of engagement](docs/safety-and-rules-of-engagement.md) | Limits that keep the lab legal and contained |",
          "| [Lab architecture](lab/architecture.md) | How Orvessa runs across a laptop, AWS and Azure, with cost controls |",
          "| [Scenario design](lab/scenario-design.md) | How weaknesses are seeded, including blind seeding |",
          "| [Templates](docs/templates/) | Report, finding, runbook, ADR, policy, incident and detection templates |", "",
          "## Status", "",
          "Phase 0 (Foundation) is complete. Phase 1 (Build the company) is next.", "",
          "## Licence", "",
          "Code is licensed under the [MIT License](LICENSE). Documentation is licensed under [CC BY 4.0](LICENSE-docs.md).", ""]
    return "\n".join(L)


def generate(out):
    programs = load("programs.yaml")
    roles = load("nice-roles.yaml")
    jobs = load("job-roles.yaml")
    scenarios = load("scenarios.yaml")
    cases = load("case-studies.yaml")
    errors = validate(programs, roles, jobs, scenarios, cases)
    if errors:
        for e in errors:
            print("ERROR:", e)
        sys.exit(1)
    for p in programs:
        write(out, f"programs/{folder(p)}/README.md", render_program(p, roles, jobs, scenarios, cases))
    write(out, "docs/coverage/nice.md", render_nice(programs, roles))
    write(out, "docs/coverage/job-roles.md", render_jobs(programs, jobs))
    write(out, "docs/coverage/cissp.md", render_cissp(programs))
    write(out, "lab/scenario-catalogue.md", render_scenarios(programs, scenarios))
    write(out, "case-studies/README.md", render_cases(programs, cases))
    write(out, "README.md", render_readme(programs, roles, jobs, scenarios, cases))
    return programs


def generated_files(out):
    files = []
    for root, _, names in os.walk(out):
        for n in names:
            files.append(os.path.relpath(os.path.join(root, n), out))
    return sorted(files)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        tmp = tempfile.mkdtemp()
        generate(tmp)
        stale = [f for f in generated_files(tmp)
                 if not os.path.exists(os.path.join(ROOT, f)) or not filecmp.cmp(os.path.join(tmp, f), os.path.join(ROOT, f), shallow=False)]
        shutil.rmtree(tmp)
        if stale:
            print("Generated files are out of date. Run: python tools/build_catalog.py")
            for f in stale:
                print("  " + f)
            sys.exit(1)
        print("Generated files are up to date.")
        return
    programs = generate(ROOT)
    keep = {folder(p) for p in programs}
    pdir = os.path.join(ROOT, "programs")
    for name in os.listdir(pdir):
        path = os.path.join(pdir, name)
        if os.path.isdir(path) and name not in keep and os.listdir(path) == ["README.md"]:
            shutil.rmtree(path)
    print(f"Generated {len(programs)} program charters and coverage documents.")


if __name__ == "__main__":
    main()
