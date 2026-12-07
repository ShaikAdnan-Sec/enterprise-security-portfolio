# 10 — Data Security and Cryptography

| Field | Value |
|---|---|
| Phase | 11 |
| Status | Planned |

## Purpose

Know where Orvessa's sensitive data is, control who can reach it, and protect it with sound cryptography.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | File shares, databases, PKI and email |
| Zone B — Sendera Microlend | Borrower data on Sendera file servers and the NAS |
| Zone C — OrvessaPay | RDS, S3 and data pipelines for OrvessaPay |

## Deliverables

- Data classification scheme and labelling
- DLP policies for email, endpoint and cloud storage
- Data security posture review of cloud data stores
- Encryption and key management standard
- Internal PKI design and certificate lifecycle management
- Cryptographic inventory and post-quantum migration plan (FIPS 203, 204, 205)
- Database security: access, auditing and encryption

## NICE Framework work roles

| ID | Work role |
|---|---|
| OG-WRL-001 | Communications Security (COMSEC) Management |
| IO-WRL-002 | Database Administration |

## NIST CSF 2.0 categories

| ID | Category |
|---|---|
| PR.DS | Data Security |
| ID.AM | Asset Management |

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
