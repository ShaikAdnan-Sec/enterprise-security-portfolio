# Zone A: the Orvessa Group data centre on AWS

!!! abstract "What this demonstrates"
    - **Skills:** Active Directory on AWS built from code, configuration over Session Manager with no management port, switching a Windows estate on and off by tag
    - **Standards:** IMDSv2 only, encrypted disks, no inbound access from the internet, flow logs, per-session secrets
    - **Evidence:** [network](main.tf), [servers](running.tf), [switch](switch.py), [its tests](../../test_zone_a.py), [Terraform tests](tests/zone_a.tftest.hcl), [the forest playbooks](../../../directory/ansible/rename.yml)

**Status:** built and tested offline; not switched on yet. The first switch-on waits for the zone's identities to be applied, the review and the owner's approval.

## What is built

| Part | What it is |
|---|---|
| Network | VPC `10.10.0.0/16` in Malaysia, with the Cyberjaya site (`10.10.10.0/24`) and the Johor Bahru site (`10.10.20.0/24`) in two availability zones and a public subnet for the gateway. Every flow is recorded |
| Gateway | A t4g.nano that forwards the sites' outbound traffic and accepts nothing from outside them, as in Zone C; it starts from Ubuntu's newest image that is at least a week old |
| DC01, DC02 | Windows Server 2025 from the lab's [own image](../../../images/README.md), t3.medium, at 10.10.10.10 and 10.10.20.10; they answer the zone's network only |
| Forest | `corp.orvessa.internal` (ORVESSA) at the Windows Server 2025 level, two AD sites with their subnets, DNS on both controllers, and the [directory](../../../directory/README.md) built from the workforce |
| Secrets | The forest administrator's password is made anew at every switch-on, kept in Secrets Manager and deleted at switch-off; it is also in the encrypted Terraform state. Only the build reads it, not the servers |
| Transfer bucket | Kept, private and TLS-only; Ansible passes its files through it over Session Manager, and the build empties it when it ends, whether it succeeded or not |

## Switching on and off

**Zone A on** requires the owner's approval in `zone-a-apply`. It reads the sealed draw without showing it, builds the directory's manifest, applies Terraform, runs the [forest playbooks](../../../directory/ansible/rename.yml) and then the [directory playbook](../../../directory/ansible/directory.yml) over Session Manager, each with fresh credentials, and checks the forest and every seeded condition through Session Manager Run Command. After five hours the `zone-a-session` environment's wait timer switches the zone off; **Zone A off** also runs after a failed build and twice every night, and deletes everything tagged `lab-switch = zone-a` with a role that can do nothing else.

## Cost

While on, about US$0.16 an hour at the price list of 2026-12-29: two Windows t3.medium at US$0.066 each, the gateway and its address at US$0.010, and 108 GB of disks at about US$0.014. A t3 server that runs above its baseline for long is charged up to US$0.05 per processor hour more, a few cents during the forest's build. Logs go to Elastic Security once it has a switch of its own, which adds about US$0.20 an hour. While off: the transfer bucket and flow-log group cost cents a month.

## Decisions

| Decision | Reason |
|---|---|
| The gateway has a public address and forwards any outbound traffic of the sites | It is the zone's way out instead of a NAT gateway, which the guardrails forbid for its fixed price; it accepts traffic from the two sites only |
| The domain controllers reach the internet on HTTPS, HTTP and NTP only | Updates and Session Manager need nothing else; everything else stays inside the zone |
| No detailed monitoring on the servers, and the flow-log group and the session's secret use AWS's own keys | The servers live a few hours; a customer key costs a dollar a month each and protects nothing more for data that is deleted with the session |
| The servers are restarted by EC2 between the forest's phases, and the build goes on only once each reports a later boot time | A restart started from Ansible inside a Session Manager command did not happen in run 4, so DC01's promotion found the rename still pending; EC2's restart does not depend on the session, and the boot time proves it took place |
| Every change to the directory carries the forest administrator's credential: AD cmdlets by default, ACLs through an AD drive opened with it, SDProp's trigger through an LDAP connection with it | Session Manager runs commands as SYSTEM, which on a domain controller is the computer account, so run 5's site rename was refused; Ansible's runas does not work reliably over Session Manager on Windows, while an explicit credential works whatever the agent runs as |
| The session's secret is not rotated | It exists for one session and is deleted at switch-off |
| The transfer bucket has no versioning, replication, access log or event notifications | It holds the build's files for minutes and empties itself after a day; it is private, encrypted and refuses unencrypted connections |

## Not proven yet

Everything: the zone has not been switched on. The Session Manager plugin the build installs is the newest AWS publishes, not a pinned version. The offline tests prove the network rules, the servers' settings, the switch-off and the checks' logic in both outcomes of each drawn condition.
