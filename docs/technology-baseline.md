# Technology Baseline

## Policy

| Rule | Detail |
|---|---|
| Current by default | Core platforms (servers, endpoints, identity, cloud, Kubernetes, databases, security tooling) run the newest vendor-supported release when their phase is built |
| Legacy where it is the point | Legacy appears where real organisations still carry it and where handling it is the skill being shown: applications that force NTLM, old protocol settings left enabled, overdue patches, forgotten accounts, and simulated OT, IoT and appliance devices running end-of-life firmware |
| No end-of-life general-purpose operating systems | Unsupported Windows or Linux releases are not built; their risk is shown through the containment standard in program 07 instead |
| Pinned and updated | Versions are pinned in code; Renovate opens weekly update pull requests for Terraform providers, container images, packages and GitHub Actions. Every action the workflows run, and every action those call, is locked to one commit in [`actions.lock`](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/actions.lock) |
| Standards reviewed each release | Framework versions in the table below are checked at every release, and mappings are updated when a new version is published |
| Previews only by exception | Preview features are used only when a scenario is about them, and are labelled as preview |

## Platforms

| Component | Baseline |
|---|---|
| Windows servers and domain controllers | Windows Server 2025, current cumulative update except where a scenario requires an overdue patch level |
| Active Directory | Windows Server 2025 forest and domain functional level, with delegated Managed Service Accounts available |
| Windows endpoints | Windows 11 Enterprise, current feature update |
| Linux servers | Red Hat Enterprise Linux 10 and Ubuntu 26.04 LTS |
| Hybrid identity | Entra Connect Sync as found in Zone A, migrated to Entra Cloud Sync in program 06 |
| Cloud identity and productivity | Microsoft Entra ID and Microsoft 365, current service |
| Kubernetes | Amazon EKS on the newest version in standard support, with EKS Pod Identity |
| Databases | PostgreSQL 18 on Amazon RDS; Azure SQL Database; SQL Server 2025, current cumulative update, for the Sendera loan system |
| Application runtimes | .NET 10 LTS, Python 3.14, Go 1.27, Java 25 and Node.js 26, pinned per component |
| SIEM and EDR | Elastic Stack 9.x with Elastic Defend; Microsoft Sentinel and Defender XDR, current service |
| Mobile | Android emulator on the newest stable API level |
| Infrastructure as code | Terraform 1.17 with the AWS 6, AzureRM 5, AzureAD 3 and AzAPI 2 providers; Packer 1.16 with the Amazon, VMware and Windows Update plugins; Ansible, current stable release. Exact versions are pinned in the workflows and templates |
| Infrastructure checks | TFLint, Checkov with a custom lab safety check, ShellCheck and PSScriptAnalyzer, run in CI on every change |
| Documentation site | Zensical, the maintained successor to Material for MkDocs (which reaches end of life in May 2027), reading `mkdocs.yml` |

## Standards and frameworks

| Area | Version used |
|---|---|
| Cybersecurity framework | NIST CSF 2.0 |
| Incident response | NIST SP 800-61 Rev. 3 |
| Security controls | NIST SP 800-53 Rev. 5, CIS Controls v8.1, CIS Benchmarks current per platform |
| Adversary behaviour | MITRE ATT&CK v20 or later, including Detection Strategies and Analytics; MITRE ATLAS |
| Workforce | NICE Framework, current components (42 work roles) |
| Information security management | ISO/IEC 27001:2022 |
| AI management | ISO/IEC 42001:2023, NIST AI RMF 1.0, EU AI Act |
| Payments | PCI DSS v4.0.1, PCI PIN Security, SWIFT CSCF current year |
| Web and API security | OWASP Top 10:2025, OWASP API Security Top 10, OWASP ASVS 5.0 |
| Mobile security | OWASP MASVS v2 and MASTG |
| AI application security | OWASP Top 10 for LLM Applications 2026, OWASP Top 10 for Agentic Applications 2026 |
| Vulnerability scoring | CVSS v4.0, EPSS current model, CISA KEV, CISA SSVC |
| Software supply chain | SLSA v1.2 with its Source and Build tracks, CycloneDX 1.6 or later, OpenSSF Scorecard |
| Cryptography | FIPS 203, 204 and 205 for post-quantum algorithms |
| Zero trust | NIST SP 800-207, CISA Zero Trust Maturity Model 2.0 |
| OT security | NIST SP 800-82 Rev. 3, IEC 62443 |
