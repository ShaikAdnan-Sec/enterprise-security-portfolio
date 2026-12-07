# Tooling Strategy

## Principles

1. **Concepts before products.** Every capability is built so the mechanism is visible: what data it needs, how it decides, how it fails. That knowledge transfers to any vendor.
2. **Open source where it teaches the mechanism.** Elastic, Zeek, Velociraptor, OpenCTI and similar tools expose how the capability works and cost nothing to run.
3. **Market-leading products where employers ask for the product itself.** Microsoft Sentinel, Defender XDR, Entra ID and Splunk query skills are requested by name in job postings, so they are used for real, not described.
4. **Portability is proven, not claimed.** Detections are written once in Sigma and converted to Elastic, Sentinel KQL and Splunk SPL, with tests in all three.

## Capability map

| Capability | Built with | Also demonstrated | Common commercial equivalents |
|---|---|---|---|
| SIEM | Elastic Security | Microsoft Sentinel (Zone D), Splunk (detection portability) | Splunk Enterprise Security, Google SecOps, CrowdStrike Falcon Next-Gen SIEM, Palo Alto Cortex XSIAM |
| EDR / XDR | Elastic Defend | Microsoft Defender for Business in the Defender XDR portal | CrowdStrike Falcon, SentinelOne Singularity, Palo Alto Cortex XDR |
| SOAR | Shuffle | Sentinel playbooks (Logic Apps) | Splunk SOAR, Palo Alto Cortex XSOAR, Tines, Torq |
| Network detection | Zeek, Suricata | — | Corelight, Vectra, Darktrace, ExtraHop |
| Firewall and segmentation | OPNsense, cloud security groups, NSGs | Azure Firewall policy design | Palo Alto Networks, Fortinet, Check Point |
| Zero trust access | Cloudflare Zero Trust | Entra conditional access | Zscaler, Netskope |
| Attack surface management | subfinder, amass, httpx, nuclei, runZero | — | Microsoft Defender EASM, Palo Alto Cortex Xpanse, CrowdStrike Falcon Surface |
| Vulnerability management | Greenbone OpenVAS, Trivy, DefectDojo | EPSS, KEV, SSVC prioritisation | Tenable, Qualys, Rapid7 |
| Cloud security (CNAPP) | Prowler, Steampipe, Checkov, Kyverno, Falco | Defender for Cloud, AWS Security Hub, GuardDuty | Wiz, Prisma Cloud, Orca |
| Identity and PAM | Entra ID, AD, Teleport, Windows LAPS | Entra PIM | CyberArk, BeyondTrust, Delinea, SailPoint |
| Secrets management | OpenBao | AWS Secrets Manager, Azure Key Vault | HashiCorp Vault, CyberArk Conjur |
| Customer identity | Keycloak | — | Okta Customer Identity, Ping Identity |
| GRC | CISO Assistant, Compliance Trestle (OSCAL) | — | ServiceNow IRM, Archer, OneTrust, Vanta, Drata |
| Threat intelligence platform | OpenCTI | MISP | Recorded Future, Anomali, ThreatConnect |
| DFIR | Velociraptor, Volatility 3, Plaso, Timesketch, DFIR-IRIS | Microsoft-Extractor-Suite | CrowdStrike Falcon Forensics, Magnet AXIOM, OpenText EnCase |
| Breach and attack simulation | MITRE Caldera, Atomic Red Team | — | AttackIQ, SafeBreach, Picus |
| SAST / SCA | Semgrep CE, CodeQL, OSV-Scanner, Trivy | DefectDojo | Checkmarx, Veracode, Snyk, GitHub Advanced Security |
| DAST / API testing | ZAP, Burp Suite Community | — | Burp Suite Professional and Enterprise, Invicti |
| Software supply chain | Syft, Grype, Cosign, SLSA generator, OpenSSF Scorecard, Dependency-Track | — | Chainguard, JFrog Xray, Sonatype |
| Mobile security | MobSF, Frida, objection, jadx | — | NowSecure, Guardsquare |
| AI security | garak, PyRIT, promptfoo, NeMo Guardrails | — | Protect AI, HiddenLayer, Lakera |
| Data security and DLP | Amazon Macie, Microsoft Purview (licensed features) | — | Forcepoint, Netskope DLP, Varonis |
| Fraud detection | Python, scikit-learn, Neo4j | — | Featurespace, Feedzai, SEON |
| Phishing simulation | GoPhish | — | KnowBe4, Proofpoint Security Awareness |
| Backup and recovery | AWS Backup, Azure Backup, restic | — | Veeam, Rubrik, Cohesity |

## Licensed products

| Product | Licences | Used in |
|---|---|---|
| Microsoft 365 Business Premium | A few accounts: finance user, admin, help desk | Conditional access, Intune, Defender for Business, business email compromise case study |
| Microsoft Entra ID P2 | Admin accounts only | PIM, Identity Protection, access reviews |
| Microsoft Sentinel and Defender for Cloud | Pay-as-you-go with ingestion caps | Zone D and Microsoft 365 monitoring |
| Elastic paid features | Time-limited trial, scheduled for the phase that needs them | Features outside the free tier are confirmed before the phase begins |
| Splunk Free | Free licence with a daily ingestion limit | Detection portability tests |
| Burp Suite Professional | Optional, one year | Web and API testing depth in Phases 7 and 8 |

Premium Microsoft features are applied only to licensed accounts. Generated users that are never signed in as people stay unlicensed, and policies that need premium licences are scoped to licensed test accounts, so the lab stays within licence terms.
