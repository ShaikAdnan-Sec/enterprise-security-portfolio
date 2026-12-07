# 09 — Application and Product Security

| Field | Value |
|---|---|
| Phase | 8 |
| Status | Planned |

## Purpose

Make secure software the default output of Orvessa's engineering teams.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Internal applications and the payment switch |
| Zone B — Sendera Microlend | Sendera's vendor-supplied loan management system |
| Zone C — OrvessaPay | OrvessaPay services, mobile API and merchant API |

## Deliverables

- Secure SDLC standard with security gates
- Threat models for OrvessaPay services using data flow diagrams and STRIDE
- CI pipeline with SAST (Semgrep), SCA (OSV-Scanner, Trivy), secrets, IaC and container scanning
- DAST and API testing against the OWASP API Security Top 10
- SBOM generation, SLSA provenance and artifact signing with Sigstore
- Security code review findings
- Vulnerability disclosure policy and bug bounty triage process
- Developer security training track

## NICE Framework work roles

| ID | Work role |
|---|---|
| DD-WRL-003 | Secure Software Development |
| DD-WRL-005 | Software Security Assessment |
| DD-WRL-007 | Systems Testing and Evaluation |

## NIST CSF 2.0 categories

| ID | Category |
|---|---|
| PR.PS | Platform Security |
| ID.RA | Risk Assessment |
| GV.SC | Cybersecurity Supply Chain Risk Management |

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
