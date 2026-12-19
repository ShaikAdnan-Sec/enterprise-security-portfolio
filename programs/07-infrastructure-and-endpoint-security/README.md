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

Progress: 0 of 17 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| CIS Benchmark hardening for Windows and Linux as code, with drift detection | Planned | — |
| Patch management with SLAs and compliance reporting | Planned | — |
| EDR deployment and coverage reporting | Planned | — |
| Removal of legacy protocols (LLMNR, NBT-NS, NTLMv1, SMBv1) and enforcement of SMB and LDAP signing | Planned | — |
| Email authentication with SPF, DKIM, DMARC enforcement and MTA-STS | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Firewall rule review and segmentation enforcement | Planned | — |
| Network security monitoring sensors with Zeek and Suricata | Planned | — |
| Zero trust network access replacing exposed RDP and VPN appliances | Planned | — |
| Protective DNS and egress filtering | Planned | — |
| Legacy dependency containment standard for applications that still require NTLM or other legacy protocols | Planned | — |
| Email security with Defender for Office 365: anti-phishing, Safe Links and Safe Attachments | Planned | — |
| Endpoint platform security: Secure Boot, TPM, BitLocker, Credential Guard and Attack Surface Reduction rules | Planned | — |
| Android device management with Intune | Planned | — |
| Network access control design with 802.1X and EAP-TLS using certificates from AD CS | Planned | — |
| Browser security baseline and extension control | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Infrastructure security standards and exception handling | Planned | — |
| Virtualisation platform security standard covering VMware ESXi and Hyper-V | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- CIS Controls IG1 safeguards met in all zones
- EDR on at least 98% of supported devices
- At least 95% of critical patches applied within SLA
- DMARC enforced at p=reject

## Tools

Ansible, ansible-lockdown CIS roles, Packer, Windows LAPS, Elastic Defend, OPNsense, Zeek, Suricata, Cloudflare Zero Trust, parsedmarc, Microsoft Defender for Office 365, Intune, FreeRADIUS

## Automation

- Hardening applied by Ansible and verified nightly with drift reports
- Patch compliance and EDR coverage published as metrics

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-85 |
| Fixes | SC-07, SC-14, SC-17, SC-19, SC-23, SC-24, SC-25, SC-26, SC-27, SC-38, SC-39, SC-56, SC-58, SC-85 |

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

**Related security roles**

Vulnerability Management Analyst, Security Engineer (Infrastructure), Network Security Engineer

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
