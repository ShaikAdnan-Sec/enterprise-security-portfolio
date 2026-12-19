# 18 — OT, IoT and Physical Security

| Field | Value |
|---|---|
| Phase | 14 |
| Status | Planned |
| CISSP domains | 3. Security Architecture and Engineering |

## Purpose

Bring building systems, cameras, access control and payment terminals under security management, together with the physical protection of Orvessa's sites.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Building management, CCTV and door access control at HQ and the data centre |
| Zone B — Sendera Microlend | Branch devices at Sendera |
| Zone C — OrvessaPay | Merchant POS terminal fleet management |

## Deliverables

Progress: 0 of 6 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Inventory of OT and IoT devices | Planned | — |
| Physical security standard covering data centre access, visitors and secure disposal | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| OT and IoT network segmentation | Planned | — |
| Passive monitoring of BACnet and Modbus with Zeek and CISA ICSNPP parsers | Planned | — |
| Security requirements for OT and IoT procurement aligned to IEC 62443 and NIST SP 800-82r3 | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| OT and IoT incident playbook | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- OT and IoT devices discovered passively and inventoried
- OT segment isolation validated by test
- Physical security standard published with the visitor process

## Tools

Zeek, CISA ICSNPP, BACnet and Modbus simulators, Nmap with safe OT scripts

## Automation

- New OT/IoT devices detected passively and added to the asset inventory

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-16, SC-46, SC-47 |
| Fixes | SC-16, SC-46, SC-47 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| DD-WRL-009 | Operational Technology (OT) Cybersecurity Engineering | Partial |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| ID.AM | Asset Management |
| PR.IR | Technology Infrastructure Resilience |
| DE.CM | Continuous Monitoring |

**Related security roles**

OT Security Engineer

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
