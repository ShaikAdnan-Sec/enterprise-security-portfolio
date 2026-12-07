# Roadmap

## How the order was decided

Each phase is placed by three tests, applied in this order:

1. **Dependency** — what must exist before the next thing can be built or measured. The company must exist before it can be assessed; logging must exist before detection can be tested.
2. **Risk to Orvessa** — what would hurt the company most if left unaddressed. Identity, detection and response come before maturity work.
3. **Market demand** — which skills employers hire for most. Security operations, identity, cloud, offensive testing, incident response, GRC and AI security are prioritised.

Every phase ends in a usable, public result. Governance work does not wait for Phase 10: each phase writes the policies, risks and metrics for its own area, and Phase 10 brings them into one management system.

## Phases

| Phase | Name | Programs | Status |
|---|---|---|---|
| 0 | Foundation | — | Complete |
| 1 | Build the company | lab | Planned |
| 2 | Initial assessment (first 90 days) | 00 | Planned |
| 3 | Security baseline | 07, 11 | Planned |
| 4 | Security operations and detection | 13 | Planned |
| 5 | Identity and access | 06, 05 | Planned |
| 6 | Offensive security and purple teaming | 12 | Planned |
| 7 | Incident response and forensics | 15 | Planned |
| 8 | Cloud and application security | 08, 09 | Planned |
| 9 | AI security | 19 | Planned |
| 10 | Governance, privacy and third-party risk | 02, 03, 04 | Planned |
| 11 | Data security and cryptography | 10 | Planned |
| 12 | Resilience and recovery | 16 | Planned |
| 13 | Threat intelligence and hunting | 14 | Planned |
| 14 | Insider risk, OT/IoT, awareness and workforce | 17, 18, 20 | Planned |
| 15 | Leadership capstone | 01 | Planned |

---

### Phase 0 — Foundation

**Objective:** Define the company, the standards and the lab before building anything.

**Delivered:** company profile and IT environment, documentation standard, lab architecture, scenario design, program charters, NICE coverage matrix, this roadmap.

### Phase 1 — Build the company

**Objective:** Orvessa exists as code and can be created or destroyed per zone with one command.

**Deliverables:**
- AWS Organization, accounts, budgets and guardrails in Terraform
- Packer images for Windows Server 2016/2022, Windows 10/11 and Linux
- Zone A, Zone B and Zone C infrastructure in Terraform; configuration in Ansible
- Synthetic HR dataset and population of AD and Entra ID
- User activity simulation
- Seeded conditions SC-01 to SC-37 built in
- Repository checks in CI: secret scanning, Terraform validation, Markdown link checking

**Exit criteria:** each zone builds from empty to working in under 90 minutes; a teardown leaves zero running cost except snapshots.

### Phase 2 — Initial assessment (first 90 days)

**Objective:** An evidence-based view of Orvessa's security posture and a roadmap the board can fund.

**Deliverables:** business context and crown-jewel analysis; external attack surface inventory; internal asset discovery reconciled against IT's records; AD and Entra ID attack-path analysis; cloud posture review; telemetry coverage map against ATT&CK; NIST CSF 2.0 current profile; CIS Controls v8.1 scoring; threat profile; findings register; initial risk register; 18-month roadmap; board briefing.

**Exit criteria:** every finding has evidence; reconciliation against the scenario design shows the discovery rate and explains each miss.

### Phase 3 — Security baseline

**Objective:** The basics in place everywhere, with Sendera brought from zero to a defined baseline.

**Deliverables:** CIS Benchmark hardening as code with drift detection; LAPS; patch management with SLAs; EDR rollout to 100% of supported devices; removal of legacy protocols; email authentication with DMARC enforcement; authenticated vulnerability scanning with prioritisation using CVSS, EPSS and KEV; continuous external attack surface monitoring.

**Exit criteria:** CIS Controls Implementation Group 1 fully met in all zones, with validation evidence.

### Phase 4 — Security operations and detection

**Objective:** A working SOC that detects the techniques most relevant to Orvessa.

**Deliverables:** log onboarding standard; Elastic Security SIEM and Elastic Defend EDR; detection-as-code repository with tests in CI; ATT&CK coverage map; triage runbooks and severity model; SOAR enrichment and containment playbooks; SOC metrics.

**Exit criteria:** detections for the priority techniques from the Phase 2 threat profile fire in validation tests, with measured time to detect.

### Phase 5 — Identity and access

**Objective:** Identity is no longer the easiest path to Tier 0.

**Deliverables:** AD tiering and privileged access workstations; phishing-resistant MFA for administrators; conditional access baseline; just-in-time privileged access; joiner-mover-leaver automation; access reviews; non-human identity and secrets programme; help desk verification procedure; AD CS hardening; identity threat detection; zero trust target architecture.

**Exit criteria:** every Phase 2 identity attack path is closed and re-tested.

### Phase 6 — Offensive security and purple teaming

**Objective:** Independent testing of the improved estate, reported to professional standard.

**Deliverables:** rules of engagement; external, internal/AD, Entra ID, cloud and web/API penetration tests; adversary emulation plan for a named threat actor; red team operation; purple team exercises feeding new detections; reports with retest results.

**Exit criteria:** every finding has a retest result; every purple team gap has a detection or an accepted risk.

### Phase 7 — Incident response and forensics

**Objective:** Orvessa can handle a serious incident and prove it.

**Deliverables:** IR plan and severity matrix; playbooks; three full incidents (ransomware entering through Sendera, adversary-in-the-middle phishing leading to business email compromise, leaked CI secret leading to AWS compromise) with timelines, disk, memory and cloud forensics, chain of custody and post-incident reviews; regulatory notification decision trees; executive tabletop exercise.

**Exit criteria:** each incident report meets the regulatory notification timelines that apply to it.

### Phase 8 — Cloud and application security

**Objective:** OrvessaPay is secure by design and by pipeline.

**Deliverables:** landing zone guardrails; CSPM against the CIS AWS Foundations Benchmark; IAM privilege-escalation path removal; policy-as-code; Kubernetes security and runtime detection; secure SDLC standard; threat models; CI pipeline with SAST, SCA, secrets, IaC and container scanning; API testing against the OWASP API Security Top 10; SBOM, provenance and artifact signing.

**Exit criteria:** no critical cloud posture findings; pipeline blocks a planted vulnerable change.

### Phase 9 — AI security

**Objective:** Orvessa's AI use is governed and its AI systems resist attack.

**Deliverables:** AI policy and inventory aligned to ISO/IEC 42001 and NIST AI RMF; risk assessment and DPIA of the support assistant; LLM red team against the OWASP Top 10 for LLM Applications and MITRE ATLAS; guardrails and monitoring; employee AI use policy.

**Exit criteria:** prompt injection test suite passes against the hardened assistant.

### Phase 10 — Governance, privacy and third-party risk

**Objective:** One management system that ties every program together and satisfies regulators.

**Deliverables:** Group-wide ISMS and Statement of Applicability; policy framework; risk register and exception process; regulatory obligations register; PCI DSS scoping; internal audit programme; continuous control monitoring; vendor risk programme and DORA register of information; Sendera M&A due diligence report; privacy records, DPIAs and breach notification procedures.

**Exit criteria:** internal audit of the ISMS completed with findings tracked to closure.

### Phase 11 — Data security and cryptography

**Deliverables:** classification scheme; DLP policies; cloud data store review; encryption and key management standard; PKI design and certificate lifecycle; cryptographic inventory and post-quantum migration plan; database security.

### Phase 12 — Resilience and recovery

**Deliverables:** business impact analysis; BC/DR plans; immutable backup design; recorded restore tests; ransomware recovery runbook including AD forest recovery; failover testing.

### Phase 13 — Threat intelligence and hunting

**Deliverables:** priority intelligence requirements; threat actor profiles; OpenCTI platform with feeds; intelligence-led hunts; threat landscape briefings.

### Phase 14 — Insider risk, OT/IoT, awareness and workforce

**Deliverables:** insider risk programme and detections; OT/IoT inventory, segmentation and monitoring; role-based training curriculum; phishing simulation programme; security workforce plan and skills matrix.

### Phase 15 — Leadership capstone

**Deliverables:** three-year security strategy; operating model; budget and investment case with FAIR quantification; KPI/KRI framework; board pack; CSF 2.0 reassessment showing current profile against the Phase 2 baseline.
