# 05 — Security Architecture

| Field | Value |
|---|---|
| Phase | 6 (continuous) |
| Status | Planned |
| CISSP domains | 3. Security Architecture and Engineering, 4. Communication and Network Security |

## Purpose

Define how Orvessa's systems should be built so that security is designed in rather than added later.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Zero trust target architecture and segmentation of the data centre and CDE |
| Zone B — Sendera Microlend | Integration architecture for Sendera, including the trust redesign |
| Zone C — OrvessaPay | Reference architecture for OrvessaPay services |
| Zone D — Orvessa Europe | Azure landing zone architecture for Orvessa Europe |

## Deliverables

**Baseline**

- Network segmentation design for Group, Sendera, OrvessaPay, Orvessa Europe and the CDE
- Security requirements catalogue for new systems

**Advanced**

- Enterprise security reference architecture as C4 diagrams in code
- Architecture decision records
- Security design reviews and threat models for new projects

**Leadership**

- Zero trust target architecture and migration plan
- Emerging technology evaluations

## Tools

Structurizr, pytm, OWASP Threat Dragon, adr-tools

## Automation

- Architecture diagrams rendered from code in CI

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | — |
| Fixes | SC-14, SC-22 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| DD-WRL-001 | Cybersecurity Architecture | Direct |
| DD-WRL-002 | Enterprise Architecture | Direct |
| DD-WRL-004 | Secure Systems Development | Direct |
| DD-WRL-006 | Systems Requirements Planning | Direct |
| DD-WRL-008 | Technology Research and Development | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| GV.RM | Risk Management Strategy |
| ID.AM | Asset Management |
| PR.AA | Identity Management, Authentication, and Access Control |
| PR.IR | Technology Infrastructure Resilience |

**Job roles evidenced**

Security Engineer (Infrastructure), Network Security Engineer, Cloud Security Engineer, Security Architect

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
