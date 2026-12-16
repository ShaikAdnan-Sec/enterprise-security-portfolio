# Orvessa Financial Group — Company Profile

> Orvessa Financial Group is a fictional company created for this portfolio. Every person, system and figure in this repository is invented.

| Field | Value |
|---|---|
| Legal entity | Orvessa Financial Group Berhad |
| Founded | 2009 |
| Headquarters | Kuala Lumpur, Malaysia |
| Employees | ~3,400 (Group), plus ~180 at Sendera Microlend |
| Annual revenue | MYR 2.1 billion |
| Customers | ~62,000 merchants, ~4.2 million OrvessaPay users |
| Document owner | Office of the CISO |
| Version | 1.0 |

## 1. Business lines

| Business line | What it does | Why it matters for security |
|---|---|---|
| Merchant Payments | Card acquiring, payment gateway and ~60,000 POS terminals for merchants in Malaysia and Singapore | PCI DSS Level 1 service provider; the payment switch is the most regulated system in the Group |
| OrvessaPay | Consumer e-wallet and buy-now-pay-later app | Account takeover and fraud target; cloud-native; customer identity at scale |
| SME Lending | Digital working-capital loans with an automated credit decision engine | Credit bureau data, model integrity, loan disbursement fraud |
| Orvessa Europe B.V. | EU payment institution in Amsterdam handling cross-border merchant settlement, hosted on Microsoft Azure | Brings GDPR and DORA obligations, a second cloud and a second SIEM |
| Sendera Microlend Sdn Bhd | Micro-loans to rural businesses in Sarawak; acquired August 2026 | Low security maturity, connected to Group IT by a domain trust |

## 2. Locations

| Site | Function |
|---|---|
| Kuala Lumpur HQ | Executive, Finance, Risk, Product, Engineering, Security |
| Cyberjaya data centre | Primary on-premises data centre: payment switch, Active Directory, core databases |
| Johor Bahru | Disaster recovery site |
| Singapore | Regional sales and merchant support |
| Amsterdam | Orvessa Europe B.V. operations and settlement |
| Kuching | Sendera Microlend head office and branch network |
| 14 service centres | Merchant onboarding and terminal support across Malaysia |
| AWS Asia Pacific (Malaysia) | OrvessaPay platform, data analytics, customer-facing APIs |
| Microsoft Azure Sweden Central | Orvessa Europe B.V. settlement platform |

## 3. Crown jewels

| ID | Asset | Owner | Impact if compromised |
|---|---|---|---|
| CJ-01 | Cardholder data environment and payment switch | Head of Payments Technology | Card fraud, PCI DSS breach, loss of acquiring licence |
| CJ-02 | OrvessaPay wallet ledger and customer accounts | Head of OrvessaPay | Direct financial loss, mass account takeover |
| CJ-03 | Active Directory and Entra ID (Tier 0) | Head of IT Infrastructure | Total compromise of every other asset |
| CJ-04 | Settlement and treasury systems | Group CFO | Fraudulent fund transfers |
| CJ-05 | Lending decision engine and credit data | Head of SME Lending | Manipulated credit decisions, regulated data exposure |
| CJ-06 | Source code and CI/CD pipelines | CTO | Supply chain compromise of customer-facing apps |
| CJ-07 | Customer personal data (KYC documents, identity numbers) | Data Protection Officer | Regulatory penalties, customer harm |

## 4. Regulatory and contractual obligations

| Obligation | Applies to | Key security impact |
|---|---|---|
| Bank Negara Malaysia — Risk Management in Technology (RMiT) | Group (Malaysia) | Technology risk governance, cyber resilience, incident reporting to BNM |
| BNM policy documents on electronic money and electronic KYC | OrvessaPay (licensed e-money issuer) | Wallet security, customer authentication, identity verification controls |
| Cyber Security Act 2024 (Act 854) | Payment switch, designated national critical information infrastructure by the finance sector lead | Code of practice compliance, risk assessments, audits, incident notification to NACSA |
| Personal Data Protection Act 2010 (as amended 2024) | Malaysian operations | Data breach notification, data protection officer, cross-border transfers |
| PCI DSS v4.0.1 | Merchant Payments, OrvessaPay card top-ups | CDE scoping, segmentation, annual assessment by a QSA |
| PCI PIN Security | POS terminal fleet | Key injection, key management and terminal PIN handling |
| SWIFT Customer Security Programme | Group treasury (connects through a service bureau) | Mandatory CSCF controls and annual attestation |
| MAS Notices on Technology Risk Management (FSM-N13) and Cyber Hygiene (FSM-N14), plus MAS TRM Guidelines | Singapore payment services licensee | Mandatory cyber hygiene controls, incident reporting to MAS |
| GDPR | Orvessa Europe B.V. | Lawful processing, DPIAs, 72-hour breach notification |
| DORA | Orvessa Europe B.V. (payment institution) | ICT risk framework, major ICT incident reporting, register of information for ICT third parties, resilience testing. DORA is lex specialis to NIS2 for financial entities, so it replaces NIS2's risk management and reporting duties |
| ISO/IEC 27001:2022 | Merchant Payments only (current certification scope) | Group-wide extension is a board objective |

## 5. Risk appetite

| Risk area | Appetite | Statement |
|---|---|---|
| Compromise of CJ-01 to CJ-04 | Zero | No accepted risk that could lead to compromise of payment, wallet, identity or treasury systems |
| Customer personal data exposure | Low | Exceptions require CRO approval and compensating controls |
| Regulatory non-compliance | Low | Gaps must have a funded remediation plan with a committed date |
| Availability of the payment switch | Low | RTO 2 hours, RPO 5 minutes |
| Availability of internal productivity systems | Moderate | RTO 24 hours |
| Adoption of new technology (including AI) | Moderate | Permitted after security and privacy review |

## 6. Organisation

```mermaid
graph TD
    Board[Board of Directors] --> BRMC[Board Risk Management Committee]
    Board --> CEO[Group CEO]
    CEO --> CRO[Chief Risk Officer]
    CEO --> CTO[Chief Technology Officer]
    CEO --> CFO[Chief Financial Officer]
    CEO --> COO[Chief Operating Officer]
    CRO --> CISO[Chief Information Security Officer]
    CRO --> DPO[Data Protection Officer]
    CRO --> IA[Internal Audit — dotted line to BRMC]
    CTO --> ITI[IT Infrastructure & Operations]
    CTO --> ENG[Engineering — Payments, OrvessaPay, Lending]
    CTO --> SD[IT Service Desk]
    COO --> HR[Human Resources]
    COO --> PROC[Procurement & Vendor Management]
    CISO --> GRC[GRC — 3]
    CISO --> SOC[Security Operations — 6]
    CISO --> SE[Security Engineering — 3]
    CISO --> AS[Application Security — 1]
```

The CISO reports to the Chief Risk Officer, keeping security independent of IT delivery. Identity administration sits with IT Infrastructure, not with the security team. The SOC works business hours, and a managed security service provider covers nights and weekends.

## 7. Engagement context

The portfolio author joins Orvessa in December 2026 as a senior security hire reporting to the CISO. The mandate from the CISO and the Board Risk Management Committee is:

1. Establish an independent, evidence-based view of the Group's security posture within 90 days, including Sendera Microlend and Orvessa Europe.
2. Deliver a prioritised security roadmap that the board can fund.
3. Lead its execution across every security function.

## 8. Threat profile summary

| Threat | Relevance to Orvessa |
|---|---|
| Ransomware and data extortion groups | Payment downtime and data leak extortion; Sendera's weaker estate is the likely entry point |
| Social-engineering intrusion sets targeting help desks and identity providers | MFA reset and SIM swap attacks against staff with privileged access |
| State-linked groups pursuing financial theft | Treasury and settlement systems, as seen in attacks attributed to Lazarus Group against financial institutions |
| Fraud rings | Credential stuffing and account takeover against OrvessaPay customers |
| Malicious or negligent insiders | Access to card data, credit data and customer records |
| Third-party compromise | Vendors with remote access, software supply chain dependencies |

Full actor profiles, techniques and intelligence requirements are maintained in [programs/14-threat-intelligence](../programs/14-threat-intelligence/README.md).
