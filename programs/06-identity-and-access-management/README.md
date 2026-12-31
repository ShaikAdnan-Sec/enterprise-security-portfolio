# 06 — Identity and Access Management

| Field | Value |
|---|---|
| Phase | 6 |
| Status | Planned |
| CISSP domains | 5. Identity and Access Management |

## Purpose

Make identity the strongest control in Orvessa instead of the easiest path to Tier 0.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Active Directory, Entra ID, privileged access and help desk processes |
| Zone B — Sendera Microlend | Sendera directory clean-up and migration into the Group forest |
| Zone C — OrvessaPay | Customer identity for OrvessaPay and workload identities in AWS |
| Zone D — Orvessa Europe | Guest and contractor access to the Azure subscription |

## Deliverables

Progress: 0 of 15 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Joiner-mover-leaver automation driven by the HR dataset | Planned | — |
| Windows LAPS and removal of standing local administrator rights | Planned | — |
| Help desk caller verification procedure | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| AD tiered administration model and privileged access workstations | Planned | — |
| Entra ID conditional access baseline with phishing-resistant MFA (FIDO2 passkeys, Windows Hello for Business) | Planned | — |
| Privileged access management with just-in-time elevation through Entra PIM and Teleport | Planned | — |
| Access reviews and certification | Planned | — |
| Non-human identity and secrets inventory with rotation in OpenBao | Planned | — |
| AD Certificate Services hardening | Planned | — |
| Identity threat detection and response rules | Planned | — |
| Customer identity protection for OrvessaPay with Keycloak: credential stuffing defences, step-up and risk-based authentication | Planned | — |
| Migration from Entra Connect Sync to Entra Cloud Sync | Planned | — |
| Passkeys for OrvessaPay customers | Planned | — |
| Role-based access model built from role mining (identity governance) | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Identity strategy and target operating model | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- No attack path from Domain Users to Tier 0 in scheduled BloodHound regression
- All administrators use phishing-resistant MFA
- Joiner-mover-leaver changes applied within 15 minutes of the HR event
- No secret older than its rotation period

## Tools

BloodHound CE, PingCastle, Certipy, Maester, Entra ID Conditional Access and PIM, Windows LAPS, Teleport Community, OpenBao, Keycloak, Entra Cloud Sync

## Automation

- Joiner-mover-leaver provisioning from the HR source to AD, Entra ID and applications
- Scheduled attack-path regression with BloodHound to prove closed paths stay closed
- Maester tests run in CI against the Entra ID tenant

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-54 |
| Fixes | SC-01, SC-02, SC-03, SC-04, SC-05, SC-06, SC-08, SC-09, SC-10, SC-11, SC-12, SC-15, SC-22, SC-23, SC-35, SC-38, SC-39, SC-52, SC-54, SC-67, SC-73, SC-81, SC-88, SC-89, SC-100 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-02 — Adversary-in-the-middle phishing to business email compromise](../../case-studies/README.md#cs-02)
- [CS-07 — Mass account takeover and mule cash-out](../../case-studies/README.md#cs-07)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| IO-WRL-007 | Technical Support | Direct |
| DD-WRL-001 | Cybersecurity Architecture | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| PR.AA | Identity Management, Authentication, and Access Control |
| DE.CM | Continuous Monitoring |

**Related security roles**

IAM Engineer, Security Architect

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
