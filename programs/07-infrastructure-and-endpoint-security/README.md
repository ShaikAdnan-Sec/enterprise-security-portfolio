# 07 — Infrastructure and Endpoint Security

| Field | Value |
|---|---|
| Phase | 3 |
| Status | Planned |

## Purpose

Put the security baseline in place on every server, endpoint and network, and keep it there.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Close baseline gaps behind the mature-on-paper estate |
| Zone B — Sendera Microlend | Build Sendera's baseline from zero |
| Zone C — OrvessaPay | Node and host hardening for OrvessaPay workloads |

## Deliverables

- CIS Benchmark hardening for Windows and Linux as code, with drift detection
- LAPS deployment and local administrator control
- Patch management with SLAs and compliance reporting
- EDR deployment and coverage reporting
- Removal of legacy protocols: LLMNR, NBT-NS, NTLMv1, SMBv1; SMB and LDAP signing
- Firewall rule review and segmentation enforcement
- Secure remote access replacing exposed RDP and VPN appliances
- Email and DNS security: SPF, DKIM, DMARC enforcement, MTA-STS

## NICE Framework work roles

| ID | Work role |
|---|---|
| IO-WRL-004 | Network Operations |
| IO-WRL-005 | Systems Administration |
| PD-WRL-004 | Infrastructure Support |

## NIST CSF 2.0 categories

| ID | Category |
|---|---|
| PR.PS | Platform Security |
| PR.IR | Technology Infrastructure Resilience |
| ID.AM | Asset Management |

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
