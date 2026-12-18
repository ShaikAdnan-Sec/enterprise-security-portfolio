<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/orvessa-logo-light.svg">
    <img src="docs/assets/orvessa-logo.svg" alt="Orvessa Financial Group logo" width="184">
  </picture>
</p>

# Enterprise Security Portfolio — Orvessa Financial Group

A complete enterprise security function, built and run end to end on a fictional financial services group: every domain, from first baseline to board report, with evidence for each claim.

**Author:** Shaik Adnan

## What this is

Orvessa Financial Group is a payments, e-wallet and lending company with ~3,400 staff across Malaysia, Singapore and the Netherlands. It has a mature-on-paper corporate estate, a newly acquired subsidiary with almost no controls, a cloud-native consumer app, and an EU subsidiary on a different cloud. The company is fictional; the work is real: infrastructure as code, real attacks, tested detections, investigated incidents, and the documents a security function produces around all of it.

```mermaid
graph LR
    A["Zone A<br/>Group corporate, payments,<br/>data centre<br/><i>mature on paper</i>"] <-->|forest trust| B["Zone B<br/>Sendera Microlend<br/><i>acquired, minimal controls</i>"]
    A --> C["Zone C<br/>OrvessaPay on AWS<br/><i>cloud-native</i>"]
    A --> D["Zone D<br/>Orvessa Europe on Azure<br/><i>DORA-regulated</i>"]
```

## Start here

| You are | Look at |
|---|---|
| A recruiter or hiring manager with five minutes | [Case studies](case-studies/README.md) — complete attack, detection and response stories |
| Hiring for a specific role | [Job role coverage](docs/coverage/job-roles.md) — 30 security job titles and where their evidence is |
| A technical reviewer | Any [program](#programs), its definition of done, and the evidence behind each deliverable |
| Interested in how it was built | [Lab architecture](lab/architecture.md), [lab components](lab/README.md), [automation](docs/automation.md) and [technology baseline](docs/technology-baseline.md) |

## What makes it credible

| Principle | How it is applied |
|---|---|
| Evidence for every claim | A deliverable is only marked done with a link to its evidence; controls are only called effective after a test tried to defeat them |
| Blind assessment | Part of the environment's weaknesses are chosen at random with a sealed seed, so the assessment cannot rely on knowing the answers |
| Reproducible | The company is built from code; detections, attack emulations and restore tests rerun automatically |
| Current | Supported platforms and current standards only, pinned and kept up to date by automation |
| Honest scope | What a lab cannot do is stated in [scope and limitations](docs/scope-and-limitations.md) |

## Programs

Every program has Baseline, Advanced and Leadership deliverables and a measurable definition of done.

| # | Program | Phase | CISSP domains | Progress | Status |
|---|---|---|---|---|---|
| [00](programs/00-initial-assessment/README.md) | Initial Security Assessment (First 90 Days) | 2 | 1, 6 | 0/12 | Planned |
| [01](programs/01-security-leadership-and-strategy/README.md) | Security Leadership and Strategy | 15 (continuous from 2) | 1 | 0/8 | Planned |
| [02](programs/02-governance-risk-compliance/README.md) | Governance, Risk and Compliance | 10 (foundations from 2) | 1, 6 | 0/13 | Planned |
| [03](programs/03-third-party-and-supply-chain-risk/README.md) | Third-Party and Supply Chain Risk | 10 | 1 | 0/9 | Planned |
| [04](programs/04-privacy-and-data-protection/README.md) | Privacy and Data Protection | 10 | 1, 2 | 0/7 | Planned |
| [05](programs/05-security-architecture/README.md) | Security Architecture | 6 (continuous) | 3, 4 | 0/7 | Planned |
| [06](programs/06-identity-and-access-management/README.md) | Identity and Access Management | 6 | 5 | 0/15 | Planned |
| [07](programs/07-infrastructure-and-endpoint-security/README.md) | Infrastructure, Network and Endpoint Security | 3 | 4, 7 | 0/17 | Planned |
| [08](programs/08-cloud-and-saas-security/README.md) | Cloud and SaaS Security | 8 | 3 | 0/11 | Planned |
| [09](programs/09-application-and-product-security/README.md) | Application and Product Security | 8 | 8 | 0/11 | Planned |
| [10](programs/10-data-security-and-cryptography/README.md) | Data Security and Cryptography | 11 | 2, 3 | 0/8 | Planned |
| [11](programs/11-asset-exposure-and-vulnerability-management/README.md) | Asset, Exposure and Vulnerability Management | 3 (continuous) | 2, 6 | 0/7 | Planned |
| [12](programs/12-offensive-security/README.md) | Offensive Security | 7 | 6 | 0/9 | Planned |
| [13](programs/13-security-operations-and-detection/README.md) | Security Operations and Detection Engineering | 4 | 7 | 0/11 | Planned |
| [14](programs/14-threat-intelligence/README.md) | Threat Intelligence | 13 | 7 | 0/7 | Planned |
| [15](programs/15-incident-response-and-forensics/README.md) | Incident Response and Forensics | 5 | 7 | 0/8 | Planned |
| [16](programs/16-resilience-and-recovery/README.md) | Resilience and Recovery | 12 | 7 | 0/7 | Planned |
| [17](programs/17-insider-risk/README.md) | Insider Risk | 14 | 1, 7 | 0/5 | Planned |
| [18](programs/18-ot-iot-and-physical-security/README.md) | OT, IoT and Physical Security | 14 | 3 | 0/6 | Planned |
| [19](programs/19-ai-security/README.md) | AI Security | 9 | 8 | 0/8 | Planned |
| [20](programs/20-security-awareness-and-workforce/README.md) | Security Awareness and Workforce | 14 | 1 | 0/6 | Planned |
| [21](programs/21-fraud-and-payment-security/README.md) | Fraud and Payment Security | 14 | 7 | 0/9 | Planned |
| [22](programs/22-mobile-security/README.md) | Mobile Application Security | 8 | 8 | 0/7 | Planned |
| [23](programs/23-malware-analysis-and-reverse-engineering/README.md) | Malware Analysis and Reverse Engineering | 13 | 7 | 0/6 | Planned |

## Coverage

| Framework | Coverage | Detail |
|---|---|---|
| NICE Framework work roles | 42 of 42 (35 direct, 7 partial) | [NICE coverage](docs/coverage/nice.md) |
| CISSP domains | 8 of 8 | [CISSP coverage](docs/coverage/cissp.md) |
| Job roles | 30 common security job titles | [Job role coverage](docs/coverage/job-roles.md) |
| Seeded conditions | 97 conditions across 4 zones | [Scenario catalogue](lab/scenario-catalogue.md) |
| Case studies | 8 end-to-end incidents | [Case studies](case-studies/README.md) |
| Certifications | 25 certifications aligned to roadmap phases | [Certification alignment](docs/coverage/certifications.md) |
| Job market | Skills and certifications measured against real postings | [Market coverage](market/README.md) |

## Progress

0 of 214 deliverables complete across 24 programs. Phase 0 (Foundation) is complete and released as [v0.1](releases/v0.1/README.md). Phase 1 (Build the company) is in progress; see the [roadmap](ROADMAP.md).

## How it is built

| Document | Contents |
|---|---|
| [Roadmap](ROADMAP.md) | Phases, effort estimates, releases and exit criteria |
| [Releases](releases/README.md) | Changelog, retrospective and one-page overview for each completed phase |
| [Documentation standard](docs/documentation-standard.md) | Layout, identifiers, framework mapping, ratings, evidence and presentation rules |
| [Technology baseline](docs/technology-baseline.md) | Platform and standard versions, and how they are kept current |
| [Tooling strategy](docs/tooling-strategy.md) | Tools used, why, and their commercial equivalents |
| [Automation](docs/automation.md) | Everything automated, from building the company to reporting |
| [Safety and rules of engagement](docs/safety-and-rules-of-engagement.md) | Limits that keep the lab legal and contained |
| [Scope and limitations](docs/scope-and-limitations.md) | What a lab can and cannot demonstrate |
| [Market coverage](market/README.md) | Coverage checked against real job postings |
| [Lab architecture](lab/architecture.md) | How Orvessa runs across a laptop, AWS and Azure, with cost controls |
| [Lab components](lab/README.md) | What has been built so far, from the synthetic datasets to the cloud foundation and machine images, with status |
| [Scenario design](lab/scenario-design.md) | How weaknesses are seeded, including blind seeding |
| [Templates](docs/templates/finding.md) | Report, finding, runbook, ADR, policy, incident and detection templates |

## Licence

Code is licensed under the [MIT License](LICENSE). Documentation is licensed under [CC BY 4.0](LICENSE-docs.md). Security issues in this repository: see [SECURITY.md](SECURITY.md).
