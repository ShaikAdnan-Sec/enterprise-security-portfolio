# 14 — Threat Intelligence

| Field | Value |
|---|---|
| Phase | 13 |
| Status | Planned |
| CISSP domains | 7. Security Operations |

## Purpose

Focus Orvessa's defences on the adversaries most likely to target it.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Threats to payments, treasury and corporate identity |
| Zone B — Sendera Microlend | Threats exploiting acquired, low-maturity environments |
| Zone C — OrvessaPay | Fraud and account takeover threats to OrvessaPay |
| Zone D — Orvessa Europe | Threats to EU payment institutions |

## Deliverables

Progress: 0 of 7 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Priority intelligence requirements agreed with stakeholders | Planned | — |
| Vulnerability intelligence feeding patch prioritisation | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Threat actor profiles with ATT&CK Navigator layers and Attack Flow diagrams | Planned | — |
| OpenCTI platform with curated feeds | Planned | — |
| Intelligence-driven detections and hunt hypotheses | Planned | — |
| Digital risk protection: lookalike domain and leaked credential monitoring for the lab domain | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Periodic threat landscape briefings for executives | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- Intelligence requirements answered in at least two briefings
- At least three actor profiles with Navigator layers
- At least ten detections or hunts driven by intelligence

## Tools

OpenCTI, MISP, ATT&CK Navigator, MITRE Attack Flow, YARA, Sigma, dnstwist

## Automation

- Feed ingestion and enrichment into OpenCTI with indicators pushed to the SIEM

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-51, SC-86 |
| Fixes | SC-51, SC-86 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| PD-WRL-006 | Threat Analysis | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| ID.RA | Risk Assessment |
| DE.AE | Adverse Event Analysis |

**Related security roles**

SOC Analyst (L1–L3), Detection Engineer, Threat Hunter, Threat Intelligence Analyst, Malware Analyst / Reverse Engineer, Red Team Operator

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
