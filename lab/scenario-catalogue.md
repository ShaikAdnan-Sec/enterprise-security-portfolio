# Scenario Catalogue

Generated from `catalog/scenarios.yaml`. How the catalogue is used, including blind seeding, is explained in [scenario design](scenario-design.md).

100 conditions: 82 core, 18 variant.

| ID | Zone | Condition | Type | Mode | ATT&CK / ATLAS / OWASP | Found by | Fixed by |
|---|---|---|---|---|---|---|---|
| SC-01 | A | Service accounts with SPNs and weak, non-expiring passwords | Exposure | Core | T1558.003 | 00, 12 | 06 |
| SC-02 | A | Account with Kerberos pre-authentication disabled | Exposure | Variant | T1558.004 | 00, 12 | 06 |
| SC-03 | A | Helpdesk group holds GenericAll on AdminSDHolder, so SDProp gives it control of every protected group, among them one nested into Domain Admins | Exposure | Core | T1098 | 00, 12 | 06 |
| SC-04 | A | AD CS certificate template allowing enrollee-supplied subject with client authentication (ESC1) | Exposure | Core | T1649 | 00, 12 | 06, 10 |
| SC-05 | A | Entra Connect Sync server managed as a Tier 1 server although its connector account has replication rights | Exposure | Core | T1003.006 | 00, 12 | 06 |
| SC-06 | A | Server with unconstrained Kerberos delegation | Exposure | Variant | T1558 | 00, 12 | 06 |
| SC-07 | A, B | LLMNR and NBT-NS enabled; SMB signing not required on member servers | Exposure | Core | T1557.001 | 00, 12 | 07 |
| SC-08 | A | MFA by push notification only, including for administrators; no token protection — *Safe build: Adversary-in-the-middle phishing runs only against lab tenant accounts on a lab-owned domain* | Exposure | Core | T1557, T1539 | 00, 12 | 06 |
| SC-09 | A | Legacy authentication exception left in place for a shared service mailbox | Exposure | Variant | T1078.004 | 00 | 06 |
| SC-10 | A | Help desk resets MFA methods on a phone call with no identity verification | Process | Core | T1684.001 | 00, 12 | 06 |
| SC-11 | A | App registration with Mail.Read application permission and a client secret with no expiry | Exposure | Core | T1528 | 00, 12 | 06, 08 |
| SC-12 | A | Leaver accounts remain enabled for months after departure | Process | Variant | T1078.002 | 00 | 06 |
| SC-13 | A | File shares with customer exports readable by Domain Users | Exposure | Core | T1039 | 00, 10 | 10 |
| SC-14 | A | Jump host allows any source on the corporate network to reach the CDE | Exposure | Core | T1021 | 00, 12 | 05, 07 |
| SC-15 | A | Vendor remote access through one shared account on the jump host, no session recording | Exposure | Core | T1199 | 00, 03 | 03, 06 |
| SC-16 | A | Building management system on the corporate VLAN with default credentials | Exposure | Core | T1078.001 | 00, 18 | 18 |
| SC-17 | A | DMARC published with policy none | Exposure | Variant | T1566 | 00 | 07 |
| SC-18 | A | Backup server joined to the domain, same admin credentials, no immutable copy | Exposure | Core | T1490 | 00, 16 | 16 |
| SC-19 | A | EDR missing on ~8% of devices, including two servers | Visibility | Core | — | 00, 11 | 07, 13 |
| SC-20 | A | SIEM ingests many sources but active detections cover a small share of relevant techniques | Visibility | Core | — | 00, 13 | 13 |
| SC-21 | A | ISO 27001 certification covers Merchant Payments only, while policies claim Group-wide coverage | Process | Core | — | 00, 02 | 02 |
| SC-22 | B | Two-way forest trust with SID filtering disabled | Exposure | Core | T1482, T1134.005 | 00, 12 | 05, 06 |
| SC-23 | B | Same local administrator password on every machine; no LAPS | Exposure | Core | T1078.003, T1550.002 | 00, 12 | 06, 07 |
| SC-24 | B | Group Policy Preferences file in SYSVOL containing a password | Exposure | Core | T1552.006 | 00, 12 | 07 |
| SC-25 | B | Windows 11 desktops and Windows Server 2025 servers months behind on cumulative updates, with no update management | Exposure | Core | T1068 | 00, 11 | 07 |
| SC-26 | B | Internet-facing remote access gateway with a known exploitable vulnerability — *Safe build: Reachable only from lab-allowlisted addresses; never open to the real internet* | Exposure | Core | T1190, T1133 | 00, 11, 12 | 07, 11 |
| SC-27 | B | No central logging, no EDR | Visibility | Core | — | 00 | 07, 13 |
| SC-28 | B | Weekly backups on a NAS reachable from every desktop | Exposure | Core | T1486, T1490 | 00, 16 | 16 |
| SC-29 | C | Database credentials and an AWS access key committed to an application repository's history — *Safe build: Exists only in a private repository in the lab GitHub organisation; the key belongs to a sandboxed IAM user with a deny-all boundary outside the scenario* | Exposure | Core | T1552.001 | 00, 09 | 08, 09 |
| SC-30 | C | IAM role able to pass a privileged role to a new Lambda function | Exposure | Core | T1098.003 | 00, 08, 12 | 08 |
| SC-31 | C | S3 bucket with exported KYC documents readable without authentication — *Safe build: Bucket policy limits anonymous reads to lab-allowlisted addresses; documents are synthetic* | Exposure | Core | T1530 | 00, 08 | 08, 10 |
| SC-32 | C | Forgotten sandbox AWS account with no CloudTrail and an old access key | Visibility | Variant | T1562.008 | 00, 08 | 08 |
| SC-33 | C | Kubernetes service account token mounted into a pod with a cluster-admin binding | Exposure | Variant | T1552.007 | 08, 12 | 08 |
| SC-34 | C | Transaction API endpoint returns other customers' records when the ID is changed (BOLA) | Exposure | Core | T1190 | 09, 12 | 09 |
| SC-35 | C | Customer login with SMS one-time passcode and no credential-stuffing protection | Exposure | Core | T1110.004 | 09, 12 | 06, 09, 21 |
| SC-36 | C | Support assistant follows instructions embedded in customer messages | Exposure | Core | AML.T0051, LLM01:2025 | 19 | 19 |
| SC-37 | A, C | Unsanctioned file-sharing SaaS used by teams with company data | Exposure | Variant | T1567.002 | 00, 08 | 08, 10 |
| SC-38 | A | Legacy reconciliation application that requires NTLM and runs under a service account with domain admin rights | Exposure | Core | T1550.002, T1078.002 | 00, 12 | 06, 07 |
| SC-39 | A | Shared admin account on the CDE firewall with no MFA on its management interface | Exposure | Core | T1078 | 00, 12 | 06, 07 |
| SC-40 | A | TLS 1.0 still enabled on the payment gateway and internal certificates using RSA-1024 | Exposure | Variant | — | 10, 11 | 10 |
| SC-41 | A | Customer database without audit logging; DBAs share one login | Visibility | Variant | T1078 | 10, 13 | 10 |
| SC-42 | A | Card numbers in clear text in email and on file shares outside the CDE | Exposure | Core | T1005, T1114 | 02, 10 | 10 |
| SC-43 | A | High phishing susceptibility in finance and customer support teams | Exposure | Core | T1566 | 20 | 20 |
| SC-44 | A | Departing employee with broad SharePoint access and no leaver monitoring | Exposure | Core | T1213, T1567 | 17 | 17 |
| SC-45 | A | Terminal management software from a vendor bundling an outdated vulnerable component | Exposure | Core | T1195.002 | 03, 11 | 03 |
| SC-46 | A | CCTV recorder web interface with outdated firmware — *Safe build: Simulated device on an isolated segment* | Exposure | Core | T1190 | 18, 11 | 18 |
| SC-47 | A | Data centre visitor access not logged or escorted consistently | Process | Core | — | 18 | 18 |
| SC-48 | A | Incident response plan outdated, with wrong contacts and no regulatory notification timelines | Process | Core | — | 00, 15 | 15 |
| SC-49 | A | Risk register stale; risks accepted with no named owner | Process | Core | — | 00, 02 | 02 |
| SC-50 | A | No business impact analysis; stated RTOs have never been tested | Process | Core | — | 00, 16 | 16 |
| SC-51 | A | Threat feeds ingested but no intelligence requirements and no consumer | Process | Core | — | 00, 14 | 14 |
| SC-52 | A | Users allowed to consent to any third-party OAuth application | Exposure | Core | T1528 | 00, 08 | 06, 08 |
| SC-53 | A | Microsoft 365 audit logs on default retention and not forwarded to the SIEM | Visibility | Core | T1114 | 00, 13 | 08, 13 |
| SC-54 | A | Unmanaged personal devices reach Microsoft 365 without device compliance checks | Exposure | Variant | T1078 | 00, 06 | 06 |
| SC-55 | B | Loan management web application vulnerable to SQL injection | Exposure | Core | T1190 | 09, 12 | 09 |
| SC-56 | B | Users are local administrators on their desktops; LSASS protection off | Exposure | Variant | T1003.001 | 00, 12 | 07 |
| SC-57 | B | No information security policy and no security awareness training | Process | Core | — | 00, 02 | 02, 20 |
| SC-58 | B | Loan system vendor connects over RDP with a shared password | Exposure | Core | T1133, T1199 | 00, 03 | 03, 07 |
| SC-59 | C | GitHub Actions workflow runs untrusted pull request code with access to deployment secrets | Exposure | Core | T1195.002 | 09, 12 | 09 |
| SC-60 | C | CI deploys with long-lived AWS keys instead of OIDC federation | Exposure | Core | T1552.001 | 08, 09 | 09 |
| SC-61 | C | Third-party GitHub Actions referenced by tag instead of pinned commit | Exposure | Variant | T1195.001 | 09 | 09 |
| SC-62 | C | Container images running as root with critical vulnerabilities in the base image | Exposure | Core | T1611 | 08, 11 | 08 |
| SC-63 | C | Internal package name not reserved, allowing dependency confusion — *Safe build: Simulated with a private package registry; nothing is published to public registries* | Exposure | Variant | T1195.001 | 09, 03 | 09 |
| SC-64 | C | Mobile app stores session tokens in plain shared preferences and does not pin certificates | Exposure | Core | MASVS-STORAGE-1, MASVS-NETWORK-2 | 22 | 22 |
| SC-65 | C | Third-party API key hard-coded in the Android app | Exposure | Variant | T1552.001 | 22 | 22 |
| SC-66 | C | Wallet top-up promotion can be claimed repeatedly through a race condition | Exposure | Core | Business logic | 21, 12 | 21, 09 |
| SC-67 | C | Account recovery by SMS only, with no device binding, enabling SIM-swap takeover | Exposure | Core | T1451 | 21 | 06, 21 |
| SC-68 | C | No monitoring for money mule patterns in P2P transfers | Process | Core | — | 21 | 21 |
| SC-69 | C | Support assistant can issue refunds without human confirmation | Exposure | Core | LLM06:2025 | 19 | 19 |
| SC-70 | C | Assistant system prompt contains an internal API address and key | Exposure | Core | LLM07:2025 | 19 | 19 |
| SC-71 | C | Assistant retrieval index ingests unvetted documents | Exposure | Variant | LLM08:2025 | 19 | 19 |
| SC-72 | D | Storage account with shared key access and a long-lived SAS token in app configuration — *Safe build: Storage refuses every address outside the lab allowlist, so the token is useless elsewhere; the files are synthetic* | Exposure | Core | T1552.001 | 00, 08 | 08 |
| SC-73 | D | Contractor guest account holds Owner on the production subscription — *Safe build: The guests are outside email addresses that reach the owner's lab mailbox; their sign-in is blocked except during an exercise* | Exposure | Core | T1078.004, T1199 | 00, 08 | 06, 08 |
| SC-74 | D | Network security group allows RDP to a management VM from any address — *Safe build: Rule scoped to lab-allowlisted addresses in the build; reported as written in the scenario* | Exposure | Variant | T1133 | 00, 08 | 08 |
| SC-75 | D | Sentinel receives Azure activity logs but no Entra sign-in or audit logs | Visibility | Core | — | 00, 13 | 13 |
| SC-76 | D | DORA register of information for ICT third parties incomplete | Process | Core | — | 00, 03 | 03 |
| SC-77 | A, B, C, D | No cryptographic inventory and no post-quantum migration plan | Process | Core | — | 10 | 10 |
| SC-78 | A | Security reported to the board as a list of tools and projects, with no risk-based metrics or investment case | Process | Core | — | 00, 01 | 01 |
| SC-79 | A, C | No records of processing for OrvessaPay; KYC documents kept beyond the retention period | Process | Core | — | 04 | 04, 10 |
| SC-80 | B | Obfuscated loader used by the intruder is not detected by antivirus signatures | Visibility | Core | T1027 | 15, 23 | 13, 23 |
| SC-81 | A | Non-admin group can create objects in an OU, enabling dMSA abuse with the BadSuccessor technique even after the CVE-2025-53779 patch | Exposure | Core | T1098 | 00, 12 | 06 |
| SC-82 | C | Support assistant's MCP tool server has broad database access and trusts tool descriptions without verification | Exposure | Core | OWASP Agentic Top 10 (2026) | 19 | 19 |
| SC-83 | A | Finance approves payment detail changes on voice or video calls with no call-back verification | Process | Core | T1684.001 | 20, 21 | 20, 21 |
| SC-84 | C | No bot controls or rate limiting on public endpoints and no DDoS response plan | Exposure | Core | T1498, T1499 | 08 | 08 |
| SC-85 | A | BitLocker not enforced on part of the laptop fleet and Credential Guard disabled | Exposure | Variant | T1003.001 | 07, 11 | 07 |
| SC-86 | A | Lookalike domains of Orvessa registered and unmonitored — *Safe build: Simulated in a lab DNS zone; no lookalike of any real organisation is registered* | Exposure | Core | T1583.001 | 14 | 14 |
| SC-87 | C | Back-office console renders customer-supplied text without output encoding, so a customer can run script in a support agent's session (stored cross-site scripting) | Exposure | Core | A05:2025 Injection | 09, 12 | 09 |
| SC-88 | C | Merchant dashboard lets a signed-in user change the payout bank account with no re-authentication, second approver or notification | Exposure | Core | T1657 | 21, 12 | 21, 06 |
| SC-89 | C | Every support agent can search any customer, open full KYC documents and export results with no stated reason, approval or access review | Exposure | Core | T1213, T1567 | 17, 04 | 17, 06 |
| SC-90 | A | Payment switch writes full card numbers, track 2 data and PIN blocks to its daily log files, while the console log the platform team watches is masked | Exposure | Core | T1005 | 10, 12 | 10 |
| SC-91 | A | Every POS terminal shares one fixed TDES PIN encryption key instead of a unique key per terminal, so one extracted terminal key decrypts every PIN block | Exposure | Core | T1552 | 10, 21 | 10, 21 |
| SC-92 | A | Payment switch accepts terminal messages without a MAC, a setting left off after a terminal migration, so anyone who reaches the terminal port can transact as any terminal — *Safe build: Terminal port published on localhost only; all cards are synthetic and use test BIN ranges* | Exposure | Core | T1565.002 | 21, 12 | 21, 09 |
| SC-93 | A | Stand-in processing approves any amount while the card network is unreachable, the cash-out pattern behind FASTCash attacks | Exposure | Core | T1657 | 21, 12 | 21, 16 |
| SC-94 | B | Loan system lets a loan officer approve a fast-track loan they captured themselves and change the borrower's payout bank account after approval, and finance pays whatever account is on file, so one person can lend to a fictitious borrower and collect the money | Exposure | Core | T1657 | 21, 12 | 21, 09 |
| SC-95 | B | Loan system enforces branch scoping only on its list pages, so any signed-in staff member can open any borrower or loan by number and export any branch's portfolio, MyKad and bank details included | Exposure | Core | A01:2025 Broken Access Control | 09, 04, 12 | 09 |
| SC-96 | B | Loan system accepts a repayment dated anywhere back to disbursement and values an early settlement as of that date, so a finance user can settle a loan months in the past, rebate interest the borrower has already used and pocket the difference | Exposure | Core | T1565.001 | 21, 09 | 09, 21 |
| SC-97 | D | Payment-signing and data protection keys in Key Vault have no expiry date and no rotation policy | Exposure | Core | — | 00, 10 | 10 |
| SC-98 | C | OrvessaPay's private repository has no protected branch and requires no review, so one engineer can change main and have it deployed to staging without anyone else seeing it | Process | Core | CICD-SEC-1:2022 Insufficient Flow Control Mechanisms | 09, 08 | 09 |
| SC-99 | C | Staging and its delivery pipeline are not monitored: staging's audit, flow and load balancer logs reach only an archive that nothing reads, its container logs are kept nowhere, and nothing collects the pipeline's runs | Visibility | Core | — | 00, 13 | 13 |
| SC-100 | B | Sendera's IT administrators use their everyday accounts as Domain Admins, with no separate admin accounts | Exposure | Core | T1078.002 | 00, 12 | 06 |
