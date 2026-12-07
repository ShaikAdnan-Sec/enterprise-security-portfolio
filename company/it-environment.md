# Orvessa Financial Group — IT Environment (as documented by IT)

This is the environment as Orvessa's IT department described it at the start of the engagement. The [initial assessment](../programs/00-initial-assessment/) tests every statement here against evidence.

## Maturity zones

The Group runs three environments at very different maturity levels. Together they cover the full range a security professional meets in practice: building controls from nothing, fixing a mature estate that has gaps, and securing a modern cloud-native product.

| Zone | Environment | Maturity | Security work it demands |
|---|---|---|---|
| A | Orvessa Group corporate and payments | Mature on paper, gaps in practice | Assess, find what the baseline misses, advance to target state |
| B | Sendera Microlend (acquired) | Minimal controls | Build a security baseline from zero, integrate safely |
| C | OrvessaPay digital platform | Modern, fast-moving, cloud-native | Cloud, application, supply chain and AI security |

## Zone A — Orvessa Group

| Area | Stated state |
|---|---|
| Directory | Active Directory forest `corp.orvessa.internal`, two domain controllers at Cyberjaya, one at Johor Bahru |
| Cloud identity | Entra ID tenant synchronised from AD with Entra Connect; password hash sync enabled |
| MFA | Enforced for all users through Microsoft Authenticator push notifications |
| Endpoints | ~3,600 Windows 11 laptops managed by Intune; EDR deployed "on all devices" |
| Servers | ~420 Windows Server 2019/2022 and RHEL 9 servers |
| Network | Core and branch firewalls; CDE separated from corporate network by firewall rules; remote access VPN with MFA |
| Email | Exchange Online with SPF and DKIM configured |
| PKI | Enterprise root and issuing CA on AD Certificate Services |
| Logging | Elastic SIEM receives domain controller, firewall, VPN and EDR logs |
| Vulnerability management | Quarterly authenticated scans of servers |
| Backup | Nightly backups of all servers to a backup server at Cyberjaya with copy to Johor Bahru |
| Testing | Annual external penetration test of internet-facing systems |
| Privileged access | Domain administrators use named admin accounts |
| Vendors | Payment terminal vendor and core banking vendor have remote access through a jump host |
| Building systems | Building management system and CCTV at HQ managed by facilities contractor |

## Zone B — Sendera Microlend

| Area | Stated state |
|---|---|
| Directory | Single AD domain `sendera.local` on Windows Server 2016, two-way trust with `corp.orvessa.internal` established for migration |
| Endpoints | ~200 Windows 10 and 11 desktops; built-in antivirus |
| Servers | 14 servers including loan management system, file server and a remote access gateway |
| Network | Single flat network per branch; site-to-site VPN to Kuching head office |
| Remote access | Vendor-supplied VPN appliance; RDP used by the loan system vendor |
| Logging | Local event logs only |
| Patching | Manual, performed by a two-person IT team |
| Backup | Weekly backup to a NAS in the head office |
| Policies | Inherited employee handbook; no information security policy |

## Zone C — OrvessaPay

| Area | Stated state |
|---|---|
| Hosting | AWS Organizations with production, staging and shared-services accounts in the Malaysia region |
| Compute | Amazon EKS running ~40 microservices; serverless functions for notifications |
| Data | Amazon RDS PostgreSQL for ledger and accounts; S3 for KYC document storage |
| Delivery | GitHub repositories with GitHub Actions deploying through Terraform and Helm |
| Customer identity | Customer login with password and SMS one-time passcode |
| APIs | Public REST API for the mobile app and merchant integrations behind an API gateway and WAF |
| AI | Customer support assistant built on a hosted large language model with tool access to account lookup |
| Security tooling | Dependency alerts enabled in GitHub; WAF managed rules |
| Logging | CloudTrail enabled in production |
