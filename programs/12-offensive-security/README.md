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

**Baseline**

- Rules of engagement and test plans following PTES, OWASP WSTG and NIST SP 800-115
- External penetration test

**Advanced**

- Internal network and Active Directory penetration test
- Entra ID, AWS and Azure penetration tests
- Web and API penetration test of OrvessaPay
- Adversary emulation plan for a named threat actor
- Purple team exercises with detection outcomes

**Leadership**

- Threat-led red team operation modelled on TIBER-EU and DORA TLPT
- Reports with executive summary, evidence and retest results

## Tools

Kali Linux, Nmap, NetExec, Impacket, Certipy, Rubeus, Responder, BloodHound CE, Evilginx, ROADtools, GraphRunner, Pacu, Burp Suite Community, ffuf, Sliver, MITRE Caldera

## Automation

- Emulation plans encoded in Caldera so they can be replayed after fixes

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-01, SC-02, SC-03, SC-04, SC-05, SC-06, SC-07, SC-08, SC-10, SC-11, SC-14, SC-22, SC-23, SC-24, SC-26, SC-30, SC-33, SC-34, SC-35, SC-39, SC-55, SC-56, SC-59, SC-66 |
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

**Job roles evidenced**

Detection Engineer, Penetration Tester, Red Team Operator, Security Consultant

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
