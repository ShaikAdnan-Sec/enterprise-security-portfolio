# Documentation Standard

Every artifact in this repository follows this standard, so any reviewer can find, trust and verify the work in the same way across all programs.

## 1. Repository layout

| Path | Contents |
|---|---|
| `company/` | Who Orvessa is: profile, organisation, IT environment as documented by IT |
| `catalog/` | Single source of truth for programs, NICE work roles, security roles, scenarios and case studies |
| `tools/` | Generators and checks for this repository |
| `lab/` | How Orvessa is built: architecture, scenario design, infrastructure code |
| `programs/NN-name/` | One folder per security program |
| `case-studies/` | End-to-end incidents that cross programs |
| `docs/` | Standards, strategy, coverage maps and templates that apply across the repository |
| `ROADMAP.md` | Phases, effort, releases and exit criteria |

Program charters, coverage maps, the scenario catalogue, the case study index and the README are generated from `catalog/` by `tools/build_catalog.py`. Edit the catalog, not the generated files; CI fails if they drift apart.

## 2. Program folder layout

Every program uses the same structure. A folder is created when it first has content.

| Folder | Contents |
|---|---|
| `README.md` | Program charter (generated): purpose, scope, deliverables by level, tools, automation, seeded conditions, framework mapping, status |
| `design/` | Architecture, data flows, threat models, architecture decision records |
| `implementation/` | Code and configuration: Terraform, Ansible, scripts, policies as code |
| `detections/` | Sigma rules and their test datasets (programs that produce detections) |
| `validation/` | Proof that controls work: attack simulations, test results, before-and-after evidence |
| `runbooks/` | Step-by-step operational procedures |
| `policies/` | Policies, standards and procedures owned by the program |
| `reports/` | Finished reports: assessments, test reports, incident reports, board papers |
| `metrics.md` | Measures the program tracks, with current values |

## 3. Deliverable levels

Every program has deliverables at three levels, so each domain is covered from the fundamentals to senior-level work.

| Level | Meaning | Typical audience |
|---|---|---|
| Baseline | Controls and processes every organisation needs, built from nothing where they are missing | Engineers and analysts |
| Advanced | Mature, current-practice capability, automated and validated against real attacks | Senior engineers and specialists |
| Leadership | Strategy, governance, metrics and decisions that steer the capability | Managers, CISO, board |

## 4. Identifiers

| Prefix | Item | Format | Example |
|---|---|---|---|
| FND | Finding | FND-YYYY-NNN | FND-2027-014 |
| RSK | Risk register entry | RSK-NNN | RSK-031 |
| EXC | Risk exception | EXC-NNN | EXC-007 |
| ADR | Architecture decision record | ADR-NNN | ADR-012 |
| POL / STD / PRC | Policy / standard / procedure | POL-NN | POL-04 |
| DET | Detection, independent of SIEM platform | DET-NNN | DET-042 |
| RB | Runbook | RB-NN-NNN (program number) | RB-13-005 |
| INC | Incident | INC-YYYY-NNN | INC-2027-003 |
| TST | Test or exercise | TST-YYYY-NNN | TST-2027-009 |
| SC | Seeded scenario condition | SC-NN | SC-22 |
| CS | Case study | CS-NN | CS-01 |

Identifiers are never reused. Closed items keep their identifier.

## 5. Framework mapping

Every artifact states its mapping in a header table:

| Framework | Used for |
|---|---|
| NIST CSF 2.0 | Category of every control, finding and deliverable (e.g. PR.AA) |
| NICE Framework | Work roles demonstrated by the artifact (e.g. PD-WRL-003) |
| MITRE ATT&CK (Enterprise, Cloud, Mobile) | Technique for every finding, detection, test and incident action |
| MITRE ATLAS and OWASP Top 10 for LLM Applications | AI-specific findings and tests |
| OWASP MASVS | Mobile findings and tests |
| CIS Controls v8.1 | Safeguard for baseline controls |
| ISO/IEC 27001:2022 Annex A | Control reference for policies and audit evidence |
| CISSP domains | Program-level mapping for readers who think in CISSP terms |
| Regulatory | Specific clause where an obligation drives the work |

## 6. Ratings

| Item | Method |
|---|---|
| Technical vulnerability | CVSS v4.0 base score, then priority using EPSS, presence in the CISA KEV catalogue, SSVC decision and asset criticality |
| Finding | Critical / High / Medium / Low based on exploitability and business impact, with the reasoning written out |
| Risk | Likelihood (1–5) × Impact (1–5) on the Orvessa risk matrix, plus FAIR quantification for risks reported to the board |
| Control effectiveness | Not implemented / Partially effective / Effective, based on validation evidence only |

## 7. Evidence rules

1. Every claim that a control exists or works links to evidence in the repository.
2. Accepted evidence: configuration exports, code with commit hash, log queries with their output, screenshots showing system time and hostname, test tool output.
3. Every attack in `validation/` records start and end time in UTC so it can be matched to SIEM data.
4. A control is only marked Effective after a test tried to defeat it.
5. Where possible, validation is automated so it can be rerun: a detection has a test dataset, an emulation plan is encoded in Caldera, a hardening control has a drift check.
6. Evidence is sanitised before commit according to the [safety rules](safety-and-rules-of-engagement.md).
7. A component README keeps three kinds of claim apart: what its tests prove in CI, what was proven on the running system, with the date and a link to the run, and what is not proven yet, with what it waits for. A successful build is not evidence that a control works.

## 8. Document structure

Reports follow this order, as in the [report template](templates/report.md):

1. Document control table: ID, version, date, author, classification, status
2. Executive summary: one page, written for a non-technical executive
3. Scope and method
4. Findings or results, most severe first
5. Recommendations with owner and target date
6. Appendices: evidence, raw output, mapping tables

Templates: [finding](templates/finding.md), [report](templates/report.md), [incident report](templates/incident-report.md), [runbook](templates/runbook.md), [architecture decision record](templates/adr.md), [policy](templates/policy.md), [detection](templates/detection.yml).

## 9. Writing rules

| Rule | Reason |
|---|---|
| State facts with evidence; no speculation presented as a finding | Reports must survive challenge from IT owners and auditors |
| Write the executive summary last | It must reflect the final findings |
| Use Orvessa's names for systems and teams | Reads as an internal document, not a lab write-up |
| Dates in ISO 8601 (2027-03-14), times in UTC | Unambiguous across regions |
| British/Malaysian English spelling | Matches the company's home market |

## 10. Classification

All documents carry the label **Fictional — Portfolio**. In the narrative, Orvessa's internal classification scheme (Public, Internal, Confidential, Restricted) is defined by [program 10](../programs/10-data-security-and-cryptography/README.md) and applied in document control tables.

## 11. Releases

Each completed phase is published as a GitHub release containing:

| Item | Purpose |
|---|---|
| Changelog | New deliverables, findings closed, coverage changes, spend for the phase |
| Retrospective | What worked, what did not, what would be done differently — written in the author's own voice |
| Portfolio kit | CV bullet points, a LinkedIn summary and a one-page PDF overview of what the phase demonstrates |
| Large evidence | Packet captures, memory images and exports too large for git, attached as release assets with a SHA-256 manifest committed to the repository |

## 12. Presentation

The repository is read by people with very different amounts of time. Every artifact is written so a reader gets value at three depths: ten seconds, two minutes, and full review.

| Rule | Detail |
|---|---|
| Two voices, clearly separated | **Portfolio voice** (README, `docs/`, `lab/`, case study introductions) explains what is being demonstrated and why. **In-universe voice** (everything under a program's `reports/`, `policies/` and `runbooks/`) is written as Orvessa's own internal documents, with Orvessa document control headers |
| "What this demonstrates" box | Every report, case study and major deliverable opens with an admonition listing the skills shown, the standards applied and where the evidence is |
| Visuals | Every case study has an Attack Flow diagram, an incident timeline and annotated screenshots; every program has at least one architecture or data-flow diagram rendered from code |
| Demonstration videos | Every case study has a narrated walkthrough of three to five minutes, linked from the case study |
| Branded PDFs | Flagship reports (assessment, penetration test, incident reports, board pack) are also published as PDFs rendered from Markdown with the Orvessa report template |
| Documentation site | The repository is published as a searchable site with GitHub Pages; GitHub is the source, the site is the reading experience |
| Accessibility | Every image has alt text; colour is never the only way information is shown |
| Fictional branding | Orvessa's logo and colours are original; no real organisation's name or branding appears in any lure, document or screenshot |

The "What this demonstrates" box uses this form:

```markdown
!!! abstract "What this demonstrates"
    - **Skills:** Active Directory attack-path analysis, Kerberos abuse detection
    - **Standards:** MITRE ATT&CK v18, NIST CSF 2.0 PR.AA
    - **Evidence:** BloodHound exports, detection test results, retest report
```

## 13. Repository hygiene

| Practice | Reason |
|---|---|
| Required checks on every push and pull request | Generated files, links and secret scanning must pass; a failing check is fixed before anything else is merged |
| Renovate for dependency updates (Renovate GitHub App installed on the repository) | Keeps every pinned version current |
| GitHub secret scanning and push protection enabled | Stops credentials reaching the history |
| Private vulnerability reporting enabled | Matches [SECURITY.md](../SECURITY.md) |
| Repository topics and social preview image set | The repository is findable and presents well when shared |
