# Zone A: the Orvessa Group data centre on AWS

!!! abstract "What this demonstrates"
    - **Skills:** Active Directory on AWS built from code, configuration over Session Manager with no management port, an advanced audit policy by Group Policy, Windows event logs shipped to Elastic Security across accounts, switching a Windows estate on and off by tag
    - **Standards:** IMDSv2 only, encrypted disks, no inbound access from the internet, flow logs, per-session secrets
    - **Evidence:** [network](main.tf), [servers](running.tf), [switch](switch.py), [its tests](../../test_zone_a.py), [Terraform tests](tests/zone_a.tftest.hcl), [the forest playbooks](../../../directory/ansible/rename.yml)

**Status:** built from code and proven on AWS on 2026-12-30: the forest by [run 6](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52713529161), and the monitoring platform's own switch, the audit policy and the domain controllers' logs in Elastic Security by [run 8](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52755971290); switched off after each, and switched on only while used.

## What is built

| Part | What it is |
|---|---|
| Network | VPC `10.10.0.0/16` in Malaysia, with the Cyberjaya site (`10.10.10.0/24`) and the Johor Bahru site (`10.10.20.0/24`) in two availability zones and a public subnet for the gateway. Every flow is recorded |
| Gateway | A t4g.nano that forwards the sites' outbound traffic and accepts nothing from outside them, as in Zone C; it starts from Ubuntu's newest image that is at least a week old |
| DC01, DC02 | Windows Server 2025 from the lab's [own image](../../../images/README.md), t3.medium, at 10.10.10.10 and 10.10.20.10; they answer the zone's network only |
| Forest | `corp.orvessa.internal` (ORVESSA) at the Windows Server 2025 level, two AD sites with their subnets, DNS on both controllers, and the [directory](../../../directory/README.md) built from the workforce |
| Secrets | The forest administrator's password is made anew at every switch-on, kept in Secrets Manager and deleted at switch-off; it is also in the encrypted Terraform state. Only the build reads it, not the servers |
| Audit policy | An audit list on the domain (Everyone: writes, creates, deletes and permission changes, success, inherited by every object), so that directory changes raise event 5136; and the GPO `Orvessa Domain Controllers Audit`, linked first to the Domain Controllers OU: the [advanced audit policy](../../../directory/audit-policy.csv) for credential validation, Kerberos, account and group management, directory service access and changes, logon, special logon, process creation with its command line, sensitive privilege use and policy change, with subcategories taking precedence over the legacy categories and PowerShell script block logging on |
| Logs | Elastic Agent 9.6.0 on both domain controllers, from Elastic's published archive checked against its SHA-512, sends the Security, System, Application, Directory Service, DNS Server and PowerShell event logs to the [monitoring platform](../../../monitoring/README.md) over TLS. It signs in as `shipper-zone-a`, which may add records to Zone A's own data streams (`logs-*-orvessa`) and read the cluster's health, and nothing else. The sites reach the platform's address on 9200 only, through a peering with the security account's network |
| Transfer bucket | Kept, private and TLS-only; Ansible passes its files through it over Session Manager, and the build empties it when it ends, whether it succeeded or not |

## Switching on and off

**Zone A on** requires the owner's approval in `zone-a-apply` and refuses a commit on which any check, the Windows PowerShell 5.1 check among them, has not passed. It reads the sealed draw without showing it, builds the directory's manifest, switches the [monitoring platform](../monitoring/main.tf) on, applies Terraform, runs the [forest playbooks](../../../directory/ansible/rename.yml), the [audit policy](../../../directory/ansible/audit.yml), the [agents](../../../directory/ansible/agent.yml) and then the [directory playbook](../../../directory/ansible/directory.yml) over Session Manager, each with fresh credentials, and checks the forest, every seeded condition and the audit policy on both servers through Session Manager Run Command. Last, it asks Elasticsearch on the monitoring server which logs have arrived since the build began. After five hours the `zone-a-session` environment's wait timer switches the zone off; **Zone A off** also runs after a failed build and twice every night, and deletes everything tagged `lab-switch = zone-a` with a role that can do nothing else.

## Cost

While on, about US$0.16 an hour at the price list of 2026-12-29: two Windows t3.medium at US$0.066 each, the gateway and its address at US$0.010, and 108 GB of disks at about US$0.014. A t3 server that runs above its baseline for long is charged up to US$0.05 per processor hour more, a few cents during the forest's build. The monitoring platform, which the zone switches on, adds about US$0.20 an hour while either zone uses it. While off: the transfer bucket and flow-log group cost cents a month.

## Decisions

| Decision | Reason |
|---|---|
| The gateway has a public address and forwards any outbound traffic of the sites | It is the zone's way out instead of a NAT gateway, which the guardrails forbid for its fixed price; it accepts traffic from the two sites only |
| The domain controllers reach the internet on HTTPS, HTTP and NTP only | Updates and Session Manager need nothing else; everything else stays inside the zone |
| No detailed monitoring on the servers, and the flow-log group and the session's secret use AWS's own keys | The servers live a few hours; a customer key costs a dollar a month each and protects nothing more for data that is deleted with the session |
| The servers are restarted by EC2 between the forest's phases, and the build goes on only once each reports a later boot time | A restart started from Ansible inside a Session Manager command did not happen in run 4, so DC01's promotion found the rename still pending; EC2's restart does not depend on the session, and the boot time proves it took place |
| Every change to the directory carries the forest administrator's credential: AD cmdlets by default, ACLs through an AD drive opened with it, SDProp's trigger through an LDAP connection with it | Session Manager runs commands as SYSTEM, which on a domain controller is the computer account, so run 5's site rename was refused; Ansible's runas does not work reliably over Session Manager on Windows, while an explicit credential works whatever the agent runs as |
| The site link uses change notification, as well-connected sites do | Without it DC02 in the other site would receive the imported directory only on the link's 15-minute schedule, and the live check, which waits until DC02 holds every user, would wait for it |
| An EC2 restart can become a hard reset, accepted | EC2 asks Windows to restart and resets the server only if it has not shut down within about four minutes; a domain controller that stops that way recovers its database from the transaction logs, and the build checks the forest afterwards |
| The live check's raw answer stays in the account's Run Command history for 30 days, accepted | It holds counts that depend on the draw. Only the owner's administrator sign-in and the build role can read that history, and a digest of a small count could be reversed just as easily, so moving the check off Run Command would add work without protecting more |
| The GPO is made through a scheduled task registered with the forest administrator's credential, and removed as soon as it has run | The Group Policy cmdlets take no credential, and the domain controller's own account may not make a GPO; a task with a password gets a full sign-in that reaches SYSVOL, which a WinRM session on the same server cannot pass on |
| The agent's settings, which hold the shipper's password, stay only in the agent's own folder under Program Files | The staged copy and the archive are removed after the install whether it succeeded or not; the shipper may add records and do nothing else |
| The log check runs on the monitoring server through Run Command, not from the build machine through Kibana | It needs no address of the build machine opened to Kibana and no password outside AWS |
| The monitoring build role, which Zone A's and Zone C's pipelines may take, has PowerUserAccess and may manage identities that start with `orvessa-monitoring-`, accepted for the lab | As with Zone C's build role in the same account, whoever controls a zone's pipeline could make such an identity an administrator of the security account, delete the log archive or run commands on the monitoring server. The lab guardrail still keeps the lab's own roles out of its reach. The stronger version, a permissions boundary on what it creates, a narrow role for the zones' peering and Object Lock on the archive, is recorded in the roadmap as the security baseline's work |
| The live log check counts records, the import's events and Security events the system package has parsed; Application, DNS Server and PowerShell records are shipped but not checked | They are sparse on a new domain controller in the minutes the check waits, so a count would fail by chance rather than by a fault; the Directory Service and DNS Server logs have no Elastic package, so they keep the agent's own fields and the default template |
| The approval job checks the variables only; the job that switches the monitoring platform on refuses an empty `LAB_ALLOWLIST`, and `zone-a-apply` holds its own copy of that secret, as `zone-c-apply` does | GitHub gives an environment's secrets only to a job that names that environment, so run 7's approval job, which names none, found the secret empty and stopped before anything was built. The copy holds the same addresses as Zone C's, which the monitoring platform's firewall lets reach Kibana; an empty list would close Kibana to the analysts, so Terraform refuses one too |
| The session's secret is not rotated | It exists for one session and is deleted at switch-off |
| The transfer bucket has no versioning, replication, access log or event notifications | It holds the build's files for minutes and empties itself after a day; it is private, encrypted and refuses unencrypted connections |

## Proven on AWS

[Run 6](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52713529161) on 2026-12-30 built the zone from code in 38 minutes: Terraform in about a minute, the forest's phases in 25 minutes (both servers named and restarted, DC01 founding the forest, the two sites, DC02 joining in Johor Bahru, each restart confirmed by a new boot time), and the directory in 10 minutes. Its live checks then passed through Session Manager Run Command:

| Check | Proven |
|---|---|
| Forest and domain | Windows Server 2025 functional level, DC01 and DC02 both domain controllers, no replication failure recorded, the Recycle Bin on |
| Directory | As many users, and as many enabled users, as the workforce plan has Group people, and all 599 groups |
| SC-01 | Every service account with an SPN has a password that never expires |
| SC-03 | The help desk group holds GenericAll on AdminSDHolder, and SDProp has copied it to the infrastructure leads' group nested into Domain Admins |
| SC-07 (half) | LLMNR and NetBIOS name resolution are not switched off |
| SC-81 | The service desk group can create objects in the Servers OU |
| Tier 0 | The infrastructure leads' admin accounts are in Protected Users |
| Drawn conditions | SC-02 and SC-12 as the sealed draw decides; the check passes the same way in both outcomes and prints nothing that tells them apart |

Then **Zone A off** removed everything charged by the hour, and a count by hand of the account found no instance, volume, address or secret left. Runs 1 to 5 on the same day each stopped at a later step, switched themselves off and were fixed; the decisions above record why. The five failed runs and run 6 cost about US$0.40 in all.

[run 8](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52755971290) on 2026-12-30 then built the zone with the monitoring platform in 44 minutes, at commit `bb94a50`: the monitoring platform's own stack in a minute, Terraform in a minute, the forest's phases in 25 minutes, the audit policy and the agents in 7 and the directory in 8. Every live check above passed again, and so did the checks added after run 6's review and the ones this step adds:

| Check | Proven |
|---|---|
| Replication | DC02 in Johor Bahru holds as many users as DC01 |
| Tier 0 | Protected Users holds exactly the infrastructure leads' admin accounts, compared as a set |
| Audit policy | `auditpol` on DC01 and on DC02 shows every subcategory the [policy file](../../../directory/audit-policy.csv) sets, with subcategories taking precedence and command lines recorded, after the GPO was made and linked by the forest administrator |
| Logs in Elastic Security | Since the build began, Security, System and Directory Service records from both DC01 and DC02 reached `logs-*-orvessa`, among them event 4720 (the import's new accounts), 4769 (Kerberos service tickets) and 5136 (directory changes), and Security sign-in events that Elastic's system package had parsed into `event.category: authentication`. The check found them at its first attempt |
| Gate | The run started only after every check on its commit had passed, the Windows PowerShell 5.1 job and the directory job among them |

Run 7, the attempt before it, stopped at its approval job and built nothing: it looked for the allowlist secret where GitHub never passes it, as the decision above records. **Zone A off** then removed both Zone A and the monitoring server, and reported nothing of either charged by the hour. A count by hand in the Zone A and security accounts found no instance, volume, elastic address, NAT gateway, interface endpoint, load balancer or secret, and an empty transfer bucket; only the VPC peerings stay, which cost nothing. Run 8 cost about US$0.30.

## Not proven yet

The Session Manager plugin the build installs is the newest AWS publishes, not a pinned version. Zone C's side of the monitoring platform's move is proven at the next Zone C switch-on. The refusal to start on a commit whose checks failed is held by a test, but no live run has met such a commit yet. The Application, DNS Server and PowerShell logs are shipped but not checked, as the decisions say. The users are counted, not compared one by one, and the admin accounts' enabled state is not checked. There is no way in to DC01 for a person yet, and no Group Policy beyond the defaults and the audit policy. That the weak service passwords follow SC-01's pattern is in the script, not proven by a test. Rerunning the build on a running zone is not tested; the agent's install would not upgrade an agent already running, which does not arise while every switch-on builds new servers. A monitoring switch-on from another commit could replace the monitoring server while the other zone uses it; both zones switch on from main.
