# 10 — Data Security and Cryptography

| Field | Value |
|---|---|
| Phase | 11 |
| Status | Planned |
| CISSP domains | 2. Asset Security, 3. Security Architecture and Engineering |

## Purpose

Know where Orvessa's sensitive data is, control who can reach it, and protect it with sound cryptography.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | File shares, databases, PKI, email and card data |
| Zone B — Sendera Microlend | Borrower data on Sendera file servers and the NAS |
| Zone C — OrvessaPay | RDS, S3 and data pipelines for OrvessaPay |
| Zone D — Orvessa Europe | Azure SQL, Storage and Key Vault for Orvessa Europe |

## Deliverables

Progress: 0 of 8 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Data classification scheme and labelling | Planned | — |
| Encryption and key management standard | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| DLP policies for email, endpoint and cloud storage, including card number detection | Planned | — |
| Data security posture review of cloud data stores with Amazon Macie | Planned | — |
| Internal PKI design and certificate lifecycle management | Planned | — |
| Database security: access, auditing and encryption | Planned | — |
| TLS configuration standard verified with testssl.sh | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Cryptographic inventory as a CycloneDX CBOM, post-quantum migration plan (FIPS 203, 204, 205) and hybrid ML-KEM TLS tested on an external endpoint | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- Card data found only inside the CDE in a repeat discovery scan
- Every certificate inventoried with expiry alerting
- CBOM covers every crown-jewel system

## Tools

Microsoft Purview within licensed features, Amazon Macie, AWS KMS, Azure Key Vault, Certipy, testssl.sh, CycloneDX CBOM, Open Quantum Safe

## Automation

- Certificate expiry and weak-crypto scanning with results in metrics

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-13, SC-40, SC-41, SC-42, SC-77, SC-90, SC-91, SC-97 |
| Fixes | SC-04, SC-13, SC-31, SC-37, SC-40, SC-41, SC-42, SC-77, SC-79, SC-90, SC-91, SC-97 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-08 — Insider theft of card data](../../case-studies/README.md#cs-08)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| OG-WRL-001 | Communications Security (COMSEC) Management | Partial |
| IO-WRL-002 | Database Administration | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| PR.DS | Data Security |
| ID.AM | Asset Management |

**Related security roles**

Data Security Engineer, Privacy Analyst

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
