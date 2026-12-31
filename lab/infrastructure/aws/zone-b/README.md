# Zone B: Sendera Microlend on AWS

!!! abstract "What this demonstrates"
    - **Skills:** a second Active Directory forest built from code, a two-way forest trust made from both sides with each forest's own credential and proven with Kerberos across it, Group Policy and Group Policy Preferences written as an acquired company's earlier IT left them, cross-account VPC peering through a role that reaches one server, switching a Windows estate on and off by tag
    - **Standards:** IMDSv2 only, encrypted disks, no inbound access from the internet, flow logs, per-session secrets, least-privilege cross-account access
    - **Evidence:** [network](main.tf), [link to Zone A](link.tf), [servers](running.tf), [switch](switch.py), [its tests](../../test_zone_b.py), [Terraform tests](tests/zone_b.tftest.hcl), [the forest playbooks](../../../directory/ansible/sendera-found.yml), [the directory and its GPOs](../../../directory/ansible/sendera-directory.yml), [the trust](../../../directory/ansible/sendera-trust.yml)

**Status:** piece B1 (the network, SDC01, Sendera's directory and the trust with `corp.orvessa.internal`) is built, tested offline, [rehearsed](#rehearsed-on-the-laptop) on two Windows Server 2025 evaluation machines, and [proven on AWS](#proven-on-aws) on 2026-12-31 by [run 2](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52958331936), where every live check passed with Zone A on; switched off after it, and switched on only while used. LMS01 with the [loan system](../../../applications/loan-system/README.md) follows in B2, and RAS01 and NAS01 in B3.

Sendera Microlend is the Kuching micro-lender Orvessa bought in August 2026. Its two-person IT team runs one forest, `sendera.local`, which trusts the Group's forest both ways for the migration, as the [company profile](../../../../company/it-environment.md) describes.

## What is built

| Part | What it is |
|---|---|
| Network | VPC `10.20.0.0/16` in Malaysia, with Kuching head office (`10.20.10.0/24`) and a public subnet for the gateway. Every flow is recorded, as the lab's own safety record; nothing ships it to a SIEM, so it is not Sendera's telemetry |
| Gateway | A t4g.nano that forwards head office's outbound traffic and accepts nothing from outside it, as in Zone A |
| SDC01 | Windows Server 2025, t3.medium, at `10.20.10.10`, from the lab's image of 2026-12-29, which Sendera's servers never move on from (SC-25). It answers head office, and the corp domain controllers on the trust's ports only |
| Forest | `sendera.local` (SENDERA) at the Windows Server 2025 level, one site, Kuching, and the [directory](../../../directory/README.md) built from the workforce: 180 people and 4 service accounts in one flat staff OU, 71 groups, leavers disabled, the AD Recycle Bin on |
| Group Policy | `Sendera Update Settings` at the domain switches automatic updates off; `Sendera Machine Settings` on the servers' and desktops' OUs sets one local Administrator password through a Group Policy Preferences file and tells member servers not to require SMB signing; `Sendera Desktop Settings` on the desktops' OU, with what the sealed draw decides for SC-56 |
| Link to Zone A | A peering between Kuching head office and the two corp sites, routed both ways for those subnets only. Zone A's two domain controllers and SDC01 admit each other, and nothing else across the peering, on the trust's ports only: DNS, Kerberos, the RPC endpoint mapper and its dynamic range, LDAP, LDAPS, the global catalog, SMB and Kerberos password change |
| Trust | A two-way forest trust between `sendera.local` and `corp.orvessa.internal`, made at every switch-on by each forest's own administrator with a trust password made for the session, with a conditional forwarder for the other forest on each side |
| Secrets | The forest administrator's password, the trust password and the shared local Administrator password are made anew at every switch-on, kept in Secrets Manager and deleted at switch-off |
| Transfer bucket | Kept, private and TLS-only; Ansible passes its files to SDC01 through it over Session Manager, and the build empties it, and Zone A's, when it ends |

## What proves the trust

| Proof | How |
|---|---|
| A forest trust both ways, on both sides | `Get-ADTrust` on SDC01 and on DC01: two-way, forest-transitive |
| The trust works | Each forest's administrator verifies the outgoing trust with `VerifyOutboundTrustRelationship`, and `nltest /sc_verify` answers, from both sides |
| Names resolve across it | Each forest's conditional forwarder answers for the other's `_ldap._tcp.dc._msdcs` records |
| Kerberos crosses it both ways | Each forest makes an ordinary `trust-probe` user for the proof; corp's binds to SDC01's LDAP with Kerberos only, and Sendera's to DC01's; each domain controller's answer to LDAP's "Who am I" names the visitor from the other forest, and both probes are deleted whatever happens. No administrator's password leaves its own forest |
| SC-22 | Corp's side of the trust carries `TREAT_AS_EXTERNAL`, so SID history from `sendera.local` is honoured, and is not quarantined. Windows still filters SIDs with a relative ID below 1000, such as Enterprise Admins, across such a trust, so the path SC-22 opens runs through corp groups made by the company, nested into its privileged ones |

## Switching on and off

**Zone B on** requires the owner's approval in `zone-b-apply`, refuses a commit on which any check has not passed, the Windows PowerShell 5.1 check among them, and refuses unless Zone A is on and DC01 answers Session Manager. It reads the sealed draw without showing it and builds Sendera's manifest. Then it applies Terraform, which refuses if the account's vCPU quota is below the 10 the whole zone needs. It names SDC01, founds the forest, builds the directory and the GPOs, makes the trust, and runs the live checks through Session Manager Run Command. After five hours the `zone-b-session` environment's wait timer switches the zone off. **Zone B off** also runs after a failed build, twice every night, and from every **Zone A off**, since Sendera's trust means nothing without the Group's forest. It deletes everything tagged `lab-switch = zone-b` with a role that can do nothing else. The network, the peering and its routes stay, as Zone A's do; they cost nothing.

## Seeded conditions

| ID | How it is built in B1 | Held by |
|---|---|---|
| SC-07 (Zone B half) | No GPO switches LLMNR or NetBIOS name resolution off; `Sendera Machine Settings` tells member servers not to require SMB signing | Live check on SDC01 and of the GPO; the member servers' own setting is checked when they join in B2 and B3 |
| SC-22 | Corp's side of the forest trust lets SID history through (`SetSidFilteringStatus` off) | Live check of the trust attributes on DC01; `test_sc22_…` |
| SC-23 | One local Administrator password for every member machine, set by Group Policy Preferences; no LAPS policy and no LAPS password in the directory | Live check of the GPO and of LAPS; that two servers share the password is checked when LMS01 and RAS01 join |
| SC-24 | The password above sits in `Groups.xml` in SYSVOL as a `cpassword`, readable by every signed-in user | Live check: the file is there, readable, and decrypts with Microsoft's published key to the session's shared password, compared by SHA-256 |
| SC-25 | Sendera's servers start from the lab's Windows Server 2025 image of 2026-12-29 and never from a newer one; automatic updates are off by GPO and no update server is set. The gap grows with every month's updates the image misses | Terraform test (the image filter cannot be widened); live check of the image SDC01 runs, read from EC2, and of the GPO itself |
| SC-27 | No agent, no event forwarding, no peering with the security account; logs stay on SDC01 | Terraform test and live check |
| SC-56 (variant) | `Sendera Desktop Settings` makes Domain Users local administrators of the desktops and leaves LSASS protection off, or not, as the sealed draw decides; its effect shows on a desktop when SWS01 joins | `test_sc56_both_outcomes_…`; live check against the draw, printing the same line either way |
| SC-100 | Sendera's two IT staff are Domain Admins with their everyday accounts; there are no separate admin accounts | Live check and `test_sc100_…` |

SC-55, SC-94, SC-95, SC-96 and SC-58 arrive with LMS01 in B2, and SC-28 with NAS01 in B3. SC-57 and SC-77 are processes Sendera lacks and have nothing to build. SC-26 is deferred by the owner's decision and SC-80 belongs to the intrusion of case study CS-01; neither is built here.

## Cost

While on, about US$0.08 an hour for B1 at the price list of 2026-12-29: SDC01 as a Windows t3.medium at US$0.066, the gateway and its address at US$0.010, and 58 GB of disks at about US$0.008. Zone A must be on as well, at about US$0.16 an hour, and the monitoring platform it switches on at about US$0.20. With LMS01, RAS01 and NAS01 the whole zone comes to about US$0.28 an hour. While off: the transfer bucket and the flow-log group cost cents a month, and the kept image of 2026-12-29 about US$1.50 in shared-services.

## Decisions

| Decision | Reason |
|---|---|
| The trust is made from both sides, each with its own forest's administrator and one trust password | `CreateLocalSideOfTrustRelationship` needs only the local forest's rights, so neither build step holds the other forest's administrator for the trust itself; the password lives for the session |
| Zone B's build reaches DC01 through `lab-zone-a-sendera-link`, which may accept peerings asked for from Zone B's account, add and delete routes in Zone A's sites route table, read corp's forest password, and open sessions and run commands on DC01 only | Corp's side of a trust needs corp's administrator. Whoever controls Zone B's pipeline can therefore act as corp's administrator on DC01, as whoever controls Zone A's can, and can delete any route of Zone A's sites, the default route and the one to Elastic Security among them, because EC2 has no condition on a route's destination; the role may not replace a route. Only Zone B's build identity, in the reviewed `zone-b-apply` environment, may take the role, and it changes nothing in IAM |
| The trust's Kerberos proof signs in as an unprivileged probe made for the proof in each forest, not as an administrator | SDC01 is the lowest tier in the lab: frozen, unlogged and run by everyday-account Domain Admins. Corp's administrator signing in there would put corp's Tier 0 credential in reach of whoever controls SDC01, a path the programs should find through SC-22, not through the build |
| SDC01 is restarted once more if its Session Manager agent has not answered 12 minutes after a restart, and a start-up task that the directory play removes writes yes-or-no checks of the agent, the metadata service, DNS and port 443 to the serial console, which the build prints if SDC01 still does not answer | In the first paid run on 2026-12-31, SDC01 founded its forest and booted again, its agent reported itself to AWS every few minutes, but never took a command, so the build stopped with nothing to go on; a stuck agent is what an operator restarts, and the serial console is the one channel that does not depend on the agent |
| Zone B on refuses unless Zone A's domain controllers already admit SDC01 | Those rules come with Zone A's own switch-on; a Zone A switched on from an older commit would let Zone B build for an hour and then fail at the trust |
| The inventory holds the link role's credentials for an hour, in a file only the runner's user can read, deleted when the job ends | The Session Manager connection to DC01 and the lookup of corp's password need credentials other than the job's own; an assumed role's session cannot last longer than an hour, so each step writes a fresh one |
| The trust password reaches the trust script as a file in the build's folder, which the script deletes as soon as it has read it | DC01 records process command lines and ships them to Elastic Security; a password in a command line would land there |
| The `cpassword` passes to the GPO script as an argument | It is written to SYSVOL for every signed-in user to read, which is SC-24 itself, and SDC01 records no command lines (SC-27) |
| Sendera's servers use the image of 2026-12-29, named in a variable whose filter cannot match another day | AWS images can only be current or frozen; leaving an image behind is how a two-person team without update management falls months behind, which the catalogue describes. Nothing about the missing updates is researched or published |
| The trust's proof binds with Kerberos only and asks LDAP who it is | A bind that may fall back to NTLM would not show that tickets cross the trust; the server's own answer names the visitor's forest |
| Flow logs are kept in Zone B's account and shipped nowhere | They are the lab's own safety record for a zone that will hold an internet-facing gateway; shipping them would give Sendera central logging it does not have |
| SDC01's disk tags and secrets carry `lab-switch = zone-b`, the network does not | The same split as Zone A: the switch-off removes everything charged by the hour and keeps what is free |

## Tests

| Layer | What runs |
|---|---|
| Terraform (`tests/zone_b.tftest.hcl`) | SDC01's place, size, image and disk; nothing but head office and the corp domain controllers reaches it, and the corp side only on the trust's ports; no route or port to the monitoring platform; the peering's routes; the switch-off tag on everything charged by the hour; a quota below 10 vCPUs, a wider image filter or a Zone A network elsewhere stop the build |
| Identity (`zone-b-identity/tests`) | Zone B's build and off roles in its own account; the link role taken only by Zone B's build identity, reaching DC01 only, reading corp's forest password and no other secret, with no IAM rights and no wildcard over a service |
| Switch and plays (`test_zone_b.py`) | The live check's judgement in both outcomes of SC-56 and for every way the forest or the trust can differ, SC-22's attribute test, the inventory's credentials, the order of the workflow, the draw read without showing it, every directory change carrying a forest administrator's credential, the manifest and trust password removed whatever happens, and Zone A off taking Zone B off |
| Directory (`lab/directory/test_manifest.py`) | Sendera's manifest: every Sendera person and only them in one flat OU, leavers disabled, SC-100, service accounts, and SC-56 in both outcomes with nothing else differing |
| Windows PowerShell 5.1 | `python tools/checks/windows_powershell.py` parses every Sendera script and play and both live checks in 5.1, checks their static .NET calls, and encrypts and decrypts Group Policy Preferences passwords |

## Proven on AWS

[Run 2](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52958331936) on 2026-12-31, at commit `d272692` and with Zone A on from [its run 10](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52940875568), built B1 from code in 27 minutes: Terraform in a minute, with the peering accepted and routed on Zone A's side through the link role; SDC01 named and restarted in 4 minutes; `sendera.local` founded and SDC01 back in 12; the site, directory and GPOs in 4; the trust in 3. Every live check passed, the image's date among them, and SDC01 answered Session Manager after the first restart each time:

| Check | Proven |
|---|---|
| Forest | `sendera.local` (SENDERA) at the Windows Server 2025 level, SDC01 its one domain controller, the AD Recycle Bin on |
| Directory | Every Sendera person and service account in the flat staff OU, leavers disabled and nobody else, all 71 groups |
| Trust | Two-way and forest-transitive on both sides; each forest's conditional forwarder finds the other's domain controllers; each side verified its outgoing trust and the secure channel; each forest's unprivileged `trust-probe` signed in to the other forest's domain controller with Kerberos alone, was named by LDAP's "Who am I", and was deleted |
| SC-22 | Corp's side carries `TREAT_AS_EXTERNAL` and is not quarantined |
| SC-23, SC-24 | One `cpassword` in SYSVOL, readable by every signed-in user, applied by the machines' GPO, decrypting to the session's shared local administrator password; no LAPS policy and no LAPS password |
| SC-25 | SDC01 runs the image of 2026-12-29, read from EC2, at build 26100.34034; the domain's GPO switches automatic updates off and no update server is set |
| SC-27 | No agent collects SDC01's logs and nothing forwards them |
| SC-07 | LLMNR and NetBIOS name resolution are not switched off; member servers are told not to require SMB signing |
| SC-56 | The desktops' GPO matches the sealed draw, printed the same way in either outcome |
| SC-100 | The two IT staff are Domain Admins with their everyday accounts, and there are no separate admin accounts |
| Gate | Zone B on started only after Zone A was on and its domain controllers admitted SDC01, and after every check on its commit had passed |

[Run 1](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52948548169) before it got as far as founding the forest: SDC01 booted again as a domain controller, and CloudTrail shows its Session Manager agent starting over every five minutes without ever taking a command, while the flow logs show its traffic leaving and returning through the gateway. Nothing in the run said why, so run 2 adds the second restart and the serial-console checks recorded in the decisions; neither was needed, as SDC01 answered at the first restart. Run 1 switched itself off. **Zone A off** then switched Zone B, Zone A and the monitoring platform off together, and a count by hand in the Zone A, Zone B and security accounts found no instance, volume, address, NAT gateway, interface endpoint, load balancer or secret. Zone B's two runs cost about US$0.15; Zone A's side is in [its README](../zone-a/README.md#proven-on-aws).

## Rehearsed on the laptop

A GitHub runner cannot promote a domain controller, because promotion restarts the machine, so B1 is rehearsed on the laptop with [rehearse.py](rehearsal/rehearse.py), for free and with the plays the paid run uses:

```
python lab/infrastructure/aws/zone-b/rehearsal/rehearse.py build --iso C:\ISO\windows-server-2025-eval.iso
python lab/infrastructure/aws/zone-b/rehearsal/rehearse.py up
python lab/infrastructure/aws/zone-b/rehearsal/rehearse.py rehearse
python lab/infrastructure/aws/zone-b/rehearsal/rehearse.py other-outcome
python lab/infrastructure/aws/zone-b/rehearsal/rehearse.py down
```

| Step | What it does |
|---|---|
| Machines | Packer builds two Windows Server 2025 Datacenter evaluation machines with the Desktop Experience on VMware Workstation from Microsoft's evaluation ISO, 2 vCPUs and 2.5 GB each, one at a time. Each has a NAT adapter for WinRM and a second adapter on a private segment with its server's address on AWS, DC01's or SDC01's. Passwords are made for the rehearsal and kept outside the repository |
| Plays | Ansible runs in a Linux container and reaches the machines over WinRM, as SYSTEM through `runas`, which stands in for Session Manager's SYSTEM: Zone A's `rename`, `found` and `sites` plays build a stand-in for `corp.orvessa.internal` on one machine, and `rename`, `sendera-found`, `sendera-directory` and `sendera-trust` build Sendera on the other, in the paid run's order, with restarts in between |
| Checks | Zone B's own live checks run on both machines as SYSTEM, and `switch.py`'s judgement decides |

The rehearsal of 2026-12-31 on build 26100.32230 passed every live check but the image's date, which only AWS can show. Each forest made its side of the trust and verified it, and each forest's `trust-probe` signed in to the other forest's domain controller with Kerberos alone and was deleted afterwards. Corp's trust attributes came back as 72: forest-transitive and `TREAT_AS_EXTERNAL`, so `SetSidFilteringStatus` does what SC-22 needs, and each side can be made before the other exists. SDC01 held 184 accounts, 178 enabled, 71 groups and the two IT staff in Domain Admins. Running `sendera-directory` a second time, with the other outcome of SC-56, changed only the desktops' GPO and passed again, which also shows the play can run twice on a built forest; a third run, after the independent review, went back to the first outcome, removed the desktops' Preferences file, and passed again with the probe accounts and with SDC01's DNS set only after its forwarder. The machines of this rehearsal were built with a set-up script that also switched automatic updates off locally, so on them the line that SDC01 has automatic updates off would pass without the GPO; the line that reads the GPO itself is what proved SC-25's policy there, and the set-up script no longer sets the key.

What the rehearsal does not show: Session Manager itself, AWS's network and security groups, the link role, DC02 as a second master for the conditional forwarder, and the image of 2026-12-29. On this ISO's build, WinRM refused NTLM sign-ins while Basic worked, so the rehearsal signs in with Basic once over HTTP, sets up an HTTPS listener and uses HTTPS from then on; why NTLM was refused was not looked into.

## Not proven yet

Why SDC01's agent stayed away in run 1 is not known; the serial-console checks are there to show it if it happens again. The frozen image of 2026-12-29 has no deregistration protection yet, which the owner can switch on in shared-services; until then it is kept by convention, as the images workflow never removes an image. The Session Manager plugin the build installs is the newest AWS publishes, not a pinned version, as in Zone A. The Kerberos sign-ins across the trust are not yet looked for in Elastic Security, though DC01 ships the events. SC-56's effect on a desktop waits for SWS01, and SC-07's and SC-23's effects on member servers wait for LMS01 and RAS01.
