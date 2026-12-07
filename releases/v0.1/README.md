# v0.1 — Foundation

| Field | Value |
|---|---|
| Phase | 0 — Foundation |
| Released | 2026-12-07 |
| Cloud spend | US$0 |
| One-page overview | [overview.pdf](overview.pdf) |

!!! abstract "What this demonstrates"
    - **Skills:** security program design, framework mapping, threat-informed lab design, documentation engineering, CI automation
    - **Standards:** NIST CSF 2.0, NICE Framework, MITRE ATT&CK v18, CIS Controls v8.1, ISO/IEC 27001:2022, regional financial regulation
    - **Evidence:** the [catalog](../../catalog/programs.yaml), its [generator](../../tools/build_catalog.py), the [coverage maps](../../docs/coverage/nice.md) and the passing repository checks

## Changelog

| Area | Delivered |
|---|---|
| Company | [Company profile](../../company/company-profile.md) and [IT environment](../../company/it-environment.md) across four maturity zones |
| Programs | 24 [program charters](../../README.md#programs), each with Baseline, Advanced and Leadership deliverables and a definition of done |
| Coverage | [NICE](../../docs/coverage/nice.md) (42 of 42 roles), [CISSP](../../docs/coverage/cissp.md) (8 of 8 domains), [job roles](../../docs/coverage/job-roles.md) (30 titles), [certification alignment](../../docs/coverage/certifications.md) |
| Scenarios | [86 seeded conditions](../../lab/scenario-catalogue.md) and the [blind seeding design](../../lab/scenario-design.md) |
| Case studies | [8 end-to-end incidents](../../case-studies/README.md) defined |
| Lab | [Architecture](../../lab/architecture.md) for laptop, AWS and Azure, with cost controls |
| Standards | [Documentation and presentation standard](../../docs/documentation-standard.md), [templates](../../docs/templates/finding.md), [technology baseline](../../docs/technology-baseline.md), [tooling strategy](../../docs/tooling-strategy.md), [automation](../../docs/automation.md), [safety rules](../../docs/safety-and-rules-of-engagement.md), [scope and limitations](../../docs/scope-and-limitations.md) |
| Market | [Pilot scan](../../market/coverage-report.md) of 19 current postings in Malaysia and Singapore; every requested skill maps to a program |
| Repository | Catalog generator with drift check, link check, full-history secret scanning, documentation site on GitHub Pages, Renovate, security policy |

## Retrospective

**What worked.** Defining coverage against published frameworks before building anything turned "cover every domain" into something measurable: 42 work roles, 8 domains and 30 job titles, each traced to a program and a definition of done. Generating every charter and coverage page from one catalog kept 24 programs consistent while the scope changed three times.

**What did not.** Three review passes found real errors in the first draft. It listed NIS2 duties for the EU subsidiary when DORA overrides them for financial entities. It planned end-of-life operating systems and a documentation tool that is leaving support. It placed a deliberately leaked cloud key in a public repository and a vulnerable gateway on the open internet, which would have been abused within minutes. All of these were fixed before any cloud spend.

**What changes next phase.** Every regulatory, product and version claim is checked against a primary source when it is written, and every tool is checked against its support lifecycle before it is adopted. Safety controls are enforced in code (allowlists and policy checks in the build), not only in documents.

## Portfolio kit

**CV bullets**

- Designed a full enterprise security program for a fictional four-entity financial group, mapping 24 programs to all 42 NICE Framework work roles, NIST CSF 2.0 and MITRE ATT&CK, with measurable completion criteria
- Built a catalog-driven documentation system with automated drift, link and secret-scanning checks in GitHub Actions, published as a searchable documentation site
- Designed a threat-informed hybrid lab (laptop, AWS, Azure) with 86 seeded weaknesses, blind seeding for assessment integrity, and enforced safety and cost controls

**LinkedIn summary**

I'm building an enterprise security portfolio around a fictional financial group, Orvessa: payments, an e-wallet, a newly acquired lender with almost no controls, and an EU subsidiary under DORA. Release v0.1 defines the company, 24 security programs covering every NICE Framework work role, 86 seeded weaknesses mapped to MITRE ATT&CK, and the lab design. Next: building the company as code on AWS and Azure. github.com/ShaikAdnan-Sec/enterprise-security-portfolio
