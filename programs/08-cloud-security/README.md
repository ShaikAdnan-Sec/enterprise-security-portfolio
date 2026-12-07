# 08 — Cloud Security

| Field | Value |
|---|---|
| Phase | 8 |
| Status | Planned |

## Purpose

Secure Orvessa's AWS and Microsoft cloud estates through guardrails, posture management and least privilege.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Entra ID and Microsoft 365 tenant hardening |
| Zone B — Sendera Microlend | Not applicable until Sendera workloads move to cloud |
| Zone C — OrvessaPay | AWS Organization, EKS, data stores and serverless for OrvessaPay |

## Deliverables

- Multi-account landing zone with service control policies
- Cloud security posture management with Prowler against the CIS AWS Foundations Benchmark
- IAM least privilege and removal of privilege-escalation paths
- Policy-as-code for Terraform with Checkov and OPA
- Kubernetes security: Pod Security Standards, network policies, admission control, Falco runtime detection
- Cloud logging: CloudTrail, VPC flow logs and GuardDuty into the SIEM
- Cloud incident response runbooks

## NICE Framework work roles

| ID | Work role |
|---|---|
| IO-WRL-006 | Systems Security Analysis |
| DD-WRL-001 | Cybersecurity Architecture |

## NIST CSF 2.0 categories

| ID | Category |
|---|---|
| PR.PS | Platform Security |
| PR.AA | Identity Management, Authentication, and Access Control |
| PR.IR | Technology Infrastructure Resilience |
| DE.CM | Continuous Monitoring |

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
