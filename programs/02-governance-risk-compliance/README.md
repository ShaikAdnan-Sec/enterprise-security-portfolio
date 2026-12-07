# 02 — Governance, Risk and Compliance

| Field | Value |
|---|---|
| Phase | 10 (foundations from 2) |
| Status | Planned |
| CISSP domains | 1. Security and Risk Management, 6. Security Assessment and Testing |

## Purpose

Give Orvessa one information security management system that ties every program to policy, risk and regulatory obligations, with evidence an auditor accepts.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Extension of ISO 27001 scope from Merchant Payments to the whole Group; PCI DSS, PCI PIN and SWIFT CSP |
| Zone B — Sendera Microlend | Policy and control baseline for Sendera |
| Zone C — OrvessaPay | BNM e-money and PCI DSS evidence for OrvessaPay |
| Zone D — Orvessa Europe | DORA ICT risk management framework for Orvessa Europe |

## Deliverables

**Baseline**

- Policy framework of policies, standards and procedures mapped to controls
- Enterprise cyber risk register with risk acceptance workflow and exception process
- Regulatory obligations register covering RMiT, Act 854, PDPA, PCI DSS v4.0.1, PCI PIN, SWIFT CSCF, MAS notices, GDPR and DORA

**Advanced**

- ISMS scope and ISO/IEC 27001:2022 Statement of Applicability
- PCI DSS cardholder data environment scoping and segmentation validation
- Continuous control monitoring with automated evidence collection and OSCAL control catalogues
- Internal audit programme with control testing workpapers

**Leadership**

- System security plans and authorisation decisions for crown-jewel systems
- Unified control framework mapping one control set to every obligation

## Tools

CISO Assistant, Compliance Trestle (OSCAL), Prowler compliance reports, ScubaGear, Steampipe compliance mods

## Automation

- Evidence collectors that export cloud, identity and endpoint configuration on a schedule and attach it to controls
- Control test results pushed to the GRC platform through its API

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-21, SC-42, SC-49, SC-57 |
| Fixes | SC-21, SC-49, SC-57 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-01 — Ransomware through the acquisition](../../case-studies/README.md#cs-01)
- [CS-05 — Vendor compromise through the jump host into the CDE](../../case-studies/README.md#cs-05)
- [CS-06 — Major ICT incident at Orvessa Europe](../../case-studies/README.md#cs-06)
- [CS-08 — Insider theft of card data](../../case-studies/README.md#cs-08)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| OG-WRL-002 | Cybersecurity Policy and Planning | Direct |
| OG-WRL-012 | Security Control Assessment | Direct |
| OG-WRL-013 | Systems Authorization | Partial |
| OG-WRL-014 | Systems Security Management | Direct |
| OG-WRL-016 | Technology Program Auditing | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| GV.PO | Policy |
| GV.RM | Risk Management Strategy |
| GV.OV | Oversight |
| ID.IM | Improvement |

**Job roles evidenced**

GRC Analyst / Manager, IT Auditor, Security Consultant, Security Manager / CISO track

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
