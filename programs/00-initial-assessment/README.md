# 00 — Initial Security Assessment (First 90 Days)

| Field | Value |
|---|---|
| Phase | 2 |
| Status | Planned |
| CISSP domains | 1. Security and Risk Management, 6. Security Assessment and Testing |

## Purpose

Establish an independent, evidence-based picture of Orvessa's security posture across all four zones and produce the roadmap every other program executes.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Full assessment of corporate, payments and data centre estate |
| Zone B — Sendera Microlend | Pre-integration assessment of Sendera Microlend |
| Zone C — OrvessaPay | Cloud, pipeline, application and mobile posture of OrvessaPay |
| Zone D — Orvessa Europe | Azure and DORA readiness of Orvessa Europe |

## Deliverables

**Baseline**

- Business context, crown-jewel analysis and stakeholder map
- External attack surface inventory produced by an automated discovery pipeline
- Internal asset and network discovery reconciled against IT's records

**Advanced**

- Active Directory and Entra ID attack-path analysis
- AWS and Azure posture and IAM privilege-escalation review
- Microsoft 365 configuration review against CISA SCuBA baselines
- Telemetry and detection coverage map against MITRE ATT&CK
- Threat profile for financial services in Southeast Asia and the EU

**Leadership**

- NIST CSF 2.0 current profile and CIS Controls v8.1 scoring
- Findings register, initial risk register and 18-month roadmap
- Board briefing
- Blind-seed reveal: findings reconciled against the sealed scenario seed, with discovery rate and analysis of misses

## Tools

subfinder, amass, httpx, naabu, nuclei, Nmap, runZero Community, BloodHound CE with SharpHound and AzureHound, PingCastle, Maester, ScubaGear, Prowler, Steampipe, Cartography, DeTT&CT

## Automation

- Discovery pipeline that reruns external, internal, identity and cloud discovery on a schedule and diffs results
- Findings and evidence exported to the findings register as structured data

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-01, SC-02, SC-03, SC-04, SC-05, SC-06, SC-07, SC-08, SC-09, SC-10, SC-11, SC-12, SC-13, SC-14, SC-15, SC-16, SC-17, SC-18, SC-19, SC-20, SC-21, SC-22, SC-23, SC-24, SC-25, SC-26, SC-27, SC-28, SC-29, SC-30, SC-31, SC-32, SC-37, SC-38, SC-39, SC-48, SC-49, SC-50, SC-51, SC-52, SC-53, SC-54, SC-56, SC-57, SC-58, SC-72, SC-73, SC-74, SC-75, SC-76, SC-78 |
| Fixes | — |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| OG-WRL-012 | Security Control Assessment | Direct |
| IO-WRL-006 | Systems Security Analysis | Direct |
| PD-WRL-006 | Threat Analysis | Direct |
| PD-WRL-007 | Vulnerability Analysis | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| GV.OC | Organizational Context |
| ID.AM | Asset Management |
| ID.RA | Risk Assessment |
| DE.CM | Continuous Monitoring |

**Job roles evidenced**

IT Auditor, Security Consultant, Security Manager / CISO track

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
