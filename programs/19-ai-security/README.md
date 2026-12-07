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

**Baseline**

- AI use policy and AI system inventory

**Advanced**

- Risk assessment and DPIA of the support assistant
- LLM red teaming against the OWASP Top 10 for LLM Applications 2025 and MITRE ATLAS
- Guardrails, prompt injection defences, least-privilege tool access and human confirmation for sensitive actions
- Monitoring and logging of AI interactions into the SIEM
- Automated adversarial test suite run on every change to the assistant

**Leadership**

- AI governance aligned to ISO/IEC 42001, NIST AI RMF and the EU AI Act

## Tools

garak, PyRIT, promptfoo, NeMo Guardrails, Llama Guard

## Automation

- promptfoo and garak suites in CI that block releases when injection tests fail

## Seeded conditions

| Role in program | Conditions |
|---|---|
| Finds | SC-36, SC-69, SC-70, SC-71 |
| Fixes | SC-36, SC-69, SC-70, SC-71 |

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

**Job roles evidenced**

Product Security Engineer, AI Security Engineer

## Structure

Follows the [documentation standard](../../docs/documentation-standard.md#2-program-folder-layout).
