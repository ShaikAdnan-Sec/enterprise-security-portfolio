# 21 — Fraud and Payment Security

| Field | Value |
|---|---|
| Phase | 14 |
| Status | Planned |
| CISSP domains | 7. Security Operations |

## Purpose

Protect Orvessa's payment flows and customers from fraud, account takeover and abuse, where cyber attacks become financial loss.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Merchant acquiring, POS terminals and treasury payments |
| Zone B — Sendera Microlend | Loan disbursement fraud at Sendera |
| Zone C — OrvessaPay | OrvessaPay wallet, P2P transfers and BNPL |
| Zone D — Orvessa Europe | Cross-border settlement fraud |

## Deliverables

Progress: 0 of 9 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Payment fraud risk assessment | Planned | — |
| Fraud incident playbook | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Transaction monitoring rules and anomaly detection on synthetic PaySim-style transaction data | Planned | — |
| Account takeover defences with device binding and risk-based authentication | Planned | — |
| Money mule detection with graph analytics | Planned | — |
| Payment card and terminal security: EMV, 3-D Secure and PCI PIN key management | Planned | — |
| Business logic abuse controls for promotions, refunds and race conditions | Planned | — |
| Call-back verification for payment detail changes, resistant to voice and video deepfakes | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Fraud metrics and fraud-cyber fusion operating model | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- Fraud model evaluated with precision and recall on labelled synthetic data
- Account takeover defences stop a replay of CS-07
- Mule detection graph analysis published

## Tools

Python, pandas, scikit-learn, Neo4j, Elastic Security, Keycloak

## Automation

- Scoring pipeline that flags suspicious transactions into the SOC queue

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-66, SC-67, SC-68, SC-83, SC-88, SC-91, SC-92, SC-93, SC-94, SC-96 |
| Fixes | SC-35, SC-66, SC-67, SC-68, SC-83, SC-88, SC-91, SC-92, SC-93, SC-94, SC-96 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-02 — Adversary-in-the-middle phishing to business email compromise](../../case-studies/README.md#cs-02)
- [CS-07 — Mass account takeover and mule cash-out](../../case-studies/README.md#cs-07)

## Framework mapping

**NICE Framework work roles**

No NICE work role describes this domain directly; it is evidenced through the CSF categories and job roles below.

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| DE.AE | Adverse Event Analysis |
| DE.CM | Continuous Monitoring |
| PR.AA | Identity Management, Authentication, and Access Control |

**Job roles evidenced**

Fraud / Payment Security Analyst

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
