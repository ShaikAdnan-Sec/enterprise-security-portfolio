# Enterprise Security Portfolio — Orvessa Financial Group

A complete enterprise security program, built and run end to end on a fictional financial services group.

**Author:** Shaik Adnan

## What this is

Orvessa Financial Group is a payments, e-wallet and lending company with ~3,400 staff in Malaysia, Singapore and the Netherlands, a recently acquired low-maturity subsidiary, and a cloud-native consumer app. It is fully fictional and fully built: real infrastructure defined as code, real attacks, real detections, real incidents, and the documentation a security function produces around all of it.

The portfolio covers every work role in the [NICE Framework](https://www.nist.gov/itl/applied-cybersecurity/nice/nice-framework-resource-center), organised as the security programs a large company actually runs, and mapped to NIST CSF 2.0 and MITRE ATT&CK.

## The company

| Document | Contents |
|---|---|
| [Company profile](company/company-profile.md) | Business lines, crown jewels, regulators, risk appetite, organisation, threat profile |
| [IT environment](company/it-environment.md) | The environment as IT describes it, across three maturity zones |

| Zone | Environment | Maturity |
|---|---|---|
| A | Orvessa Group corporate, payments and data centre | Mature on paper, gaps in practice |
| B | Sendera Microlend, acquired 2026 | Minimal controls |
| C | OrvessaPay, cloud-native consumer platform | Modern and fast-moving |

## Programs

| # | Program | Phase | Status |
|---|---|---|---|
| [00](programs/00-initial-assessment/) | Initial Security Assessment (First 90 Days) | 2 | Planned |
| [01](programs/01-security-leadership-and-strategy/) | Security Leadership and Strategy | 15 (continuous from 2) | Planned |
| [02](programs/02-governance-risk-compliance/) | Governance, Risk and Compliance | 10 (foundations from 2) | Planned |
| [03](programs/03-third-party-and-supply-chain-risk/) | Third-Party and Supply Chain Risk | 10 | Planned |
| [04](programs/04-privacy-and-data-protection/) | Privacy and Data Protection | 10 | Planned |
| [05](programs/05-security-architecture/) | Security Architecture | 5 (continuous) | Planned |
| [06](programs/06-identity-and-access-management/) | Identity and Access Management | 5 | Planned |
| [07](programs/07-infrastructure-and-endpoint-security/) | Infrastructure and Endpoint Security | 3 | Planned |
| [08](programs/08-cloud-security/) | Cloud Security | 8 | Planned |
| [09](programs/09-application-and-product-security/) | Application and Product Security | 8 | Planned |
| [10](programs/10-data-security-and-cryptography/) | Data Security and Cryptography | 11 | Planned |
| [11](programs/11-exposure-and-vulnerability-management/) | Exposure and Vulnerability Management | 3 (continuous) | Planned |
| [12](programs/12-offensive-security/) | Offensive Security | 6 | Planned |
| [13](programs/13-security-operations-and-detection/) | Security Operations and Detection Engineering | 4 | Planned |
| [14](programs/14-threat-intelligence/) | Threat Intelligence | 13 | Planned |
| [15](programs/15-incident-response-and-forensics/) | Incident Response and Forensics | 7 | Planned |
| [16](programs/16-resilience-and-recovery/) | Resilience and Recovery | 12 | Planned |
| [17](programs/17-insider-risk/) | Insider Risk | 14 | Planned |
| [18](programs/18-ot-and-iot-security/) | OT and IoT Security | 14 | Planned |
| [19](programs/19-ai-security/) | AI Security | 9 | Planned |
| [20](programs/20-security-awareness-and-workforce/) | Security Awareness and Workforce | 14 | Planned |

## NICE Framework coverage

All 42 NICE Framework work roles, each with the program that provides its primary evidence. Many roles are demonstrated in several programs; each program charter lists every role it covers.

**Oversight and Governance (OG)**

| ID | Work role | Primary evidence | Status |
|---|---|---|---|
| OG-WRL-001 | Communications Security (COMSEC) Management | [10 — Data Security and Cryptography](programs/10-data-security-and-cryptography/) | Planned |
| OG-WRL-002 | Cybersecurity Policy and Planning | [02 — Governance, Risk and Compliance](programs/02-governance-risk-compliance/) | Planned |
| OG-WRL-003 | Cybersecurity Workforce Management | [20 — Security Awareness and Workforce](programs/20-security-awareness-and-workforce/) | Planned |
| OG-WRL-004 | Cybersecurity Curriculum Development | [20 — Security Awareness and Workforce](programs/20-security-awareness-and-workforce/) | Planned |
| OG-WRL-005 | Cybersecurity Instruction | [20 — Security Awareness and Workforce](programs/20-security-awareness-and-workforce/) | Planned |
| OG-WRL-006 | Cybersecurity Legal Advice | [04 — Privacy and Data Protection](programs/04-privacy-and-data-protection/) | Planned |
| OG-WRL-007 | Executive Cybersecurity Leadership | [01 — Security Leadership and Strategy](programs/01-security-leadership-and-strategy/) | Planned |
| OG-WRL-008 | Privacy Compliance | [04 — Privacy and Data Protection](programs/04-privacy-and-data-protection/) | Planned |
| OG-WRL-009 | Product Support Management | [01 — Security Leadership and Strategy](programs/01-security-leadership-and-strategy/) | Planned |
| OG-WRL-010 | Program Management | [01 — Security Leadership and Strategy](programs/01-security-leadership-and-strategy/) | Planned |
| OG-WRL-011 | Secure Project Management | [01 — Security Leadership and Strategy](programs/01-security-leadership-and-strategy/) | Planned |
| OG-WRL-012 | Security Control Assessment | [02 — Governance, Risk and Compliance](programs/02-governance-risk-compliance/) | Planned |
| OG-WRL-013 | Systems Authorization | [02 — Governance, Risk and Compliance](programs/02-governance-risk-compliance/) | Planned |
| OG-WRL-014 | Systems Security Management | [02 — Governance, Risk and Compliance](programs/02-governance-risk-compliance/) | Planned |
| OG-WRL-015 | Technology Portfolio Management | [01 — Security Leadership and Strategy](programs/01-security-leadership-and-strategy/) | Planned |
| OG-WRL-016 | Technology Program Auditing | [02 — Governance, Risk and Compliance](programs/02-governance-risk-compliance/) | Planned |
| OG-WRL-017 | Cybersecurity Supply Chain Risk Management | [03 — Third-Party and Supply Chain Risk](programs/03-third-party-and-supply-chain-risk/) | Planned |

**Design and Development (DD)**

| ID | Work role | Primary evidence | Status |
|---|---|---|---|
| DD-WRL-001 | Cybersecurity Architecture | [05 — Security Architecture](programs/05-security-architecture/) | Planned |
| DD-WRL-002 | Enterprise Architecture | [05 — Security Architecture](programs/05-security-architecture/) | Planned |
| DD-WRL-003 | Secure Software Development | [09 — Application and Product Security](programs/09-application-and-product-security/) | Planned |
| DD-WRL-004 | Secure Systems Development | [05 — Security Architecture](programs/05-security-architecture/) | Planned |
| DD-WRL-005 | Software Security Assessment | [09 — Application and Product Security](programs/09-application-and-product-security/) | Planned |
| DD-WRL-006 | Systems Requirements Planning | [05 — Security Architecture](programs/05-security-architecture/) | Planned |
| DD-WRL-007 | Systems Testing and Evaluation | [09 — Application and Product Security](programs/09-application-and-product-security/) | Planned |
| DD-WRL-008 | Technology Research and Development | [19 — AI Security](programs/19-ai-security/) | Planned |
| DD-WRL-009 | Operational Technology (OT) Cybersecurity Engineering | [18 — OT and IoT Security](programs/18-ot-and-iot-security/) | Planned |

**Implementation and Operation (IO)**

| ID | Work role | Primary evidence | Status |
|---|---|---|---|
| IO-WRL-001 | Data Analysis | [13 — Security Operations and Detection Engineering](programs/13-security-operations-and-detection/) | Planned |
| IO-WRL-002 | Database Administration | [10 — Data Security and Cryptography](programs/10-data-security-and-cryptography/) | Planned |
| IO-WRL-003 | Knowledge Management | [01 — Security Leadership and Strategy](programs/01-security-leadership-and-strategy/) | Planned |
| IO-WRL-004 | Network Operations | [07 — Infrastructure and Endpoint Security](programs/07-infrastructure-and-endpoint-security/) | Planned |
| IO-WRL-005 | Systems Administration | [07 — Infrastructure and Endpoint Security](programs/07-infrastructure-and-endpoint-security/) | Planned |
| IO-WRL-006 | Systems Security Analysis | [11 — Exposure and Vulnerability Management](programs/11-exposure-and-vulnerability-management/) | Planned |
| IO-WRL-007 | Technical Support | [06 — Identity and Access Management](programs/06-identity-and-access-management/) | Planned |

**Protection and Defense (PD)**

| ID | Work role | Primary evidence | Status |
|---|---|---|---|
| PD-WRL-001 | Defensive Cybersecurity | [13 — Security Operations and Detection Engineering](programs/13-security-operations-and-detection/) | Planned |
| PD-WRL-002 | Digital Forensics | [15 — Incident Response and Forensics](programs/15-incident-response-and-forensics/) | Planned |
| PD-WRL-003 | Incident Response | [15 — Incident Response and Forensics](programs/15-incident-response-and-forensics/) | Planned |
| PD-WRL-004 | Infrastructure Support | [07 — Infrastructure and Endpoint Security](programs/07-infrastructure-and-endpoint-security/) | Planned |
| PD-WRL-005 | Insider Threat Analysis | [17 — Insider Risk](programs/17-insider-risk/) | Planned |
| PD-WRL-006 | Threat Analysis | [14 — Threat Intelligence](programs/14-threat-intelligence/) | Planned |
| PD-WRL-007 | Vulnerability Analysis | [12 — Offensive Security](programs/12-offensive-security/) | Planned |

**Investigation (IN)**

| ID | Work role | Primary evidence | Status |
|---|---|---|---|
| IN-WRL-001 | Cybercrime Investigation | [15 — Incident Response and Forensics](programs/15-incident-response-and-forensics/) | Planned |
| IN-WRL-002 | Digital Evidence Analysis | [15 — Incident Response and Forensics](programs/15-incident-response-and-forensics/) | Planned |

## How the work is organised

| Document | Contents |
|---|---|
| [Roadmap](ROADMAP.md) | Phases, order of work and exit criteria |
| [Documentation standard](docs/documentation-standard.md) | Folder layout, identifiers, framework mapping, ratings, evidence rules |
| [Lab architecture](lab/architecture.md) | How Orvessa is built across a laptop and AWS, with cost controls |
| [Scenario design](lab/scenario-design.md) | Conditions seeded into the environment and the programs that find and fix them |

## Status

Phase 0 (Foundation) is complete. Phase 1 (Build the company) is next.
