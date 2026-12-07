# 06 — Identity and Access Management

| Field | Value |
|---|---|
| Phase | 5 |
| Status | Planned |

## Purpose

Make identity the strongest control in Orvessa instead of the easiest path to Tier 0.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Active Directory, Entra ID, privileged access and help desk processes |
| Zone B — Sendera Microlend | Sendera directory clean-up and migration into the Group forest |
| Zone C — OrvessaPay | Customer identity for OrvessaPay and workload identities in AWS |

## Deliverables

- AD tiered administration model and privileged access workstations
- Entra ID conditional access baseline with phishing-resistant MFA for administrators
- Privileged access management with just-in-time elevation
- Joiner-mover-leaver automation driven by the HR dataset
- Access reviews and certification
- Non-human identity and secrets inventory with rotation
- Help desk caller verification procedure
- AD Certificate Services hardening
- Identity threat detection and response rules
- Customer identity protection for OrvessaPay: credential stuffing defences and step-up authentication

## NICE Framework work roles

| ID | Work role |
|---|---|
| IO-WRL-007 | Technical Support |
| DD-WRL-001 | Cybersecurity Architecture |

## NIST CSF 2.0 categories

| ID | Category |
|---|---|
| PR.AA | Identity Management, Authentication, and Access Control |
| DE.CM | Continuous Monitoring |

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
