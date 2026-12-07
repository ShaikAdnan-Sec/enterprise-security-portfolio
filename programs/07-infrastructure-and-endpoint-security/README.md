# 07 — Infrastructure, Network and Endpoint Security

| Field | Value |
|---|---|
| Phase | 3 |
| Status | Planned |
| CISSP domains | 4. Communication and Network Security, 7. Security Operations |

## Purpose

Put the security baseline in place on every server, endpoint and network, and keep it there.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Close baseline gaps behind the mature-on-paper estate |
| Zone B — Sendera Microlend | Build Sendera's baseline from zero |
| Zone C — OrvessaPay | Node and host hardening for OrvessaPay workloads |
| Zone D — Orvessa Europe | VM and network baseline in Azure |

## Deliverables

**Baseline**

- CIS Benchmark hardening for Windows and Linux as code, with drift detection
- Patch management with SLAs and compliance reporting
- EDR deployment and coverage reporting
- Removal of legacy protocols (LLMNR, NBT-NS, NTLMv1, SMBv1) and enforcement of SMB and LDAP signing
- Email authentication with SPF, DKIM, DMARC enforcement and MTA-STS

**Advanced**

- Firewall rule review and segmentation enforcement
- Network security monitoring sensors with Zeek and Suricata
- Zero trust network access replacing exposed RDP and VPN appliances
- Protective DNS and egress filtering
- Unsupported system containment plan for Windows 10, Server 2012 R2 and Server 2016

**Leadership**

- Infrastructure security standards and exception handling

## Tools

Ansible, ansible-lockdown CIS roles, Packer, Windows LAPS, Elastic Defend, OPNsense, Zeek, Suricata, Cloudflare Zero Trust, parsedmarc

## Automation

- Hardening applied by Ansible and verified nightly with drift reports
- Patch compliance and EDR coverage published as metrics

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | — |
| Fixes | SC-07, SC-14, SC-17, SC-19, SC-23, SC-24, SC-25, SC-26, SC-27, SC-38, SC-39, SC-56, SC-58 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| IO-WRL-004 | Network Operations | Direct |
| IO-WRL-005 | Systems Administration | Direct |
| PD-WRL-004 | Infrastructure Support | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| PR.PS | Platform Security |
| PR.IR | Technology Infrastructure Resilience |
| ID.AM | Asset Management |

**Job roles evidenced**

Vulnerability Management Analyst, Security Engineer (Infrastructure), Network Security Engineer

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
