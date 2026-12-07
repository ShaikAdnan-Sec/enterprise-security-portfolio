# Enterprise Security Portfolio — Orvessa Financial Group

A complete enterprise security function, built and run end to end on a fictional financial services group.

**Author:** Shaik Adnan

## What this is

Orvessa Financial Group is a payments, e-wallet and lending company with ~3,400 staff across Malaysia, Singapore and the Netherlands. It has a mature-on-paper corporate estate, a newly acquired subsidiary with almost no controls, a cloud-native consumer app, and an EU subsidiary on a different cloud. It is fictional, but everything in it is built for real: infrastructure as code, real attacks, real detections, real incidents, and the documentation a security function produces around all of it.

## Start here

| If you want to see | Go to |
|---|---|
| A complete attack, detection and response story | [Case studies](case-studies/README.md) |
| Evidence for a specific job role | [Job role coverage](docs/coverage/job-roles.md) |
| The company and its environment | [Company profile](company/company-profile.md) and [IT environment](company/it-environment.md) |
| How the work is planned | [Roadmap](ROADMAP.md) |

## The company

| Zone | Environment | Maturity |
|---|---|---|
| A | Orvessa Group corporate, payments and data centre | Mature on paper, gaps in practice |
| B | Sendera Microlend, acquired 2026 | Minimal controls |
| C | OrvessaPay on AWS | Modern, cloud-native |
| D | Orvessa Europe B.V. on Azure | Cloud-first, DORA-regulated, Microsoft security stack |

## Programs

Each program has Baseline, Advanced and Leadership deliverables, so every domain is covered from the fundamentals to senior-level work.

| # | Program | Phase | CISSP domains | Status |
|---|---|---|---|---|
| [00](programs/00-initial-assessment/) | Initial Security Assessment (First 90 Days) | 2 | 1, 6 | Planned |
| [01](programs/01-security-leadership-and-strategy/) | Security Leadership and Strategy | 15 (continuous from 2) | 1 | Planned |
| [02](programs/02-governance-risk-compliance/) | Governance, Risk and Compliance | 10 (foundations from 2) | 1, 6 | Planned |
| [03](programs/03-third-party-and-supply-chain-risk/) | Third-Party and Supply Chain Risk | 10 | 1 | Planned |
| [04](programs/04-privacy-and-data-protection/) | Privacy and Data Protection | 10 | 1, 2 | Planned |
| [05](programs/05-security-architecture/) | Security Architecture | 6 (continuous) | 3, 4 | Planned |
| [06](programs/06-identity-and-access-management/) | Identity and Access Management | 6 | 5 | Planned |
| [07](programs/07-infrastructure-and-endpoint-security/) | Infrastructure, Network and Endpoint Security | 3 | 4, 7 | Planned |
| [08](programs/08-cloud-and-saas-security/) | Cloud and SaaS Security | 8 | 3 | Planned |
| [09](programs/09-application-and-product-security/) | Application and Product Security | 8 | 8 | Planned |
| [10](programs/10-data-security-and-cryptography/) | Data Security and Cryptography | 11 | 2, 3 | Planned |
| [11](programs/11-asset-exposure-and-vulnerability-management/) | Asset, Exposure and Vulnerability Management | 3 (continuous) | 2, 6 | Planned |
| [12](programs/12-offensive-security/) | Offensive Security | 7 | 6 | Planned |
| [13](programs/13-security-operations-and-detection/) | Security Operations and Detection Engineering | 4 | 7 | Planned |
| [14](programs/14-threat-intelligence/) | Threat Intelligence | 13 | 7 | Planned |
| [15](programs/15-incident-response-and-forensics/) | Incident Response and Forensics | 5 | 7 | Planned |
| [16](programs/16-resilience-and-recovery/) | Resilience and Recovery | 12 | 7 | Planned |
| [17](programs/17-insider-risk/) | Insider Risk | 14 | 1, 7 | Planned |
| [18](programs/18-ot-iot-and-physical-security/) | OT, IoT and Physical Security | 14 | 3 | Planned |
| [19](programs/19-ai-security/) | AI Security | 9 | 8 | Planned |
| [20](programs/20-security-awareness-and-workforce/) | Security Awareness and Workforce | 14 | 1 | Planned |
| [21](programs/21-fraud-and-payment-security/) | Fraud and Payment Security | 14 | 7 | Planned |
| [22](programs/22-mobile-security/) | Mobile Application Security | 8 | 8 | Planned |
| [23](programs/23-malware-analysis-and-reverse-engineering/) | Malware Analysis and Reverse Engineering | 13 | 7 | Planned |

## Coverage

| Framework | Coverage | Detail |
|---|---|---|
| NICE Framework work roles | 42 of 42 (35 direct, 7 partial) | [NICE coverage](docs/coverage/nice.md) |
| CISSP domains | 8 of 8 | [CISSP coverage](docs/coverage/cissp.md) |
| Job roles | 30 common security job titles | [Job role coverage](docs/coverage/job-roles.md) |
| Seeded conditions | 80 conditions across 4 zones | [Scenario catalogue](lab/scenario-catalogue.md) |
| Case studies | 8 end-to-end incidents | [Case studies](case-studies/README.md) |

## How it is built

| Document | Contents |
|---|---|
| [Roadmap](ROADMAP.md) | Phases, effort estimates, releases and exit criteria |
| [Documentation standard](docs/documentation-standard.md) | Folder layout, identifiers, framework mapping, ratings, evidence rules |
| [Tooling strategy](docs/tooling-strategy.md) | Tools used, why, and their commercial equivalents |
| [Automation](docs/automation.md) | Everything automated, from building the company to reporting |
| [Safety and rules of engagement](docs/safety-and-rules-of-engagement.md) | Limits that keep the lab legal and contained |
| [Lab architecture](lab/architecture.md) | How Orvessa runs across a laptop, AWS and Azure, with cost controls |
| [Scenario design](lab/scenario-design.md) | How weaknesses are seeded, including blind seeding |
| [Templates](docs/templates/) | Report, finding, runbook, ADR, policy, incident and detection templates |

## Status

Phase 0 (Foundation) is complete. Phase 1 (Build the company) is next.

## Licence

Code is licensed under the [MIT License](LICENSE). Documentation is licensed under [CC BY 4.0](LICENSE-docs.md).
