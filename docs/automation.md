# Automation

Anything done more than twice is automated. Automation is part of the evidence: it shows the work can be repeated, scaled and verified.

| Area | What is automated | How | Phase |
|---|---|---|---|
| Repository | Catalog-driven docs, generated-file check, link check, secret scanning | `tools/build_catalog.py`, GitHub Actions, lychee, Gitleaks | 0 |
| Documentation site | Repository published as a searchable site | `tools/build_site.py` and Zensical (the maintained successor to Material for MkDocs), built in strict mode and deployed to GitHub Pages by GitHub Actions | 0 |
| Dependency currency | Pinned versions of providers, images, packages and actions kept current | Renovate weekly pull requests | 0 |
| Workflow supply chain | Actions run only at the commits recorded in GitHub's workflow lockfile; a check on every push fails when a workflow and the lockfile differ or a locked version has moved | `gh actions-lock`, kept current by Renovate | 0 |
| Market coverage | Compare program coverage with published role requirements at each release | `tools/market_coverage.py` with `catalog/skills.yaml` | 0 |
| Releases | GitHub release and tag published with notes and the one-page overview PDF when a new release folder reaches main | `tools/build_release_overview.py` and the release workflow | 0 |
| Progress tracking | Program status and README progress derived from each deliverable's status and evidence link | `tools/build_catalog.py` | 0 |
| Infrastructure | Each zone built and destroyed with one command | Terraform per zone run by [`deploy.py`](../lab/infrastructure/deploy.py) for the foundation, [Packer images](../lab/images/README.md) built through Session Manager, Ansible, GitHub Actions with OIDC to AWS and Azure | 1 |
| Population | 3,400 Group and 180 Sendera identities, groups, service accounts and app registrations | Synthetic HR dataset generator feeding the joiner-mover-leaver automation | 1 |
| Activity | Logons, file access, email, browsing and admin activity so telemetry looks like a working company | [Deterministic daily schedule](../lab/activity/README.md) acted out by PowerShell and Playwright agents and checked against the systems' own logs; Microsoft Graph follows with Microsoft 365 | 1 |
| Blind seeding | Random selection of variant conditions with a published seed hash | [Seeding workflow](../lab/seeding/README.md) that seals the seed and commits the hash as a numbered record | 1 |
| Discovery | Attack surface, asset, identity and cloud discovery rerun and diffed | Scheduled pipeline running subfinder, httpx, nuclei, runZero, BloodHound collectors, Prowler and ScubaGear | 2 |
| Hardening | Baselines applied and drift reported nightly | Ansible with CIS roles, scheduled runs | 3 |
| Vulnerability prioritisation | Findings enriched with EPSS and KEV and routed to owners | DefectDojo with enrichment jobs | 3 |
| Detection engineering | Rule linting, conversion to three SIEM languages, replay of attack telemetry, alert assertion | pySigma in CI, recorded datasets, Atomic Red Team in the lab | 4 |
| Response | Enrichment, user disablement, host isolation, evidence collection | Shuffle playbooks, Sentinel playbooks, Velociraptor hunts | 4–5 |
| Identity | Joiners, movers and leavers; attack-path regression | Provisioning scripts; scheduled BloodHound comparison | 6 |
| Adversary emulation | Emulation plans replayed after every fix | MITRE Caldera operations | 7 |
| Pipeline security | Every pull request scanned; releases signed with SBOM and provenance | Semgrep, CodeQL, Trivy, OSV-Scanner, Cosign, SLSA generator | 8 |
| Cloud posture | Policy-as-code gates and scheduled posture scans | Checkov, OPA Conftest, Prowler, Azure Policy | 8 |
| AI security | Adversarial test suite on every change to the assistant | promptfoo and garak in CI | 9 |
| Compliance evidence | Configuration evidence collected and attached to controls | Collectors posting to CISO Assistant; OSCAL catalogues with Compliance Trestle | 10 |
| Recovery | Scheduled restore tests with measured time to recover | AWS Backup restore jobs and scripted validation | 12 |
| Intelligence | Feed ingestion, enrichment and indicator push to the SIEM | OpenCTI connectors | 13 |
| Reporting | Reports and board packs rendered from structured findings and metrics | Findings and metrics as YAML, rendered with Pandoc | 2 onwards |
| Cost | Nightly stop, budget alerts, spending guardrails, cost per phase | AWS Instance Scheduler; organization, per-account and Azure budgets; service control policy limits on regions, instance sizes and fixed-cost networking; Cost Explorer API report | 1 |
| Safety | Builds blocked if any resource accepts ingress from the whole internet | Custom Checkov check `CKV_ORV_1` in the [infrastructure workflow](../lab/infrastructure/README.md#checks); it can never be accepted in the scanner baseline | 1 |
