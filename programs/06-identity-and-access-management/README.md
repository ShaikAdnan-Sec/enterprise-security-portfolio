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

**Baseline**

- Joiner-mover-leaver automation driven by the HR dataset
- Windows LAPS and removal of standing local administrator rights
- Help desk caller verification procedure

**Advanced**

- AD tiered administration model and privileged access workstations
- Entra ID conditional access baseline with phishing-resistant MFA (FIDO2 passkeys, Windows Hello for Business)
- Privileged access management with just-in-time elevation through Entra PIM and Teleport
- Access reviews and certification
- Non-human identity and secrets inventory with rotation in OpenBao
- AD Certificate Services hardening
- Identity threat detection and response rules
- Customer identity protection for OrvessaPay with Keycloak: credential stuffing defences, step-up and risk-based authentication

**Leadership**

- Identity strategy and target operating model

## Tools

BloodHound CE, PingCastle, Certipy, Maester, Entra ID Conditional Access and PIM, Windows LAPS, Teleport Community, OpenBao, Keycloak

## Automation

- Joiner-mover-leaver provisioning from the HR source to AD, Entra ID and applications
- Scheduled attack-path regression with BloodHound to prove closed paths stay closed
- Maester tests run in CI against the Entra ID tenant

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-54 |
| Fixes | SC-01, SC-02, SC-03, SC-04, SC-05, SC-06, SC-08, SC-09, SC-10, SC-11, SC-12, SC-15, SC-22, SC-23, SC-35, SC-39, SC-52, SC-54, SC-67, SC-73 |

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

**Job roles evidenced**

IAM Engineer, Security Architect

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
