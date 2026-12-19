# 03 — Third-Party and Supply Chain Risk

| Field | Value |
|---|---|
| Phase | 10 |
| Status | Planned |
| CISSP domains | 1. Security and Risk Management |

## Purpose

Control the risk that vendors, acquisitions and software dependencies bring into Orvessa.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Payment terminal, core banking and facilities vendors |
| Zone B — Sendera Microlend | Security due diligence of the Sendera acquisition and its vendors |
| Zone C — OrvessaPay | Open source and SaaS dependencies of OrvessaPay |
| Zone D — Orvessa Europe | ICT third-party providers of Orvessa Europe under DORA |

## Deliverables

Progress: 0 of 9 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Vendor inventory and criticality tiering | Planned | — |
| Due diligence questionnaire based on CSA CAIQ and evidence review process | Planned | — |
| Contract security clauses including right to audit and breach notification | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| DORA register of information for ICT third-party providers | Planned | — |
| Continuous vendor monitoring | Planned | — |
| Software supply chain intake using SBOMs, OpenSSF Scorecard and an open source policy | Planned | — |
| Third-party remote access redesign with session recording | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| M&A security due diligence report for Sendera Microlend | Planned | — |
| Concentration and exit-strategy analysis for critical ICT providers | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- Every critical vendor tiered, assessed and contract-reviewed
- DORA register of information complete for Orvessa Europe
- Every new software dependency gated by Scorecard and SBOM checks

## Tools

CISO Assistant TPRM, CSA CAIQ, OpenSSF Scorecard, Syft, Dependency-Track

## Automation

- Scorecard and SBOM checks run automatically on every new dependency

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-15, SC-45, SC-58, SC-63, SC-76 |
| Fixes | SC-15, SC-45, SC-58, SC-76 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-05 — Vendor compromise through the jump host into the CDE](../../case-studies/README.md#cs-05)
- [CS-06 — Major ICT incident at Orvessa Europe](../../case-studies/README.md#cs-06)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| OG-WRL-017 | Cybersecurity Supply Chain Risk Management | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| GV.SC | Cybersecurity Supply Chain Risk Management |

**Related security roles**

GRC Analyst / Manager, Third-Party Risk Analyst

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
