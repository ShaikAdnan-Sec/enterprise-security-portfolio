# Blind Seeding

!!! abstract "What this demonstrates"
    - **Skills:** commitment schemes, assessment integrity, secrets custody, least-privilege resource policies, tamper-evident records, Python testing
    - **Standards:** HMAC-SHA-256 (FIPS 198-1), SHA-256 (FIPS 180-4), AWS Secrets Manager resource policies, GitHub OIDC
    - **Evidence:** [selection](selection.py), [command line tool](seed.py), [seed store](store.py), [sealed store in Terraform](../infrastructure/aws/seeding/main.tf), [tests](test_seeding.py)

The author designs Orvessa and later assesses it. To keep that assessment honest, the [variant conditions](../scenario-catalogue.md) present in the build are drawn at random, and the author does not learn the result until the assessment report is final. A hash published before the assessment lets anyone check afterwards that the draw was not changed. The reasoning is in [scenario design](../scenario-design.md#2-blind-seeding).

## How a draw works

| Step | What happens |
|---|---|
| Draw | The seeding workflow generates a 256-bit seed from the operating system's secure random source |
| Seal | The seed is stored in AWS Secrets Manager as a version labelled with the draw number, then read back to confirm it. The workflow first waits until the reader role can read and confirms that the apply role itself cannot |
| Publish | The workflow commits a draw record holding the SHA-256 hash of the seed, never the seed or the result |
| Build | A zone build reads the seed through the reader role, checks it against the published hash, and writes the variants for its own zone to a file outside the repository |
| Reveal | Once the assessment report exists, the workflow commits the seed, the selection and the hash of that report. The result is shown only after that commit is on `main` |

A variant is selected when the first byte of `HMAC-SHA-256(seed, "orvessa-variant-selection-1:" + ID)` is below 128. Every variant therefore has an even chance, independent of the others, and the number selected is as unknown as the names.

## The draw record

Records are kept in `records/` and reveals in `reveals/`, one `draw-NNN.json` file per draw.

| Field | Why it is published |
|---|---|
| `seed_sha256` | Commits to the seed. The seed has 256 random bits, so it cannot be found by guessing |
| `pool_sha256`, `pool` | Commits to the variant conditions that could be chosen and their wording |
| `selection_code_sha256`, `scheme` | Commits to the rule that turns a seed into a selection |
| `commit`, `run_url`, `drawn_at` | Ties the draw to the workflow run on GitHub, whose timestamps the author does not control |
| `abandoned_draws` | Lists seeds that were stored but whose record never reached `main`, so a discarded draw is visible |

Draw numbers never repeat, and drawing again until a convenient result appears would leave a trail. The proof is the git history of this repository, whose `main` branch refuses force-pushes: the checks read all of it and fail if any record or reveal was ever changed or deleted, or if a draw number is missing without being declared abandoned.

| Frozen | Until |
|---|---|
| The variant conditions | The latest draw is revealed. Correcting one earlier needs a new draw, which supersedes the sealed one in public |
| `selection.py` | Always, from the first draw, so that every past result can be recomputed. A different rule would be added as a new scheme beside it |
| The assessment report | Always, from the reveal that records its hash |

Core conditions can be added at any time.

## Who can read the seed

| Identity | Read | Write |
|---|---|---|
| `lab-seed-reader`, assumed only by the apply role and the Zone D role | Yes | No |
| `lab-github-terraform-apply`, from the `aws-apply` environment | Only through the reader role | Yes |
| `lab-github-zone-d`, from the `azure-apply` environment | Only through the reader role | No |
| The author's administrator identity and every other identity | Denied by the secret's policy | Denied by the secret's policy |

### What this does not prove

The author owns the AWS account and could remove the policy, or inspect a built zone and work out which variants are present. The published hash proves that the draw was fixed before the assessment and was not altered afterwards. It does not prove that the author never looked. CloudTrail event history keeps each policy change and each role use for 90 days, which supports the claim without settling it.

## Run it

```bash
pip install pytest -r lab/seeding/requirements.txt
python lab/seeding/seed.py check
python -m pytest lab/seeding
```

Draws and reveals run only from the [seeding workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/seeding.yml), started by hand with the action `draw` or `reveal`. It stops unless the `aws-apply` environment has a required reviewer. The first draw also creates the [sealed store](../infrastructure/aws/seeding/main.tf), which costs US$0.40 a month; later draws add a version to the same secret at no extra monthly cost.

A zone build asks for its own variants with:

```bash
python lab/seeding/seed.py select --zone A --out "$RUNNER_TEMP/variants.json"
```

The workflow logs of this repository are public. A zone build must keep the contents of that file, and any plan or configuration output that reflects it, out of its log.

## Verify a reveal

With the seed from `reveals/draw-001.json`:

```bash
printf '%s' "<seed>" | sha256sum
python lab/seeding/seed.py check
```

The first command must print the `seed_sha256` of `records/draw-001.json`. The second repeats that comparison for every draw and recomputes each selection.

## Decisions

| Decision | Reason |
|---|---|
| Even, independent chance per variant instead of a fixed number | A fixed number would tell the assessor when to stop looking |
| One secret with a labelled version per draw | Keeps every seed for one monthly charge |
| Stored before published | A failure between the two leaves an abandoned draw that the next record declares, instead of a published hash with no seed behind it |
| Reveal requires a file in `programs/00-initial-assessment/reports/` and records its hash | Fixes the report's content before the answer is known |

## Tests

| Test | What it proves |
|---|---|
| Known answer | The selection matches HMAC-SHA-256 computed independently from its definition |
| Even chance | Over 4,000 seeds each tested variant is selected about half the time, independently of another |
| No leak | Neither the draw's output nor its record contains the seed, the output names no condition, and the selection step prints none either |
| Outside the repository | A selection cannot be written inside the repository |
| Frozen parts | Changing a variant while sealed, the selection code after a draw or the report after a reveal fails the check; adding a core condition does not, and a corrected variant is accepted with a new draw |
| Replaced seed | A stored seed that does not match the published hash is refused for builds and reveals |
| Draw history | Records are never overwritten; a changed or deleted record is found, committed or not, and blocks the next draw; a shallow history is refused; an unpublished draw is declared by the next one |
| Reveal | It needs a report in the reports folder, prints neither the seed nor the result, and an altered seed or selection fails the check |
| Store | Each draw is written under its own label and read only with the reader role's credentials, and a seed is stored only once that role can read, with delays in new permissions waited out |
