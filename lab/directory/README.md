# Active Directory: corp.orvessa.internal

!!! abstract "What this demonstrates"
    - **Skills:** Active Directory design, tiered administration, bulk directory provisioning, seeded identity weaknesses that a later program finds and fixes
    - **Standards:** Microsoft's enterprise access model (tier 0 separated, Protected Users for its members), CIS Controls v8.1 safeguards 5 and 6
    - **Evidence:** [manifest builder](manifest.py), [its tests](test_manifest.py), [the script that applies it](apply-manifest.ps1)

The Group's directory is built from the [synthetic workforce](../population/README.md) at every Zone A switch-on. The builder turns the population's directory plan and the [sealed draw](../seeding/README.md) into one import manifest; a script on DC01 applies it in bulk with the ActiveDirectory module and can run again without creating anything twice.

## What the manifest holds

| Part | Contents |
|---|---|
| Organizational units | The 36 units under `OU=Orvessa`, parents first |
| People | Every Group person whose directory is Active Directory, about 3,400, with title, department, employee ID and mail; leavers are disabled |
| Administrators | Separate `adm-` accounts. Tier 0 is the Head of IT Infrastructure and Operations and three of its managers, in `GG-ORV-Infrastructure-Leads`, which is nested into Domain Admins and whose members are in Protected Users. The other infrastructure administrators are tier 1 (`GG-ORV-Server-Admins`); the IT Service Desk's are `GG-ORV-Helpdesk-Operators` |
| Service accounts | The Group's 45 service accounts from the plan, 7 of them with a Kerberos SPN |
| Groups and memberships | The plan's Group groups and memberships, with its access drift kept as generated |
| Forest settings | The AD Recycle Bin is switched on |

Passwords are made on the domain controller and kept nowhere, apart from the weak pattern SC-01 needs. Each is 34 characters: two letters and 32 random digits and symbols. AD refuses a password that contains three or more letters of the user's name, and 2,190 of the 3,416 people have a three-letter name part, so a password with random letters would be refused about twice per import. The script runs in Windows PowerShell 5.1, which Session Manager and Ansible use on the servers, so it uses only what .NET Framework offers. A user whose display name another person in the same unit shares is named with the account name in brackets, as administrators do, because a unit cannot hold two objects of one name. The script skips what already exists, so it can run again after an interruption; no test runs it twice yet.

The Session Manager agent's local `ssm-user` becomes a domain account in Administrators once a server is a domain controller, and the agent enables it again at every Session Manager session, so it cannot be switched off for good. The lab accepts that account as the price of reaching the servers with no management port open; it is a tier-0 account a program reviewing the forest will find, and it exists only while the zone runs.

## Seeded conditions

| ID | How it is built | Test |
|---|---|---|
| SC-01 | The seven service accounts with an SPN get a password made of their application's name and a year, which never expires. The live check proves the SPNs and that the passwords never expire; that the password follows the pattern is in the script, not proven by a test | `test_sc01_…` |
| SC-02 (variant) | Whether one service account without an SPN has Kerberos pre-authentication switched off is decided by the sealed draw | `test_sc02_both_outcomes` |
| SC-03 | `GG-ORV-Helpdesk-Operators` holds GenericAll on AdminSDHolder. SDProp copies AdminSDHolder's permissions onto every protected object within the hour, so the help desk controls `GG-ORV-Infrastructure-Leads`, which is nested into Domain Admins; the build runs SDProp at once. A permission set on the nested group itself would be reset by SDProp | `test_sc03_…` |
| SC-07 (half) | No Group Policy switches LLMNR and NetBIOS name resolution off; SMB signing on member servers follows with them in Zone A's next piece | `test_sc07_…` |
| SC-12 (variant) | Whether leavers stay enabled is decided by the sealed draw | `test_sc12_both_outcomes` |
| SC-81 | The IT Service Desk's department group may create any object in `OU=Servers`, not only computers, which allows the BadSuccessor technique | `test_sc81_…` |

The manifest of either outcome differs from the other only in what the draw decides, which a test holds; nothing prints which outcome was built.

## sendera.local

`python lab/directory/manifest.py --entity sendera` builds Sendera's directory for [Zone B](../infrastructure/aws/zone-b/README.md) from the same workforce, and the same script imports it on SDC01:

| Part | Contents |
|---|---|
| Organizational units | `OU=Sendera` with Staff, Groups, Servers and Computers |
| People | All 180 Sendera people in one flat staff OU, `initial+surname` with a `sendera.local` UPN; the 6 leavers disabled |
| Administrators | None of their own: Sendera's two IT staff are Domain Admins with their everyday accounts (SC-100) |
| Service accounts | The 4 from the plan, in the staff OU, with random passwords that expire; `svc-lms` carries `HTTP/lms01.sendera.local` |
| Groups and memberships | Sendera's 71 groups and their memberships, as generated |
| Drawn condition | Whether the desktops' GPO makes Domain Users local administrators and leaves LSASS protection off (SC-56), carried in the manifest so that only SDC01 learns it |

The GPOs that Sendera's earlier IT made are written by [sendera-policy.ps1](sendera-policy.ps1), and the trust by [sendera-trust.ps1](sendera-trust.ps1) on each side; both run as that forest's administrator through [invoke-as.ps1](invoke-as.ps1).

## Tests

`python -m pytest -q lab/directory` generates the population and checks both manifests: every Group person imported and no one else, each condition above, both outcomes of each variant, tier 0 and its protection, and that the same plan gives the same manifest. CI also runs PSScriptAnalyzer on the script.

## Not proven yet

The script built the directory on DC01 at Zone A's [run 6](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52713529161) and again at [run 8](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52755971290) on 2026-12-30, and the live checks of each condition passed, as the [Zone A README](../infrastructure/aws/zone-a/README.md#proven-on-aws) lists. At run 8 the audit policy was made and linked first, so the import's new accounts and directory changes reached Elastic Security as events 4720 and 5136. Entra ID is not built yet; it follows with Microsoft 365. Running the script twice on one forest is not tested.
