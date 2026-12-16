# Scenario Design

How weaknesses are built into Orvessa so that every program has realistic work to do, and how the assessment is kept honest even though the author designed the environment.

The full list is the [scenario catalogue](scenario-catalogue.md), generated from `catalog/scenarios.yaml`.

## 1. Three sources of weakness

| Source | What it is | Known to the assessor in advance |
|---|---|---|
| Core conditions | Weaknesses every build contains, because programs and case studies depend on them | Yes, by design |
| Variant conditions | Weaknesses selected at random for each build from the variant pool | No — sealed until the assessment ends |
| Emergent conditions | Weaknesses that arise on their own from the generated population, real software versions and simulated activity (stale accounts, permission sprawl, unpatched packages) | No |

## 2. Blind seeding

Variant conditions are chosen by a [seeding pipeline](seeding/README.md) using a random seed. To show the assessment was blind:

1. The pipeline generates the seed and publishes its SHA-256 hash, with hashes of the variant pool and the selection code, in a numbered [draw record](seeding/README.md#the-draw-record). Each variant has an even, independent chance, so even the number selected is unknown.
2. The seed itself is stored in AWS Secrets Manager, where only a dedicated reader role may read it, until the assessment report is final. Zone builds use that role to learn which variants to apply, and never print the answer.
3. After the report is published, the seed is revealed. Anyone can hash it and confirm it matches the hash published before the assessment started, then re-run the selection to see which variants were present.
4. The assessment report's final section reconciles findings against the core, variant and emergent conditions, reports the discovery rate for each, and explains every miss.

## 3. Coverage rules

Enforced automatically by `tools/build_catalog.py`:

| Rule | Reason |
|---|---|
| Every program finds or fixes at least one seeded condition | No program is documentation only |
| Every condition is mapped to a technique (ATT&CK, ATLAS, OWASP or MASVS) or marked as a process or visibility gap | Findings are always tied to how an attacker would use them |
| Every condition a case study depends on is a core condition | Case studies always run |
| Conditions that would be dangerous on the real internet carry a safe-build note | See [safety and rules of engagement](../docs/safety-and-rules-of-engagement.md) |

## 4. Types

| Type | Meaning |
|---|---|
| Exposure | A weakness an attacker can use |
| Visibility | A gap in logging, detection or coverage |
| Process | A broken or missing business or security process |
