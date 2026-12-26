# 19 — AI Security

| Field | Value |
|---|---|
| Phase | 9 |
| Status | Planned |
| CISSP domains | 8. Software Development Security |

## Purpose

Govern Orvessa's use of AI and protect its AI systems from attack and misuse.

## Scope

| Zone | Scope |
|---|---|
| Zone A — Orvessa Group | Employee use of external AI tools and AI in the SOC |
| Zone B — Sendera Microlend | AI use in Sendera's credit processes |
| Zone C — OrvessaPay | OrvessaPay customer support assistant |
| Zone D — Orvessa Europe | AI obligations for the EU subsidiary |

## Deliverables

Progress: 0 of 8 complete.

**Baseline**

| Deliverable | Status | Evidence |
|---|---|---|
| AI use policy and AI system inventory | Planned | — |

**Advanced**

| Deliverable | Status | Evidence |
|---|---|---|
| Risk assessment and DPIA of the support assistant | Planned | — |
| LLM red teaming against the OWASP Top 10 for LLM Applications 2026, the OWASP Top 10 for Agentic Applications 2026 and MITRE ATLAS | Planned | — |
| Guardrails, prompt injection defences, least-privilege tool access and human confirmation for sensitive actions | Planned | — |
| Monitoring and logging of AI interactions into the SIEM | Planned | — |
| Automated adversarial test suite run on every change to the assistant | Planned | — |
| Agentic AI security: MCP tool permissions, tool poisoning tests and agent identity | Planned | — |

**Leadership**

| Deliverable | Status | Evidence |
|---|---|---|
| AI governance aligned to ISO/IEC 42001, NIST AI RMF and the EU AI Act | Planned | — |

## Definition of done

The program is complete when all of these are true and evidenced:

- Assistant passes an adversarial suite of at least 200 cases in CI
- Every agent tool call authorised and logged
- AI system inventory complete

## Tools

garak, PyRIT, promptfoo, NeMo Guardrails, Llama Guard, Model Context Protocol (MCP) test harness

## Automation

- promptfoo and garak suites in CI that block releases when injection tests fail

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-36, SC-69, SC-70, SC-71, SC-82 |
| Fixes | SC-36, SC-69, SC-70, SC-71, SC-82 |

Details in the [scenario catalogue](../../lab/scenario-catalogue.md).

## Case studies

- [CS-04 — Prompt injection against the support assistant](../../case-studies/README.md#cs-04)

## Framework mapping

**NICE Framework work roles**

| ID | Work role | Depth |
|---|---|---|
| DD-WRL-008 | Technology Research and Development | Direct |

**NIST CSF 2.0 categories**

| ID | Category |
|---|---|
| GV.PO | Policy |
| ID.RA | Risk Assessment |
| PR.DS | Data Security |

**Related security roles**

Product Security Engineer, AI Security Engineer

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
