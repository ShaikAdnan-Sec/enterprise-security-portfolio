# 12 — Offensive Security

| Field | Value |
|---|---|
| Phase | 7 |
| Status | Planned |
| CISSP domains | 6. Security Assessment and Testing |

## Purpose

Test Orvessa the way real attackers would and turn every result into a fix or a detection.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | External, internal network, Active Directory and Entra ID testing |
| Zone B — Sendera Microlend | Entry through Sendera and movement across the trust |
| Zone C — OrvessaPay | AWS, Kubernetes and API testing of OrvessaPay |
| Zone D — Orvessa Europe | Azure testing of Orvessa Europe |

## Deliverables

Progress: 0 of 9 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Rules of engagement and test plans following PTES, OWASP WSTG and NIST SP 800-115 | Planned | — |
| External penetration test | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Internal network and Active Directory penetration test | Planned | — |
| Entra ID, AWS and Azure penetration tests | Planned | — |
| Web and API penetration test of OrvessaPay | Planned | — |
| Adversary emulation plan for a named threat actor | Planned | — |
| Purple team exercises with detection outcomes | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Threat-led red team operation modelled on TIBER-EU and DORA TLPT | Planned | — |
| Reports with executive summary, evidence and retest results | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- At least four professional test reports with retest results
- Emulation plan replayed after fixes shows improved detection
- Every finding has a fix, a detection or an accepted risk

## Tools

Kali Linux, Nmap, NetExec, Impacket, Certipy, Rubeus, Responder, BloodHound CE, Evilginx, ROADtools, GraphRunner, Pacu, Burp Suite Community, ffuf, Sliver, MITRE Caldera

## Automation

- Emulation plans encoded in Caldera so they can be replayed after fixes

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-01, SC-02, SC-03, SC-04, SC-05, SC-06, SC-07, SC-08, SC-10, SC-11, SC-14, SC-22, SC-23, SC-24, SC-26, SC-30, SC-33, SC-34, SC-35, SC-38, SC-39, SC-55, SC-56, SC-59, SC-66, SC-81, SC-87, SC-88, SC-90, SC-92, SC-93, SC-94, SC-95, SC-100 |
| Fixes | — |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-01 — Ransomware through the acquisition](../../case-studies/README.md#cs-01)
- [CS-02 — Adversary-in-the-middle phishing to business email compromise](../../case-studies/README.md#cs-02)
- [CS-05 — Vendor compromise through the jump host into the CDE](../../case-studies/README.md#cs-05)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| PD-WRL-007 | Vulnerability Analysis | Direct |
| DD-WRL-005 | Software Security Assessment | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| ID.RA | Risk Assessment |
| ID.IM | Improvement |

**Related security roles**

Detection Engineer, Penetration Tester, Red Team Operator, Security Consultant

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
