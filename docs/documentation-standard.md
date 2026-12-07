# Documentation Standard

Every artifact in this repository follows this standard, so any reviewer can find, trust and verify the work in the same way across all programs.

## 1. Repository layout

| Path | Contents |
|---|---|
| `company/` | Who Orvessa is: profile, organisation, IT environment as documented by IT |
| `lab/` | How Orvessa is built: architecture, scenario design, infrastructure code |
| `programs/NN-name/` | One folder per security program |
| `docs/` | Standards that apply across the repository |
| `ROADMAP.md` | Phases, order of work and exit criteria |

## 2. Program folder layout

Every program uses the same structure. A folder is created when it first has content.

| Folder | Contents |
|---|---|
| `README.md` | Program charter: purpose, scope, deliverables, framework mapping, status |
| `design/` | Architecture, data flows, threat models, architecture decision records |
| `implementation/` | Code and configuration: Terraform, Ansible, scripts, policies as code, detection rules |
| `validation/` | Proof that controls work: attack simulations, test results, before-and-after evidence |
| `runbooks/` | Step-by-step operational procedures |
| `policies/` | Policies, standards and procedures owned by the program |
| `reports/` | Finished reports: assessments, test reports, incident reports, board papers |
| `metrics.md` | Measures the program tracks, with current values |

## 3. Identifiers

| Prefix | Item | Format | Example |
|---|---|---|---|
| FND | Finding | FND-YYYY-NNN | FND-2027-014 |
| RSK | Risk register entry | RSK-NNN | RSK-031 |
| EXC | Risk exception | EXC-NNN | EXC-007 |
| ADR | Architecture decision record | ADR-NNN | ADR-012 |
| POL / STD / PRC | Policy / standard / procedure | POL-NN | POL-04 |
| DET | Detection rule | DET-PLATFORM-NNN | DET-ELASTIC-042 |
| RB | Runbook | RB-NN-NNN (program number) | RB-13-005 |
| INC | Incident | INC-YYYY-NNN | INC-2027-003 |
| TST | Test or exercise | TST-YYYY-NNN | TST-2027-009 |
| SC | Seeded scenario condition | SC-NN | SC-22 |

Identifiers are never reused. Closed items keep their identifier.

## 4. Framework mapping

Every artifact states its mapping in a header table:

| Framework | Used for |
|---|---|
| NIST CSF 2.0 | Category of every control, finding and deliverable (e.g. PR.AA) |
| NICE Framework | Work roles demonstrated by the artifact (e.g. PD-WRL-003) |
| MITRE ATT&CK (Enterprise, Cloud, Mobile) | Technique for every finding, detection, test and incident action |
| MITRE ATLAS | Technique for AI-specific findings and tests |
| CIS Controls v8.1 | Safeguard for baseline controls |
| ISO/IEC 27001:2022 Annex A | Control reference for policies and audit evidence |
| Regulatory | Specific clause where an obligation drives the work |

## 5. Ratings

| Item | Method |
|---|---|
| Technical vulnerability | CVSS v4.0 base score, then adjusted priority using EPSS, presence in the CISA KEV catalogue and asset criticality |
| Finding | Critical / High / Medium / Low based on exploitability and business impact, with the reasoning written out |
| Risk | Likelihood (1–5) × Impact (1–5) on the Orvessa risk matrix, plus FAIR quantification for risks reported to the board |
| Control effectiveness | Not implemented / Partially effective / Effective, based on validation evidence only |

## 6. Evidence rules

1. Every claim that a control exists or works links to evidence in the repository.
2. Accepted evidence: configuration exports, code with commit hash, log queries with their output, screenshots showing system time and hostname, test tool output.
3. Every attack in `validation/` records start and end time in UTC so it can be matched to SIEM data.
4. A control is only marked Effective after a test tried to defeat it.
5. Evidence is sanitised before commit: no real secrets, no personal data, lab credentials rotated after each build.

## 7. Document structure

Reports follow this order:

1. Document control table: ID, version, date, author, classification, status
2. Executive summary: one page, written for a non-technical executive
3. Scope and method
4. Findings or results, most severe first
5. Recommendations with owner and target date
6. Appendices: evidence, raw output, mapping tables

Each finding contains: identifier, title, severity, affected assets, description, evidence, business impact, ATT&CK mapping, recommendation, and retest result.

## 8. Writing rules

| Rule | Reason |
|---|---|
| State facts with evidence; no speculation presented as a finding | Reports must survive challenge from IT owners and auditors |
| Write the executive summary last | It must reflect the final findings |
| Use Orvessa's names for systems and teams | Reads as an internal document, not a lab write-up |
| Dates in ISO 8601 (2027-03-14), times in UTC | Unambiguous across regions |
| British/Malaysian English spelling | Matches the company's home market |

## 9. Classification

All documents carry the label **Fictional — Portfolio**. In the narrative, Orvessa's internal classification scheme (Public, Internal, Confidential, Restricted) is defined by [program 10](../programs/10-data-security-and-cryptography/) and applied in document control tables.
