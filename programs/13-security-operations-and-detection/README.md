# 13 — Security Operations and Detection Engineering

| Field | Value |
|---|---|
| Phase | 4 |
| Status | Planned |

## Purpose

Detect, triage and contain attacks against Orvessa quickly, with detections managed as tested code.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Group SOC coverage of endpoints, identity, network and CDE |
| Zone B — Sendera Microlend | Onboarding Sendera into central monitoring |
| Zone C — OrvessaPay | Cloud, Kubernetes and application telemetry |

## Deliverables

- Log source onboarding standard and ingestion pipeline
- Elastic Security SIEM deployment
- Elastic Defend EDR policy management
- Detection-as-code repository with Sigma and native rules tested in CI
- Detection coverage map against MITRE ATT&CK
- Triage runbooks and alert severity model
- SOAR enrichment and containment playbooks
- Threat hunting program
- SOC metrics: time to detect, time to respond, true positive rate
- Security data analysis notebooks

## NICE Framework work roles

| ID | Work role |
|---|---|
| PD-WRL-001 | Defensive Cybersecurity |
| IO-WRL-001 | Data Analysis |

## NIST CSF 2.0 categories

| ID | Category |
|---|---|
| DE.CM | Continuous Monitoring |
| DE.AE | Adverse Event Analysis |
| RS.AN | Incident Analysis |

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
