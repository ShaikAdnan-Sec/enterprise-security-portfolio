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

**Baseline**

- Mobile threat model
- OWASP MASVS target profile for OrvessaPay

**Advanced**

- Static analysis with MobSF and manual review with jadx
- Dynamic testing with Frida and objection against the OWASP MASTG
- Secure storage with Android Keystore, certificate pinning, root and tamper detection, Play Integrity API
- Mobile penetration test report

**Leadership**

- Mobile release security: signing key management and pipeline controls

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

**Job roles evidenced**

Penetration Tester, Product Security Engineer, Mobile Security Engineer

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
