# 16 — Resilience and Recovery

| Field | Value |
|---|---|
| Phase | 12 |
| Status | Planned |
| CISSP domains | 7. Security Operations |

## Purpose

Keep Orvessa's critical services running through disruption and recover them within agreed times.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Payment switch, Active Directory and data centre recovery |
| Zone B — Sendera Microlend | Sendera backup redesign |
| Zone C — OrvessaPay | Multi-AZ resilience and recovery for OrvessaPay |
| Zone D — Orvessa Europe | DORA digital operational resilience testing for Orvessa Europe |

## Deliverables

Progress: 0 of 7 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Business impact analysis for crown-jewel services | Planned | — |
| Immutable and isolated backup design with AWS Backup Vault Lock and Azure immutable vaults | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Business continuity and disaster recovery plans with RTO and RPO | Planned | — |
| Restore tests with recorded results | Planned | — |
| Ransomware recovery runbook including AD forest recovery | Planned | — |
| Failover and dependency-outage testing with AWS Fault Injection Service | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Resilience testing programme meeting DORA requirements and recovery communications plan | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- Every crown jewel restored within its RTO in a recorded test
- AD forest recovery completed in a test
- Immutable backups survive a simulated administrator compromise

## Tools

AWS Backup, Azure Backup, restic, AWS Fault Injection Service

## Automation

- Scheduled restore tests that rebuild a service from backup and record time to recover

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-18, SC-28, SC-50 |
| Fixes | SC-18, SC-28, SC-50, SC-93 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-01 — Ransomware through the acquisition](../../case-studies/README.md#cs-01)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| PD-WRL-004 | Infrastructure Support | Direct |
| PD-WRL-003 | Incident Response | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| RC.RP | Incident Recovery Plan Execution |
| RC.CO | Incident Recovery Communication |
| PR.IR | Technology Infrastructure Resilience |
| PR.DS | Data Security |

**Related security roles**

Business Continuity / Resilience Manager

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
