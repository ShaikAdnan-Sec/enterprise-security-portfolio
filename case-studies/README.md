# Case Studies

End-to-end stories that cross programs: the attack, how it was detected, the response and forensics, the root cause, the regulatory notifications, the control improvements, and the board-level summary. Each case study is run in the lab and every step links to evidence.

| ID | Case study | Phase | Status |
|---|---|---|---|
| [CS-01](#cs-01) | Ransomware through the acquisition | 5 | Planned |
| [CS-02](#cs-02) | Adversary-in-the-middle phishing to business email compromise | 6 | Planned |
| [CS-03](#cs-03) | Leaked CI secret to cloud data breach | 8 | Planned |
| [CS-04](#cs-04) | Prompt injection against the support assistant | 9 | Planned |
| [CS-05](#cs-05) | Vendor compromise through the jump host into the CDE | 7 | Planned |
| [CS-06](#cs-06) | Major ICT incident at Orvessa Europe | 10 | Planned |
| [CS-07](#cs-07) | Mass account takeover and mule cash-out | 14 | Planned |
| [CS-08](#cs-08) | Insider theft of card data | 14 | Planned |

## CS-01

**Ransomware through the acquisition**

An intruder exploits Sendera's remote access gateway, harvests credentials, crosses the forest trust into the Group, destroys backups and encrypts file servers.

| Field | Value |
|---|---|
| Zones | B → A |
| Seeded conditions | SC-26, SC-80, SC-24, SC-23, SC-22, SC-18, SC-28 |
| Programs | [12 — Offensive Security](../programs/12-offensive-security/README.md)<br>[13 — Security Operations and Detection Engineering](../programs/13-security-operations-and-detection/README.md)<br>[15 — Incident Response and Forensics](../programs/15-incident-response-and-forensics/README.md)<br>[23 — Malware Analysis and Reverse Engineering](../programs/23-malware-analysis-and-reverse-engineering/README.md)<br>[16 — Resilience and Recovery](../programs/16-resilience-and-recovery/README.md)<br>[02 — Governance, Risk and Compliance](../programs/02-governance-risk-compliance/README.md)<br>[01 — Security Leadership and Strategy](../programs/01-security-leadership-and-strategy/README.md) |
| Obligations | BNM RMiT, Act 854 (NACSA), PDPA |

## CS-02

**Adversary-in-the-middle phishing to business email compromise**

A finance user's session token is stolen through an AiTM phishing page; the attacker adds an OAuth app for persistence and changes a vendor's bank details.

| Field | Value |
|---|---|
| Zones | A |
| Seeded conditions | SC-08, SC-11, SC-52, SC-43, SC-83 |
| Programs | [12 — Offensive Security](../programs/12-offensive-security/README.md)<br>[13 — Security Operations and Detection Engineering](../programs/13-security-operations-and-detection/README.md)<br>[15 — Incident Response and Forensics](../programs/15-incident-response-and-forensics/README.md)<br>[06 — Identity and Access Management](../programs/06-identity-and-access-management/README.md)<br>[21 — Fraud and Payment Security](../programs/21-fraud-and-payment-security/README.md)<br>[20 — Security Awareness and Workforce](../programs/20-security-awareness-and-workforce/README.md) |
| Obligations | BNM RMiT, PDPA |

## CS-03

**Leaked CI secret to cloud data breach**

A key in repository history leads to privilege escalation through Lambda and theft of KYC documents from S3.

| Field | Value |
|---|---|
| Zones | C |
| Seeded conditions | SC-29, SC-60, SC-30, SC-31 |
| Programs | [09 — Application and Product Security](../programs/09-application-and-product-security/README.md)<br>[08 — Cloud and SaaS Security](../programs/08-cloud-and-saas-security/README.md)<br>[13 — Security Operations and Detection Engineering](../programs/13-security-operations-and-detection/README.md)<br>[15 — Incident Response and Forensics](../programs/15-incident-response-and-forensics/README.md)<br>[04 — Privacy and Data Protection](../programs/04-privacy-and-data-protection/README.md) |
| Obligations | BNM e-money, PDPA |

## CS-04

**Prompt injection against the support assistant**

A crafted customer message makes the assistant reveal another customer's data and issue an unauthorised refund.

| Field | Value |
|---|---|
| Zones | C |
| Seeded conditions | SC-36, SC-69, SC-70 |
| Programs | [19 — AI Security](../programs/19-ai-security/README.md)<br>[13 — Security Operations and Detection Engineering](../programs/13-security-operations-and-detection/README.md)<br>[15 — Incident Response and Forensics](../programs/15-incident-response-and-forensics/README.md)<br>[04 — Privacy and Data Protection](../programs/04-privacy-and-data-protection/README.md) |
| Obligations | PDPA |

## CS-05

**Vendor compromise through the jump host into the CDE**

A compromised terminal vendor account reaches the cardholder data environment through the shared jump host.

| Field | Value |
|---|---|
| Zones | A |
| Seeded conditions | SC-15, SC-14, SC-39, SC-45 |
| Programs | [03 — Third-Party and Supply Chain Risk](../programs/03-third-party-and-supply-chain-risk/README.md)<br>[12 — Offensive Security](../programs/12-offensive-security/README.md)<br>[13 — Security Operations and Detection Engineering](../programs/13-security-operations-and-detection/README.md)<br>[15 — Incident Response and Forensics](../programs/15-incident-response-and-forensics/README.md)<br>[02 — Governance, Risk and Compliance](../programs/02-governance-risk-compliance/README.md) |
| Obligations | PCI DSS v4.0.1, BNM RMiT, Act 854 (NACSA) |

## CS-06

**Major ICT incident at Orvessa Europe**

A contractor guest account with Owner rights is abused to disrupt settlement; the incident is classified and reported under DORA.

| Field | Value |
|---|---|
| Zones | D |
| Seeded conditions | SC-73, SC-75, SC-72 |
| Programs | [08 — Cloud and SaaS Security](../programs/08-cloud-and-saas-security/README.md)<br>[13 — Security Operations and Detection Engineering](../programs/13-security-operations-and-detection/README.md)<br>[15 — Incident Response and Forensics](../programs/15-incident-response-and-forensics/README.md)<br>[02 — Governance, Risk and Compliance](../programs/02-governance-risk-compliance/README.md)<br>[03 — Third-Party and Supply Chain Risk](../programs/03-third-party-and-supply-chain-risk/README.md) |
| Obligations | DORA, GDPR |

## CS-07

**Mass account takeover and mule cash-out**

Credential stuffing and SIM swaps take over OrvessaPay wallets, and the funds move through a mule network.

| Field | Value |
|---|---|
| Zones | C |
| Seeded conditions | SC-35, SC-67, SC-68, SC-64 |
| Programs | [21 — Fraud and Payment Security](../programs/21-fraud-and-payment-security/README.md)<br>[06 — Identity and Access Management](../programs/06-identity-and-access-management/README.md)<br>[13 — Security Operations and Detection Engineering](../programs/13-security-operations-and-detection/README.md)<br>[22 — Mobile Application Security](../programs/22-mobile-security/README.md)<br>[15 — Incident Response and Forensics](../programs/15-incident-response-and-forensics/README.md) |
| Obligations | BNM e-money, PDPA |

## CS-08

**Insider theft of card data**

A departing employee collects card data from email and file shares and uploads it to personal cloud storage.

| Field | Value |
|---|---|
| Zones | A |
| Seeded conditions | SC-44, SC-42, SC-13 |
| Programs | [17 — Insider Risk](../programs/17-insider-risk/README.md)<br>[10 — Data Security and Cryptography](../programs/10-data-security-and-cryptography/README.md)<br>[15 — Incident Response and Forensics](../programs/15-incident-response-and-forensics/README.md)<br>[02 — Governance, Risk and Compliance](../programs/02-governance-risk-compliance/README.md) |
| Obligations | PCI DSS v4.0.1, PDPA |
