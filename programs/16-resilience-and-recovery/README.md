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

**Baseline**

- Business impact analysis for crown-jewel services
- Immutable and isolated backup design with AWS Backup Vault Lock and Azure immutable vaults

**Advanced**

- Business continuity and disaster recovery plans with RTO and RPO
- Restore tests with recorded results
- Ransomware recovery runbook including AD forest recovery
- Failover and dependency-outage testing with AWS Fault Injection Service

**Leadership**

- Resilience testing programme meeting DORA requirements and recovery communications plan

## Tools

AWS Backup, Azure Backup, restic, AWS Fault Injection Service

## Automation

- Scheduled restore tests that rebuild a service from backup and record time to recover

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-18, SC-28, SC-50 |
| Fixes | SC-18, SC-28, SC-50 |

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

**Job roles evidenced**

Business Continuity / Resilience Manager

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
