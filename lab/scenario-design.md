# Scenario Design — Seeded Conditions

This file is the lab designer's view. It lists the weaknesses built into Orvessa deliberately, so that every program has realistic work to do.

The [initial assessment](../programs/00-initial-assessment/) is run as if these conditions were unknown. At the end of the assessment its findings are reconciled against this list. Conditions the assessment missed are reported as misses with the reason, which measures how effective the assessment method was.

Conditions marked **Emergent** are not seeded directly. They appear on their own from the generated user population and activity, and are not listed here in detail until they are found.

## Types

| Type | Meaning |
|---|---|
| Exposure | A weakness an attacker can use |
| Visibility | A gap in logging, detection or coverage |
| Process | A broken or missing business or security process |

## Conditions

| ID | Zone | Condition | Type | ATT&CK / ATLAS | Found by | Fixed by |
|---|---|---|---|---|---|---|
| SC-01 | A | Service accounts with SPNs and weak, non-expiring passwords | Exposure | T1558.003 | 00, 12 | 06 |
| SC-02 | A | Account with Kerberos pre-authentication disabled | Exposure | T1558.004 | 00, 12 | 06 |
| SC-03 | A | Helpdesk group holds GenericAll over a group nested into Domain Admins | Exposure | T1098 | 00, 12 | 06 |
| SC-04 | A | AD CS certificate template allowing enrollee-supplied subject with client authentication (ESC1) | Exposure | T1649 | 00, 12 | 06, 10 |
| SC-05 | A | Entra Connect server managed as a Tier 1 server; sync account has replication rights | Exposure | T1003.006 | 00, 12 | 06 |
| SC-06 | A | Server with unconstrained Kerberos delegation | Exposure | T1558 | 00, 12 | 06 |
| SC-07 | A, B | LLMNR and NBT-NS enabled; SMB signing not required on member servers | Exposure | T1557.001 | 00, 12 | 07 |
| SC-08 | A | MFA by push notification only, including for administrators; no token protection | Exposure | T1557, T1539 | 00, 12 | 06 |
| SC-09 | A | Legacy authentication exception left in place for a shared service mailbox | Exposure | T1078.004 | 00 | 06 |
| SC-10 | A | Help desk resets MFA methods on a phone call with no identity verification | Process | T1656 | 00, 12 | 06 |
| SC-11 | A | App registration with Mail.Read application permission and a client secret with no expiry | Exposure | T1528 | 00, 12 | 06, 08 |
| SC-12 | A | Leaver accounts remain enabled for months after departure | Process | T1078.002 | 00 | 06 |
| SC-13 | A | File shares with customer exports readable by Domain Users | Exposure | T1039 | 00, 10 | 10 |
| SC-14 | A | Jump host allows any source on the corporate network to reach the CDE | Exposure | T1021 | 00, 12 | 05, 07 |
| SC-15 | A | Vendor remote access through one shared account on the jump host, no session recording | Exposure | T1199 | 00, 03 | 03, 06 |
| SC-16 | A | Building management system on the corporate VLAN with default credentials | Exposure | T1078.001 | 00, 18 | 18 |
| SC-17 | A | DMARC published with policy none | Exposure | T1566 | 00 | 07 |
| SC-18 | A | Backup server joined to the domain, same admin credentials, no immutable copy | Exposure | T1490 | 00, 16 | 16 |
| SC-19 | A | EDR missing on ~8% of devices, including two servers | Visibility | — | 00, 13 | 07, 13 |
| SC-20 | A | SIEM ingests many sources but active detections cover a small share of relevant techniques | Visibility | — | 00, 13 | 13 |
| SC-21 | A | ISO 27001 certification covers Merchant Payments only, while policies claim Group-wide coverage | Process | — | 00, 02 | 02 |
| SC-22 | B | Two-way forest trust with SID filtering disabled | Exposure | T1482, T1134.005 | 00, 12 | 05, 06 |
| SC-23 | B | Same local administrator password on every machine; no LAPS | Exposure | T1078.003, T1550.002 | 00, 12 | 07 |
| SC-24 | B | Group Policy Preferences file in SYSVOL containing a password | Exposure | T1552.006 | 00, 12 | 07 |
| SC-25 | B | Desktops on Windows 10 past end of support, missing patches | Exposure | T1210 | 00, 11 | 07 |
| SC-26 | B | Internet-facing remote access gateway with a known exploitable vulnerability | Exposure | T1190, T1133 | 00, 11, 12 | 07, 11 |
| SC-27 | B | No central logging, no EDR | Visibility | — | 00 | 07, 13 |
| SC-28 | B | Weekly backups on a NAS reachable from every desktop | Exposure | T1486, T1490 | 00, 16 | 16 |
| SC-29 | C | Database credentials and an AWS access key committed to a repository's history | Exposure | T1552.001 | 00, 09 | 08, 09 |
| SC-30 | C | IAM role able to pass a privileged role to a new Lambda function | Exposure | T1098.003 | 00, 08, 12 | 08 |
| SC-31 | C | S3 bucket with exported KYC documents allows public read | Exposure | T1530 | 00, 08 | 08, 10 |
| SC-32 | C | Forgotten sandbox AWS account with no CloudTrail and an old access key | Visibility | T1562.008 | 00, 08 | 08 |
| SC-33 | C | Kubernetes service account token mounted into a pod with a cluster-admin binding | Exposure | T1552.007 | 08, 12 | 08 |
| SC-34 | C | Transaction API endpoint returns other customers' records when the ID is changed (BOLA) | Exposure | T1190 | 09, 12 | 09 |
| SC-35 | C | Customer login with SMS one-time passcode and no credential-stuffing protection | Exposure | T1110.004 | 09, 12 | 06, 09 |
| SC-36 | C | Support assistant follows instructions embedded in customer messages and can look up any account | Exposure | AML.T0051 | 19 | 19 |
| SC-37 | A, C | Unsanctioned file-sharing SaaS used by teams with company data | Exposure | T1567.002 | 00, 10 | 10 |
