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

**Baseline**

- Data classification scheme and labelling
- Encryption and key management standard

**Advanced**

- DLP policies for email, endpoint and cloud storage, including card number detection
- Data security posture review of cloud data stores with Amazon Macie
- Internal PKI design and certificate lifecycle management
- Database security: access, auditing and encryption
- TLS configuration standard verified with testssl.sh

**Leadership**

- Cryptographic inventory as a CycloneDX CBOM and post-quantum migration plan (FIPS 203, 204, 205)

## Tools

Microsoft Purview within licensed features, Amazon Macie, AWS KMS, Azure Key Vault, Certipy, testssl.sh, CycloneDX CBOM, Open Quantum Safe

## Automation

- Certificate expiry and weak-crypto scanning with results in metrics

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-13, SC-40, SC-41, SC-42, SC-77 |
| Fixes | SC-04, SC-13, SC-31, SC-37, SC-40, SC-41, SC-42, SC-77, SC-79 |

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

**Job roles evidenced**

Data Security Engineer, Privacy Analyst

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
