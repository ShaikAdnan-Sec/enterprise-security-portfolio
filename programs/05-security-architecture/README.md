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

Progress: 0 of 7 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Network segmentation design for Group, Sendera, OrvessaPay, Orvessa Europe and the CDE | Planned | — |
| Security requirements catalogue for new systems | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Enterprise security reference architecture as C4 diagrams in code | Planned | — |
| Architecture decision records | Planned | — |
| Security design reviews and threat models for new projects | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Zero trust target architecture and migration plan | Planned | — |
| Emerging technology evaluations | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- Every crown jewel has a current C4 diagram and threat model
- At least ten architecture decision records for major decisions
- Zero trust migration plan with dated milestones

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

**Related security roles**

Security Engineer (Infrastructure), Network Security Engineer, Cloud Security Engineer, Security Architect

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
