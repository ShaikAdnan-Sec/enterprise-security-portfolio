# 04 — Privacy and Data Protection

| Field | Value |
|---|---|
| Phase | 10 |
| Status | Planned |
| CISSP domains | 1. Security and Risk Management, 2. Asset Security |

## Purpose

Meet privacy obligations in Malaysia, Singapore and the EU and build privacy into products.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Employee and merchant personal data |
| Zone B — Sendera Microlend | Borrower data held by Sendera |
| Zone C — OrvessaPay | OrvessaPay customer data and the AI support assistant |
| Zone D — Orvessa Europe | GDPR obligations of Orvessa Europe |

## Deliverables

Progress: 0 of 7 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Personal data inventory and records of processing | Planned | — |
| Data subject request process | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Data protection impact assessments for OrvessaPay and the support assistant | Planned | — |
| Breach notification procedures under Malaysia's PDPA, Singapore's PDPA and GDPR | Planned | — |
| Cross-border transfer assessment | Planned | — |
| Privacy-by-design requirements for product teams | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Legal and regulatory change monitoring with impact assessments | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- Records of processing cover every OrvessaPay processing activity
- DPIAs completed for the wallet and the support assistant
- Breach notification drill run against PDPA and GDPR timelines

## Tools

CISO Assistant, Microsoft Purview Data Map within licensed features

## Automation

- Data discovery scans feed the personal data inventory

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-79, SC-89, SC-95 |
| Fixes | SC-79 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-03 — Leaked CI secret to cloud data breach](../../case-studies/README.md#cs-03)
- [CS-04 — Prompt injection against the support assistant](../../case-studies/README.md#cs-04)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| OG-WRL-006 | Cybersecurity Legal Advice | Partial |
| OG-WRL-008 | Privacy Compliance | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| GV.OC | Organizational Context |
| GV.PO | Policy |
| PR.DS | Data Security |

**Related security roles**

Data Security Engineer, GRC Analyst / Manager, Privacy Analyst

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
