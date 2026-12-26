# 08 — Cloud and SaaS Security

| Field | Value |
|---|---|
| Phase | 8 |
| Status | Planned |
| CISSP domains | 3. Security Architecture and Engineering |

## Purpose

Secure Orvessa's AWS, Azure and SaaS estates through guardrails, posture management and least privilege.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Microsoft 365 and Entra ID tenant hardening; SaaS posture of GitHub and other business SaaS |
| Zone B — Sendera Microlend | Discovery and governance of SaaS used by Sendera staff |
| Zone C — OrvessaPay | AWS Organization, EKS, data stores and serverless for OrvessaPay |
| Zone D — Orvessa Europe | Azure landing zone, Defender for Cloud and Azure Policy for Orvessa Europe |

## Deliverables

Progress: 0 of 11 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Cloud security posture management with Prowler against the CIS AWS and Azure benchmarks | Planned | — |
| Cloud logging into the SIEM: CloudTrail, VPC flow logs, GuardDuty, Azure activity and Entra logs | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Multi-account AWS landing zone with service control policies | Planned | — |
| Azure landing zone with Azure Policy and Defender for Cloud | Planned | — |
| IAM least privilege and removal of privilege-escalation paths | Planned | — |
| Policy-as-code for Terraform with Checkov and OPA Conftest | Planned | — |
| Kubernetes security with Pod Security Standards, network policies, Kyverno admission control and Falco runtime detection | Planned | — |
| SaaS security posture: OAuth app governance, Microsoft 365 baselines, GitHub organisation hardening | Planned | — |
| Cloud incident response runbooks for AWS and Azure | Planned | — |
| WAF, bot management and DDoS protection with AWS WAF and Shield | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Multi-cloud security standard and guardrail strategy | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- No critical Prowler findings in production AWS accounts or the Azure subscription
- Every Terraform change gated by policy-as-code
- All cloud control-plane logs in the SIEM

## Tools

Prowler, Steampipe, PMapper, IAM Access Analyzer, GuardDuty, Security Hub, Checkov, OPA Conftest, kube-bench, Kyverno, Falco, Trivy Operator, Microsoft Defender for Cloud, Azure Policy, ScubaGear, Maester, AWS WAF, AWS Shield

## Automation

- Policy-as-code gates in Terraform pipelines
- Scheduled posture scans with findings routed to tickets and metrics

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-30, SC-31, SC-32, SC-33, SC-37, SC-52, SC-60, SC-62, SC-72, SC-73, SC-74, SC-84, SC-98 |
| Fixes | SC-11, SC-29, SC-30, SC-31, SC-32, SC-33, SC-37, SC-52, SC-53, SC-62, SC-72, SC-73, SC-74, SC-84 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-03 — Leaked CI secret to cloud data breach](../../case-studies/README.md#cs-03)
- [CS-06 — Major ICT incident at Orvessa Europe](../../case-studies/README.md#cs-06)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| IO-WRL-006 | Systems Security Analysis | Direct |
| DD-WRL-001 | Cybersecurity Architecture | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| PR.PS | Platform Security |
| PR.AA | Identity Management, Authentication, and Access Control |
| PR.IR | Technology Infrastructure Resilience |
| DE.CM | Continuous Monitoring |

**Related security roles**

Cloud Security Engineer, DevSecOps / Application Security Engineer, Security Architect

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
