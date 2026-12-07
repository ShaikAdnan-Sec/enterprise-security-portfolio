# 15 — Incident Response and Forensics

| Field | Value |
|---|---|
| Phase | 5 |
| Status | Planned |
| CISSP domains | 7. Security Operations |

## Purpose

Handle serious incidents in a controlled way, meet notification duties and learn from every case.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Ransomware, business email compromise and vendor intrusion scenarios |
| Zone B — Sendera Microlend | Intrusion entering through Sendera |
| Zone C — OrvessaPay | Cloud credential compromise from a leaked CI secret |
| Zone D — Orvessa Europe | DORA major ICT incident at Orvessa Europe |

## Deliverables

**Baseline**

- Incident response plan and severity matrix
- Playbooks for ransomware, business email compromise, cloud credential compromise, insider data theft, DDoS and third-party breach

**Advanced**

- Full incident case studies with timelines, forensics and post-incident reviews
- Disk, memory, Microsoft 365 and cloud forensic procedures with chain of custody
- Case management in DFIR-IRIS
- Notification decision trees for BNM, NACSA, PDPA, MAS, GDPR and DORA

**Leadership**

- Executive tabletop exercise and crisis communications plan
- Law enforcement liaison and evidence handling procedure

## Tools

Velociraptor, Volatility 3, Plaso, Timesketch, Hayabusa, Chainsaw, Eric Zimmerman tools, Microsoft-Extractor-Suite, DFIR-IRIS, AWS CLI with Athena on CloudTrail

## Automation

- Velociraptor hunts and triage collection triggered from SOAR

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-48, SC-80 |
| Fixes | SC-48 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-01 — Ransomware through the acquisition](../../case-studies/README.md#cs-01)
- [CS-02 — Adversary-in-the-middle phishing to business email compromise](../../case-studies/README.md#cs-02)
- [CS-03 — Leaked CI secret to cloud data breach](../../case-studies/README.md#cs-03)
- [CS-04 — Prompt injection against the support assistant](../../case-studies/README.md#cs-04)
- [CS-05 — Vendor compromise through the jump host into the CDE](../../case-studies/README.md#cs-05)
- [CS-06 — Major ICT incident at Orvessa Europe](../../case-studies/README.md#cs-06)
- [CS-07 — Mass account takeover and mule cash-out](../../case-studies/README.md#cs-07)
- [CS-08 — Insider theft of card data](../../case-studies/README.md#cs-08)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| PD-WRL-002 | Digital Forensics | Direct |
| PD-WRL-003 | Incident Response | Direct |
| IN-WRL-001 | Cybercrime Investigation | Partial |
| IN-WRL-002 | Digital Evidence Analysis | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| RS.MA | Incident Management |
| RS.AN | Incident Analysis |
| RS.CO | Incident Response Reporting and Communication |
| RS.MI | Incident Mitigation |

**Job roles evidenced**

SOC Analyst (L1–L3), Incident Responder / DFIR Analyst

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
