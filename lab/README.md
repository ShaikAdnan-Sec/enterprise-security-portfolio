# Lab

How Orvessa Financial Group is built. Design documents describe what the lab is; components are the code that builds it. Phase 1 of the [roadmap](../ROADMAP.md) completes this list.

## Design

| Document | Contents |
|---|---|
| [Architecture](architecture.md) | Placement across laptop, AWS and Azure; sizing; cost controls |
| [Scenario design](scenario-design.md) | Core, variant and emergent conditions; blind seeding |
| [Scenario catalogue](scenario-catalogue.md) | Every seeded condition with its technique mapping and the programs that find and fix it |

## Components

| Component | Purpose | Status |
|---|---|---|
| [Synthetic workforce](population/README.md) | HR system of record, lifecycle events and directory plan for 3,636 people | Done |
| [Customer and transaction data](customers/README.md) | 50,000 OrvessaPay customers, 1.9 million transactions, 1.16 million login events, labelled fraud | Done |
| [Cloud foundation](infrastructure/README.md) | AWS Organization, Azure subscription, budgets, tagging, guardrails, GitHub OIDC identities, lab safety checks | Deployed in AWS and Azure; keyless access tested weekly; all 7 AWS member accounts exist, each with its monthly budget, since 2026-12-29 |
| [Images](images/README.md) | Packer builds for Windows Server 2025, Windows 11, RHEL 10 and Ubuntu 26.04 LTS, with no inbound build access | Windows 11 built; Windows Server 2025, RHEL 10 and Ubuntu 26.04 built in AWS on 2026-12-29 by [run 24](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52523877903) and shared with the organization |
| [OrvessaPay platform](applications/orvessapay/README.md) | Zone C backend: API gateway, OIDC identity, nine Python and Go services, double-entry ledger, a support assistant on Claude with an MCP tool server, and the customers' [Android app](applications/orvessapay/android/README.md), with seeded conditions and end-to-end tests | Built and tested in CI, with Compose and on Kubernetes; runs with one command. The Android app is built and reviewed, and its emulator tests pass in CI for both outcomes of its variant. The assistant's live tests against the real model wait for AWS to raise the accounts' quota for it |
| [Card payment switch](applications/payment-switch/README.md) | Zone A card switch on jPOS with an HSM, card network and POS terminal fleet: PIN translation and verification, MAC checks, BIN routing, stand-in, reversals, with seeded conditions and end-to-end tests | Built and tested in CI; runs with one command |
| [Sendera loan management system](applications/loan-system/README.md) | Zone B loan system on ASP.NET Core 10 and SQL Server 2025: borrowers, applications, credit bureau checks, approval routes, disbursement batches, repayments, collections and write-off, with seeded conditions, end-to-end and browser tests | Built and tested in CI; runs with one command |
| [Orvessa Europe settlement](applications/settlement/README.md) | Zone D settlement service on ASP.NET Core 10: capture import, netting, conversion, four-eyes approval, signed ISO 20022 payment files and bank reports, with SC-72, end-to-end and browser tests | Built and tested in CI; runs with one command |
| [DORA register](dora-register/README.md) | Orvessa Europe's register of ICT third parties as found, incomplete (SC-76), with a check that lists its gaps | Done |
| [Zone A](infrastructure/aws/zone-a/README.md) | Group data centre: directory, PKI, file services, CDE segmentation, and the switch deployed on APP01 and DB01 | Network, DC01 and DC02 and the forest `corp.orvessa.internal` built from code and proven on AWS on 2026-12-30 by [run 6](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52713529161) with its live checks of SC-01, SC-03, SC-07, SC-81 and the drawn conditions, then switched off; switched on only while used. Member servers, PKI, the CDE and Entra ID follow |
| Zone B | Sendera: directory, the loan system deployed on LMS01, remote access gateway | Planned |
| [Zone C](infrastructure/aws/zone-c/README.md) | OrvessaPay in production: EKS, PostgreSQL, document storage, customer identity, a web application firewall, a release bucket for the Android app it ships, and a workflow that switches it on and off | Built on AWS on 2026-12-22, reviewed, and proven again on 2026-12-28 by its live tests with the firewall and the way in with an AWS sign-in, one merchant payment reconciled through the ledger among them, and on 2026-12-29 by run 8 with the Android app's release and the support assistant's pod; switched on only while used. Staging is proven too; the assistant's answers wait for AWS to raise the model's quota |
| [Delivery](delivery/README.md) | OrvessaPay's private repository with its history and its GitHub Actions pipeline, with SC-29, SC-59, SC-60, SC-98 and SC-99 and the variants SC-61 and SC-63 | Assembled and tested, also in the private repository itself; made its first deployment to staging on 2026-12-28. SC-59 is not yet shown on a live system |
| [Zone C staging](infrastructure/aws/zone-c-staging/README.md) | OrvessaPay's staging environment from the same modules as production | Switched on completely and proven by its live tests on 2026-12-28, with one deployment by the company's pipeline, then switched off; switched on only while used |
| [Zone C sandbox](infrastructure/aws/zone-c-sandbox/README.md) | The account OrvessaPay's engineers experimented in, with what the sealed draw decides for SC-32 | Built in AWS on 2026-12-28 after an independent review; kept, because it costs nothing and its key has to grow old |
| [Monitoring platform](monitoring/README.md) | Elastic Security for the AWS zones: container, CloudTrail, network, load balancer, cluster and firewall logs | Built and tested in CI with a local cluster, and run in the security account, where all six log sources were proven on 2026-12-28, the firewall's among them. On whenever Zone C is on |
| [Zone D](infrastructure/azure/zone-d/README.md) | Orvessa Europe: Azure platform, Sentinel, contractor guests, and a workflow that switches it on and off | Built in Azure on 2026-12-18, reviewed independently, and proven by its live tests and an evidence session; switched on only while used |
| [Directory provisioning](directory/README.md) | Builds the directory plan into Active Directory and Entra ID | Active Directory part built at every Zone A switch-on: 3,416 users and 599 groups, proven by run 6's live checks on 2026-12-30. Entra ID follows with Microsoft 365 |
| [Activity simulation](activity/README.md) | A working day for every employee, acted out on a Windows file server, the loan system and the back office so telemetry looks like a working company | Built; every run in CI checks the systems' own logs against the schedule. Domain logons wait for Zones A and B, email for Microsoft 365 |
| [Blind seeding](seeding/README.md) | Draws the variant conditions from a sealed seed whose hash is published before the assessment | Built and tested in CI; [draw 1](seeding/records/draw-001.json) sealed on 2026-12-17 |
| Scenario application | Zone builds apply the core conditions and the selected variants | Planned with each zone |
