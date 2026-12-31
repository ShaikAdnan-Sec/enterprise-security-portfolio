# Roadmap

## How the order was decided

Each phase is placed by three tests, applied in this order:

1. **Dependency** — what must exist before the next thing can be built or measured. The company must exist before it can be assessed; logging must exist before detection can be tested; detection must exist before an incident can be detected.
2. **Risk to Orvessa** — what would hurt the company most if left unaddressed. Visibility, response and identity come before maturity work.
3. **Market demand** — which skills appear most often in the [market coverage report](market/coverage-report.md). Security operations, incident response, identity, cloud, offensive testing, GRC and AI security come first.

Two rules keep the portfolio useful long before it is finished:

- **Every phase ends in a public release** with working evidence, not drafts.
- **The first complete case study ships in Phase 5**, so a reviewer can follow one full attack-detect-respond story early on.

Governance does not wait for Phase 10. Every phase writes the policies, risks and metrics for its own area; Phase 10 brings them into one management system.

## Effort

Estimates assume about 15 hours of work a week and are recalibrated after Phase 1 using actual progress. The total is roughly 87 weeks.

| Phase | Name | Programs | Effort (weeks) | Release | Status |
|---|---|---|---|---|---|
| 0 | Foundation | — | 2 | [v0.1](releases/v0.1/README.md) | Complete |
| 1 | Build the company | lab | 8 | v0.2 | In progress |
| 2 | Initial assessment (first 90 days) | 00 | 6 | v0.3 | Planned |
| 3 | Security baseline | 07, 11 | 5 | v0.4 | Planned |
| 4 | Security operations and detection | 13 | 6 | v0.5 | Planned |
| 5 | Incident response and forensics, with CS-01 | 15 | 5 | v0.6 | Planned |
| 6 | Identity and access, with CS-02 | 06, 05 | 7 | v0.7 | Planned |
| 7 | Offensive security and purple teaming, with CS-05 | 12 | 6 | v0.8 | Planned |
| 8 | Cloud, application and mobile security, with CS-03 | 08, 09, 22 | 9 | v0.9 | Planned |
| 9 | AI security, with CS-04 | 19 | 4 | v0.10 | Planned |
| 10 | Governance, privacy and third-party risk, with CS-06 | 02, 03, 04 | 6 | v0.11 | Planned |
| 11 | Data security and cryptography | 10 | 4 | v0.12 | Planned |
| 12 | Resilience and recovery | 16 | 4 | v0.13 | Planned |
| 13 | Threat intelligence and malware analysis | 14, 23 | 5 | v0.14 | Planned |
| 14 | Fraud, insider risk, OT and physical, awareness, with CS-07 and CS-08 | 21, 17, 18, 20 | 7 | v0.15 | Planned |
| 15 | Leadership capstone | 01 | 3 | v1.0 | Planned |

---

### Phase 0 — Foundation

**Objective:** Define the company, standards, lab, coverage and presentation before building anything.

**Delivered:** company profile and IT environment; catalog and generator with per-deliverable progress tracking; 24 program charters with definitions of done; coverage maps for NICE work roles, CISSP domains and security roles; scenario design and catalogue; case study index; documentation and presentation standard with templates; technology baseline; tooling strategy; automation plan; safety rules; scope and limitations; lab architecture; documentation site build; market coverage tool and skills taxonomy; repository CI; Renovate; security policy; this roadmap.

**Released:** [v0.1](releases/v0.1/README.md) on 2026-12-07. The market scan grew to 120 postings on 2026-12-15 and is repeated at every release.

### Phase 1 — Build the company

**Objective:** Orvessa exists as code and each zone can be built or destroyed with one command.

**Deliverables:**
- AWS Organization, Azure subscription, budgets, tagging and safety guardrails in Terraform
- Packer images on current platforms (Windows Server 2025, Windows 11, RHEL 10, Ubuntu 26.04 LTS) and Terraform and Ansible for Zones A to D
- OrvessaPay services (Python and Go microservices with deliberate flaws), merchant dashboard and staff back-office console (TypeScript), payment switch simulator, loan management application
- Google Cloud project for OrvessaPay fraud and finance analytics in BigQuery
- Synthetic HR, customer and transaction datasets; population of AD and Entra ID
- User activity simulation
- Blind seeding with published seed hash
- CI for Terraform validation, policy-as-code and secret scanning

**Exit criteria:** each zone builds from empty to working in under 90 minutes; teardown leaves no running cost except snapshots; no seeded resource is reachable outside the allowlist.

**Progress:**

| Deliverable | Status |
|---|---|
| [Synthetic workforce](lab/population/README.md) and [customer and transaction](lab/customers/README.md) datasets | Done, tested in CI |
| [Cloud foundation](lab/infrastructure/README.md): AWS Organization, Azure subscription, budgets, tagging, guardrails, GitHub OIDC identities | Deployed: state, organization, guardrails, the organization budget, Azure subscription and keyless GitHub access, verified weekly by the cloud access check; all 7 AWS member accounts, each with its monthly budget, since 2026-12-29 |
| [Machine images](lab/images/README.md) for Windows Server 2025, Windows 11, RHEL 10 and Ubuntu 26.04 LTS | Windows 11 built on the laptop; Windows Server 2025, RHEL 10 and Ubuntu 26.04 built in the shared-services account on 2026-12-29 by [run 24](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52523877903), with a role that can only run Packer, and shared with the organization |
| CI for Terraform validation, policy-as-code and secret scanning | Done |
| [OrvessaPay platform](lab/applications/orvessapay/README.md): wallet, ledger, merchant, identity, KYC and notification services, merchant dashboard and staff back-office console, with their seeded conditions | Built and tested end to end in CI, including browser tests |
| [Card payment switch](lab/applications/payment-switch/README.md): jPOS switch, HSM, card network and terminal fleet, with their seeded conditions | Built and tested end to end in CI |
| [Sendera loan management system](lab/applications/loan-system/README.md) (Zone B): borrowers, credit decisions, disbursement, repayments and collections, with SC-55, SC-94, SC-95 and SC-96 | Built and tested end to end in CI, including browser tests |
| [Orvessa Europe settlement service](lab/applications/settlement/README.md) (Zone D), with SC-72, and the [DORA register](lab/dora-register/README.md), with SC-76 | Built and tested end to end in CI, including browser tests |
| [Zone D](lab/infrastructure/azure/zone-d/README.md) on Azure, with SC-73 to SC-75, SC-97 and an on/off workflow | Built in Azure on 2026-12-18, reviewed independently, and proven by its live tests and an evidence session; switched on only while used |
| Google Cloud project for OrvessaPay fraud and finance analytics in BigQuery | Planned; needs the owner's Google Cloud account and a cost check before anything is created |
| [Market scan](market/README.md) grown from 20 to at least 100 postings | Done: 120 postings on 2026-12-15, every requested skill covered |
| Windows 11 December cumulative update applied to the WS01 and WS02 clones | Planned |
| [Blind seeding](lab/seeding/README.md) with a published seed hash | Built and tested in CI; [draw 1](lab/seeding/records/draw-001.json) was sealed on 2026-12-17, before the first zone was built |
| [User activity simulation](lab/activity/README.md) | Built: Windows file access, loan system and back office work checked in CI against the systems' own logs; domain logons and email follow with the zones and Microsoft 365 |
| Zones A to C, directory population | [Zone C](lab/infrastructure/aws/zone-c/README.md) done on 2026-12-29, with its staging, delivery and sandbox accounts; Zones A and B and the directory population planned |

**Next up:**

| Order | Work | State | Waiting on |
|---|---|---|---|
| 1 | [Blind seeding](lab/seeding/README.md) | Done: [draw 1](lab/seeding/records/draw-001.json) is sealed and stays closed until the assessment report is finished | — |
| 2 | [Activity simulation](lab/activity/README.md) | Done: built, reviewed separately and green in CI | Domain logons wait for Zones A and B; email waits for Microsoft 365 |
| 3 | [Zone D on Azure](lab/infrastructure/azure/zone-d/README.md#proven-in-azure): first build | Done: built and proven on 2026-12-18 by runs 4 and 5, an independent review handled, and an evidence session with staff, server and contractor sign-ins; switched off by its own workflow | — |
| 4 | Zone D session switch-off | Done: only a later switch-on that built the zone successfully keeps it on past a session's five hours; one waiting for approval, rejected or failed neither counts nor cancels the running timer, and the off summary says when nothing was removed, all held by offline tests | — |
| 5 | [Zone C](lab/infrastructure/aws/zone-c/README.md#proven-on-aws) and the security account's monitoring platform | Done for Phase 1 on 2026-12-29: built from code in 36 minutes and switched off with nothing left charged by the hour, all 31 of its seeded conditions in place, the 28 that a running system shows each held by a test; the other three are missing processes that the programs find. [Run 8](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52480959616) proved the platform on EKS, one merchant payment reconciled through the ledger, the network policies, the firewall, the Android app's release, the support assistant's pod, all six log sources in Elastic Security and the [way in](lab/infrastructure/aws/zone-c/README.md#working-in-the-zone); [staging](lab/infrastructure/aws/zone-c-staging/README.md#proven-on-aws), the [delivery pipeline](lab/delivery/README.md) and the [sandbox account](lab/infrastructure/aws/zone-c-sandbox/README.md) were proven on 2026-12-28. Run 7 failed on an Ubuntu image published that morning, so images now have to be a week old | Picked up when they are needed or unblocked: the assistant's live answers, once AWS raises the model's quota (support case open); SC-59 on a live pull request; the notifications function and GitHub dependency alerts the company states, listed in the [Zone C README](lab/infrastructure/aws/zone-c/README.md#not-proven-yet) |
| 6 | This repository's own workflows | Done: every action, and every action those call, runs only at the commit recorded in [GitHub's workflow lockfile](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/actions.lock), checked on every push and kept current by Renovate | — |
| 7 | Zones A and B, and the AWS machine images | Next: the shared-services account and the AWS machine images first, then Zone A, whose forest Zone B's domain trusts, then Zone B | Piece A1 done on 2026-12-29: the three accounts and the three AWS images exist. A2, Zone A's network, domain controllers and forest, was proven on AWS on 2026-12-30 by [run 6](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52713529161) after five runs that each stopped at a later step and were fixed, and every server script is now tested in Windows PowerShell 5.1 before a paid run. Elastic now has its own stack and switch, and the domain controllers have an audit policy by Group Policy and agents that ship their logs, proven on AWS the same day by [run 8](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52755971290): the policy on both domain controllers, and their Security, System and Directory Service logs in Elastic Security with the import's account and directory changes among them. The [way in to DC01](lab/infrastructure/aws/zone-a/README.md#working-in-the-zone), a Session Manager tunnel to its Remote Desktop with the owner's AWS sign-in that must end at DC01's own certificate, is built, reviewed twice and rehearsed on Windows Server 2025 in CI; the next Zone A switch-on proves it on AWS. [Zone B](lab/infrastructure/aws/zone-b/README.md)'s plan was approved on 2026-12-31: piece B1, the network, SDC01, `sendera.local` with Sendera's directory and GPOs, and the two-way forest trust with `corp.orvessa.internal`, is built, tested offline and rehearsed on two Windows Server 2025 evaluation machines on the laptop, reviewed independently, and proven on AWS on 2026-12-31 by [Zone B's run 2](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52958331936): the trust made from both sides, verified and crossed with Kerberos both ways, and every live check passed; Zone A's [run 10](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52940875568) proved the way in to DC01 the same day. B2 (LMS01 with the loan system already built) and B3 (RAS01, a fully patched Routing and Remote Access gateway, and NAS01 for the weekly backups) follow. SC-26 is deferred by the owner, after research into a vulnerable gateway was halted; SC-100 was added for Sendera's IT staff working as Domain Admins. Then A3 (CA01, FS01, LEG01, JMP01), A4 (the CDE with the payment switch already built) and A5 (Entra ID and Microsoft 365, after a licence and cost check); then the Google Cloud analytics project and the Windows 11 update of the WS01 and WS02 clones. Each piece is rehearsed for free and reviewed before one paid proof run. For the security baseline: a permissions boundary on what the zones' build roles create in the security account, a narrow role for the zones' peering, and Object Lock on the log archive. AWS raised Zone A's vCPU quota to 16 (32 requested) and Zone B's to 16 |

### Phase 2 — Initial assessment (first 90 days)

**Objective:** An evidence-based view of Orvessa's security posture and a roadmap the board can fund.

**Deliverables:** as listed in [program 00](programs/00-initial-assessment/README.md).

**Exit criteria:** every finding has evidence; the seed is revealed and the discovery rate for core, variant and emergent conditions is published with an explanation of each miss.

### Phase 3 — Security baseline

**Objective:** The basics in place everywhere, with Sendera brought from zero to a defined baseline.

**Exit criteria:** CIS Controls Implementation Group 1 met in all zones with validation evidence; authoritative asset inventory reconciles with EDR and logging coverage.

### Phase 4 — Security operations and detection

**Objective:** A working SOC that detects the techniques most relevant to Orvessa, with detections portable across SIEMs.

**Exit criteria:** detections for the priority techniques from the Phase 2 threat profile fire in automated replay tests on Elastic, Sentinel and Splunk; time to detect is measured.

### Phase 5 — Incident response and forensics

**Objective:** Orvessa can handle a serious incident and prove it.

**Exit criteria:** CS-01 (ransomware through the acquisition) published end to end, including forensics, notification decisions and post-incident improvements.

### Phase 6 — Identity and access

**Objective:** Identity is no longer the easiest path to Tier 0.

**Needs first:** an Entra ID P2 licence, listed at US$10 a user a month on a yearly term in December 2026 and approved by the owner before it is bought. With it, Polder Cloud Consulting gets its own tenant and its two people move from email guests to guests from another company, so trust between tenants can be assessed and fixed.

**Exit criteria:** every Phase 2 identity attack path is closed and stays closed in scheduled BloodHound regression; CS-02 published.

### Phase 7 — Offensive security and purple teaming

**Objective:** Independent testing of the improved estate, reported to professional standard.

**Exit criteria:** every finding has a retest result; every purple team gap has a detection or an accepted risk; CS-05 published.

### Phase 8 — Cloud, application and mobile security

**Objective:** OrvessaPay and Orvessa Europe are secure by design and by pipeline.

**Exit criteria:** no critical cloud posture findings in AWS or Azure; the pipeline blocks a planted vulnerable change; mobile app meets its MASVS target profile; CS-03 published.

### Phase 9 — AI security

**Objective:** Orvessa's AI use is governed and its AI systems resist attack.

**Exit criteria:** the adversarial test suite passes against the hardened assistant in CI; CS-04 published.

### Phase 10 — Governance, privacy and third-party risk

**Objective:** One management system that ties every program together and satisfies regulators.

**Exit criteria:** internal audit of the ISMS completed with findings tracked to closure; DORA register of information complete; CS-06 published.

### Phase 11 — Data security and cryptography

**Exit criteria:** card data found only inside the CDE in a repeat discovery scan; cryptographic inventory complete with a dated post-quantum migration plan.

### Phase 12 — Resilience and recovery

**Exit criteria:** crown-jewel services restored within their RTO in recorded tests, including an AD forest recovery.

### Phase 13 — Threat intelligence and malware analysis

**Exit criteria:** intelligence requirements answered in a published briefing; the CS-01 loader fully analysed with YARA and Sigma rules deployed.

### Phase 14 — Fraud, insider risk, OT and physical security, awareness

**Exit criteria:** CS-07 and CS-08 published; phishing simulation shows a measured trend across at least two campaigns.

### Phase 15 — Leadership capstone

**Exit criteria:** three-year strategy, investment case and board pack published; CSF 2.0 reassessment compared with the Phase 2 baseline.
