# 09 — Application and Product Security

| Field | Value |
|---|---|
| Phase | 8 |
| Status | Planned |
| CISSP domains | 8. Software Development Security |

## Purpose

Make secure software the default output of Orvessa's engineering teams.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Internal applications and the payment switch |
| Zone B — Sendera Microlend | Sendera's vendor-supplied loan management system |
| Zone C — OrvessaPay | OrvessaPay services, public API and merchant API |
| Zone D — Orvessa Europe | Settlement service on Azure App Service |

## Deliverables

Progress: 0 of 11 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| CI pipeline with SAST (Semgrep, CodeQL), SCA (OSV-Scanner, Trivy), secrets, IaC and container scanning | Planned | — |
| Secure SDLC standard with security gates | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Threat models for OrvessaPay services as code | Planned | — |
| DAST and API testing against the OWASP Top 10:2025, OWASP API Security Top 10 and ASVS 5.0 | Planned | — |
| SBOM generation, SLSA provenance and artifact signing with Sigstore Cosign | Planned | — |
| CI/CD hardening: OIDC federation instead of stored keys, pinned actions, least-privilege workflow tokens | Planned | — |
| Security code review findings | Planned | — |
| Vulnerability disclosure policy and bug bounty triage process | Planned | — |
| Governance of AI coding assistants in the SDLC | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Application security posture metrics per team and developer training track | Planned | — |
| Security champions programme | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- Every pull request scanned before merge
- Release artifacts signed, with verifiable SBOM and provenance
- A planted vulnerable change is blocked by the pipeline

## Tools

Semgrep CE, CodeQL, OSV-Scanner, Trivy, Gitleaks, TruffleHog, ZAP, Burp Suite Community, Syft, Grype, Cosign, SLSA GitHub generator, OpenSSF Scorecard, StepSecurity Harden-Runner, DefectDojo, OWASP ASVS 5.0

## Automation

- Every pull request scanned, with findings deduplicated in DefectDojo
- Release pipeline signs images and publishes SBOM and provenance

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-29, SC-34, SC-35, SC-55, SC-59, SC-60, SC-61, SC-63, SC-87, SC-95, SC-96, SC-98 |
| Fixes | SC-29, SC-34, SC-35, SC-55, SC-59, SC-60, SC-61, SC-63, SC-66, SC-87, SC-92, SC-94, SC-95, SC-96, SC-98 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-03 — Leaked CI secret to cloud data breach](../../case-studies/README.md#cs-03)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| DD-WRL-003 | Secure Software Development | Direct |
| DD-WRL-005 | Software Security Assessment | Direct |
| DD-WRL-007 | Systems Testing and Evaluation | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| PR.PS | Platform Security |
| ID.RA | Risk Assessment |
| GV.SC | Cybersecurity Supply Chain Risk Management |

**Related security roles**

Penetration Tester, Cloud Security Engineer, DevSecOps / Application Security Engineer, Product Security Engineer, Mobile Security Engineer, AI Security Engineer

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
