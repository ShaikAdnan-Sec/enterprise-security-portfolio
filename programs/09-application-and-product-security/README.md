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

**Baseline**

- CI pipeline with SAST (Semgrep, CodeQL), SCA (OSV-Scanner, Trivy), secrets, IaC and container scanning
- Secure SDLC standard with security gates

**Advanced**

- Threat models for OrvessaPay services as code
- DAST and API testing against the OWASP API Security Top 10
- SBOM generation, SLSA provenance and artifact signing with Sigstore Cosign
- CI/CD hardening: OIDC federation instead of stored keys, pinned actions, least-privilege workflow tokens
- Security code review findings
- Vulnerability disclosure policy and bug bounty triage process

**Leadership**

- Application security posture metrics per team and developer training track

## Tools

Semgrep CE, CodeQL, OSV-Scanner, Trivy, Gitleaks, TruffleHog, ZAP, Burp Suite Community, Syft, Grype, Cosign, SLSA GitHub generator, OpenSSF Scorecard, StepSecurity Harden-Runner, DefectDojo

## Automation

- Every pull request scanned, with findings deduplicated in DefectDojo
- Release pipeline signs images and publishes SBOM and provenance

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-29, SC-34, SC-35, SC-55, SC-59, SC-60, SC-61, SC-63 |
| Fixes | SC-29, SC-34, SC-35, SC-55, SC-59, SC-60, SC-61, SC-63, SC-66 |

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

**Job roles evidenced**

Penetration Tester, Cloud Security Engineer, DevSecOps / Application Security Engineer, Product Security Engineer, Mobile Security Engineer, AI Security Engineer

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
