# Orvessa Financial Group — IT Environment (as documented by IT)

This is the environment as Orvessa's IT department described it at the start of the engagement. The [initial assessment](../programs/00-initial-assessment/README.md) tests every statement here against evidence.

## Maturity zones

The Group runs four environments at very different maturity levels. Together they cover the range a security professional meets in practice: building controls from nothing, fixing a mature estate with gaps, securing a cloud-native product, and running a regulated subsidiary on a different cloud and security stack.

| Zone | Environment | Maturity | Security work it demands |
|---|---|---|---|
| A | Orvessa Group corporate, payments and data centre | Mature on paper, gaps in practice | Assess, find what the baseline misses, advance to target state |
| B | Sendera Microlend (acquired 2026) | Minimal controls | Build a security baseline from zero, integrate safely |
| C | OrvessaPay digital platform on AWS | Modern, fast-moving, cloud-native | Cloud, application, mobile, supply chain, fraud and AI security |
| D | Orvessa Europe B.V. on Microsoft Azure | Cloud-first, regulated, Microsoft security stack | DORA compliance, Azure security, SIEM federation across two platforms |

## Zone A — Orvessa Group

| Area | Stated state |
|---|---|
| Directory | Active Directory forest `corp.orvessa.internal`, two domain controllers at Cyberjaya, one at Johor Bahru |
| Cloud identity | Entra ID tenant synchronised from AD with Entra Connect Sync; password hash sync enabled |
| MFA | Enforced for all users through Microsoft Authenticator push notifications with number matching |
| Productivity | Microsoft 365: Exchange Online, SharePoint, Teams |
| Endpoints | ~3,600 Windows 11 laptops managed by Intune; EDR deployed "on all devices"; Android phones for staff with Microsoft 365 access |
| Servers | ~420 Windows Server 2025 and RHEL 10 servers, including a legacy reconciliation application that still requires NTLM |
| Network | Core and branch firewalls; CDE separated from the corporate network by firewall rules; remote access VPN with MFA |
| Email | Exchange Online with SPF and DKIM configured |
| PKI | Enterprise root and issuing CA on AD Certificate Services |
| Logging | Elastic SIEM receives domain controller, firewall, VPN and EDR logs |
| Vulnerability management | Quarterly authenticated scans of servers |
| Backup | Nightly backups of all servers to a backup server at Cyberjaya with copy to Johor Bahru |
| Testing | Annual external penetration test of internet-facing systems |
| Privileged access | Domain administrators use named admin accounts |
| Vendors | Payment terminal vendor and core banking vendor have remote access through a jump host |
| Building systems | Building management system, CCTV and door access control at HQ managed by a facilities contractor |

## Zone B — Sendera Microlend

| Area | Stated state |
|---|---|
| Directory | Single AD domain `sendera.local` on Windows Server 2025, two-way trust with `corp.orvessa.internal` established for migration |
| Endpoints | ~200 Windows 11 desktops, unmanaged and months behind on updates; built-in antivirus only; users are local administrators |
| Servers | 14 servers including the loan management system, a file server and a remote access gateway |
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
| Mobile | Android and iOS apps; Android is the larger user base |
| Web | Merchant dashboard for payment requests, refunds and payouts; staff back-office console for customer support, KYC review and fraud operations |
| Analytics | Fraud and finance analytics in BigQuery on Google Cloud, fed daily from the ledger |
| Customer identity | Customer login with password and SMS one-time passcode |
| APIs | Public REST API for the mobile app and merchant integrations behind an API gateway and WAF |
| Fraud | Rules-based transaction limits in the ledger service |
| AI | Customer support assistant built on a hosted large language model with tool access to account lookup and refunds |
| Security tooling | Dependency alerts enabled in GitHub; WAF managed rules |
| Logging | CloudTrail enabled in production |

## Zone D — Orvessa Europe B.V.

| Area | Stated state |
|---|---|
| Hosting | Azure subscription in Sweden Central, inside the EU, under the Group Entra ID tenant |
| Platform | Settlement service on Azure App Service, Azure SQL Database, Azure Key Vault, Storage accounts for settlement files |
| Identity | Group Entra ID tenant; European staff and two external contractors as guest users |
| Security tooling | Microsoft Defender for Cloud (foundational posture), Microsoft Sentinel workspace run by the European IT lead |
| Logging | Azure activity logs into Sentinel |
| Compliance | DORA programme started; register of information for ICT third parties in progress |
