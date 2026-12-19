# 22 — Mobile Application Security

| Field | Value |
|---|---|
| Phase | 8 |
| Status | Planned |
| CISSP domains | 8. Software Development Security |

## Purpose

Secure the OrvessaPay mobile app, which is the front door for most customers.

## Scope

| Zone | Scope |
|---|---|
| Zone C — OrvessaPay | OrvessaPay Android app and its backend |

## Deliverables

Progress: 0 of 7 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| Mobile threat model | Planned | — |
| OWASP MASVS target profile for OrvessaPay | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Static analysis with MobSF and manual review with jadx | Planned | — |
| Dynamic testing with Frida and objection against the OWASP MASTG | Planned | — |
| Secure storage with Android Keystore, certificate pinning, root and tamper detection, Play Integrity API | Planned | — |
| Mobile penetration test report | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| Mobile release security: signing key management and pipeline controls | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- App meets its MASVS target profile with evidence
- MobSF scan runs on every build
- Mobile penetration test report with retest results

## Tools

MobSF, Frida, objection, jadx, apktool, Android Studio emulator, Burp Suite Community

## Automation

- MobSF scan on every app build in CI

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-64, SC-65 |
| Fixes | SC-64, SC-65 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-07 — Mass account takeover and mule cash-out](../../case-studies/README.md#cs-07)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| DD-WRL-003 | Secure Software Development | Direct |
| DD-WRL-005 | Software Security Assessment | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| PR.PS | Platform Security |
| ID.RA | Risk Assessment |

**Related security roles**

Penetration Tester, Product Security Engineer, Mobile Security Engineer

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
