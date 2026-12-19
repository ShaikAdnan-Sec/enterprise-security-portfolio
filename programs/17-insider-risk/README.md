# 17 — Insider Risk

| Field | Value |
|---|---|
| Phase | 14 |
| Status | Planned |
| CISSP domains | 1. Security and Risk Management, 7. Security Operations |

## Purpose

Detect and manage harm from people who already have legitimate access.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Access to card data, credit data and treasury |
| Zone B — Sendera Microlend | Staff with broad access in Sendera's flat environment |
| Zone C — OrvessaPay | Engineers with production access |
| Zone D — Orvessa Europe | Contractors with guest access |

## Deliverables

Progress: 0 of 5 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Insider risk program charter agreed with HR and Legal | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Behavioural indicators and data sources, including HR leaver signals | Planned | — |
| Detections for data exfiltration and privilege misuse | Planned | — |
| Investigation procedure that respects privacy obligations | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Simulated insider cases and program metrics | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- At least three insider detections tested
- Investigation procedure approved by the HR and Legal roles
- CS-08 published

## Tools

Elastic Security, Jupyter, HR dataset

## Automation

- Leaver and role-change events from HR feed raise monitoring priority automatically

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-44, SC-89 |
| Fixes | SC-44, SC-89 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-08 — Insider theft of card data](../../case-studies/README.md#cs-08)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| PD-WRL-005 | Insider Threat Analysis | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| GV.RR | Roles, Responsibilities, and Authorities |
| DE.CM | Continuous Monitoring |
| DE.AE | Adverse Event Analysis |

**Related security roles**

Insider Risk Analyst

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
