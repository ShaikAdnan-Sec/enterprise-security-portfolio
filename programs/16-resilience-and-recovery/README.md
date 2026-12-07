# 16 — Resilience and Recovery

| Field | Value |
|---|---|
| Phase | 12 |
| Status | Planned |

## Purpose

Keep Orvessa's critical services running through disruption and recover them within agreed times.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Payment switch, Active Directory and data centre recovery |
| Zone B — Sendera Microlend | Sendera backup redesign |
| Zone C — OrvessaPay | Multi-AZ resilience and recovery for OrvessaPay |

## Deliverables

- Business impact analysis for crown-jewel services
- Business continuity and disaster recovery plans with RTO and RPO
- Immutable and isolated backup design
- Restore tests with recorded results
- Ransomware recovery runbook including AD forest recovery
- Failover and dependency-outage testing
- Recovery communications plan

## NICE Framework work roles

| ID | Work role |
|---|---|
| PD-WRL-004 | Infrastructure Support |
| PD-WRL-003 | Incident Response |

## NIST CSF 2.0 categories

| ID | Category |
|---|---|
| RC.RP | Incident Recovery Plan Execution |
| RC.CO | Incident Recovery Communication |
| PR.IR | Technology Infrastructure Resilience |
| PR.DS | Data Security |

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
