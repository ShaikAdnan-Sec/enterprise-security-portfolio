# 13 — Security Operations and Detection Engineering

| Field | Value |
|---|---|
| Phase | 4 |
| Status | Planned |
| CISSP domains | 7. Security Operations |

## Purpose

Detect, triage and contain attacks against Orvessa quickly, with detections managed as tested code across more than one SIEM.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Group SOC coverage of endpoints, identity, network and CDE |
| Zone B — Sendera Microlend | Onboarding Sendera into central monitoring |
| Zone C — OrvessaPay | Cloud, Kubernetes and application telemetry |
| Zone D — Orvessa Europe | Sentinel workspace for Orvessa Europe and federation with the Group SIEM |

## Deliverables

Progress: 0 of 11 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Log source onboarding standard and ingestion pipeline normalised to OCSF and ECS | Planned | — |
| Elastic Security SIEM and Elastic Defend EDR | Planned | — |
| Triage runbooks and alert severity model | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Detection-as-code repository: Sigma rules converted with pySigma to Elastic, Sentinel KQL and Splunk SPL, tested in CI | Planned | — |
| Detection coverage mapped to MITRE ATT&CK v20 Detection Strategies and Analytics | Planned | — |
| Microsoft Sentinel and Defender XDR for Orvessa Europe and Microsoft 365 | Planned | — |
| SOAR enrichment and containment playbooks | Planned | — |
| Deception with canary tokens and honey accounts | Planned | — |
| Threat hunting program with documented hypotheses | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| SOC metrics: time to detect, time to respond, true positive rate, coverage | Planned | — |
| SIEM federation design across Elastic and Sentinel | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- At least 60 tested detections covering the priority techniques, each passing in Elastic, Sentinel and Splunk
- Detection CI green on every change
- Time to detect measured for every case study
- At least five SOAR playbooks in use

## Tools

Elastic Security, Elastic Defend, Microsoft Sentinel, Microsoft Defender XDR, Splunk, Sigma, pySigma, Atomic Red Team, Zeek, Suricata, Vector, Shuffle, Thinkst Canarytokens, Jupyter, ATT&CK v20 Detection Strategies

## Automation

- Detection CI that replays attack telemetry and fails if a rule stops firing
- SOAR playbooks for enrichment, user disablement and host isolation

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-20, SC-41, SC-53, SC-75, SC-99 |
| Fixes | SC-19, SC-20, SC-27, SC-53, SC-75, SC-80, SC-99 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-01 — Ransomware through the acquisition](../../case-studies/README.md#cs-01)
- [CS-02 — Adversary-in-the-middle phishing to business email compromise](../../case-studies/README.md#cs-02)
- [CS-03 — Leaked CI secret to cloud data breach](../../case-studies/README.md#cs-03)
- [CS-04 — Prompt injection against the support assistant](../../case-studies/README.md#cs-04)
- [CS-05 — Vendor compromise through the jump host into the CDE](../../case-studies/README.md#cs-05)
- [CS-06 — Major ICT incident at Orvessa Europe](../../case-studies/README.md#cs-06)
- [CS-07 — Mass account takeover and mule cash-out](../../case-studies/README.md#cs-07)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| PD-WRL-001 | Defensive Cybersecurity | Direct |
| IO-WRL-001 | Data Analysis | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| DE.CM | Continuous Monitoring |
| DE.AE | Adverse Event Analysis |
| RS.AN | Incident Analysis |

**Related security roles**

SOC Analyst (L1–L3), Detection Engineer, Threat Hunter, Incident Responder / DFIR Analyst, Network Security Engineer, Fraud / Payment Security Analyst, Insider Risk Analyst

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
