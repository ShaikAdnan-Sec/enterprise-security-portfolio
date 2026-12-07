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

**Baseline**

- Priority intelligence requirements agreed with stakeholders
- Vulnerability intelligence feeding patch prioritisation

**Advanced**

- Threat actor profiles with ATT&CK Navigator layers and Attack Flow diagrams
- OpenCTI platform with curated feeds
- Intelligence-driven detections and hunt hypotheses

**Leadership**

- Periodic threat landscape briefings for executives

## Tools

OpenCTI, MISP, ATT&CK Navigator, MITRE Attack Flow, YARA, Sigma

## Automation

- Feed ingestion and enrichment into OpenCTI with indicators pushed to the SIEM

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-51 |
| Fixes | SC-51 |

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

**Job roles evidenced**

SOC Analyst (L1–L3), Detection Engineer, Threat Hunter, Threat Intelligence Analyst, Malware Analyst / Reverse Engineer, Red Team Operator

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
