# Working on this repository

Instructions for anyone, person or coding agent, who changes this repository. Read this first in every session.

## What this is

A security portfolio built around a fictional company, Orvessa Financial Group. The company is built first as working code (infrastructure, applications, data, people), then every security domain is applied to it as a program under `programs/`. Deliberate weaknesses are seeded into what is built, catalogued, and later found and fixed by the programs.

## Map

| Path | Contents |
|---|---|
| `company/` | Company profile, organisation, IT environment, risk register |
| `programs/NN-*/` | One security program per domain; seeded-condition tables in them are generated |
| `catalog/scenarios.yaml` | Source of truth for seeded conditions (SC-NN) |
| `lab/` | Everything that builds the company: `infrastructure/` (Terraform), `images/` (Packer), `population/`, `customers/`, `applications/<name>/` |
| `lab/README.md` | Component status table; update it whenever a component's status changes |
| `ROADMAP.md` | Phases and deliverables |
| `docs/` | Documentation standard, technology baseline, tooling strategy, safety rules |
| `tools/` | Catalog, site and release generators |
| `.github/workflows/` | One workflow per component plus repository checks and the docs site |

## Standing rules

- No comments in code.
- No references to AI tools anywhere in the repository or git history: no co-author or session trailers in commits, no tool names in files.
- Commit straight to `main`; this is a single-maintainer repository. Commit messages are one plain sentence in the imperative.
- Anything that can cost money (cloud resources, paid APIs, larger instance sizes) is stated with its cost and approved before it is created.
- A paid run proves a build; it is never the way to test one. Before asking for it, walk every step as the real system runs it and test each for free in the runtime it really uses. On the Windows servers that is Windows PowerShell 5.1, run as SYSTEM over Session Manager, not the PowerShell 7 of the Linux checks. The `windows-powershell` job in repository checks parses every server script in 5.1, confirms each static .NET call exists there and runs the password functions; what it cannot show, such as the rights of SYSTEM on a domain controller, needs a desk check before the run. Also check the target system's own rules, such as AD's password complexity, a domain controller's permissions and service limits. After a failed run, check every step that follows it as well as the one that failed.
- All data is synthetic. Card numbers use test BIN ranges; people come from the shared name pools in `lab/population/names.yaml`.
- No real secrets in the repository. Each stack generates its own with `scripts/new-env.py` into a git-ignored `.env`. Never read, print or commit a `.env`.
- Seeded weaknesses are realistic, documented, added to `catalog/scenarios.yaml` and held in place by a test that fails if the weakness disappears. Everything else is built to current good practice.
- Documentation is concrete: no filler, no placeholders, no generic advice. Follow `docs/documentation-standard.md`.
- Use current stable versions (see `docs/technology-baseline.md`) and check the latest release before pinning anything new. Renovate proposes updates every Monday; merge those whose checks pass.
- `main` is protected by a ruleset that blocks force-pushes and deletion.
- Use the proper tool for the job. If a tool the work needs is missing, install the official release, in the version the workflows pin, rather than skipping a check or working around it. Run every check in the table below locally before pushing; CI confirms the result, it is not the first test.
- Linux is the default for local checks, as it is in CI. `python tools/checks/run.py` runs the shared checks in one reusable Ubuntu 24.04 container with the tool versions the workflows pin, on a copy of the files, so nothing in the working folder changes. Components are tested in their own Compose stacks, which are Linux too. Use Windows only for what is Windows itself, such as the activity agents and the Windows images.
- Build what a security professional would build and prove it the way they would: on running systems, with evidence a reader can open. If something cannot be tested yet, say so in the README and name what it waits for.
- Plan the strongest version current technology allows, and recommend anything that would improve it. Before a plan is sent, check that quotas, regions, licences and service limits allow it, so the owner never approves something that cannot be built.
- Use the real system. Simulate something only when the real one is impossible, unlawful or unsafe to use, such as a payment network or ransomware, and state the reason beside it.
- Cloud resources run only while they are being used. Every zone has a workflow that switches it on and one that switches it off, rebuilt from code each time, with a scheduled check that switches off anything left running. Costs are stated per hour of use and while off.

## Seeded conditions

A component carries a few seeded conditions, chosen for the story a program can follow from finding to fix; everything else is built correctly. A defect found while building or reviewing is either fixed or, when it is realistic for the company and a program would find it, promoted to a seeded condition with its entry, documentation and test. No known defect stays undocumented, and a README states only what its tests prove.

1. Add the entry to `catalog/scenarios.yaml`. The next free ID is one above the highest in the file.
2. Run `python tools/build_catalog.py`. It rewrites `lab/scenario-catalogue.md`, the program READMEs and the counts in `README.md`; never edit those generated parts by hand.
3. `python tools/build_catalog.py --check` must pass.
4. Once a draw is sealed, `lab/seeding/selection.py` never changes, and variant conditions stay as they are until the reveal; core conditions can still be added. Never edit or delete a file in `lab/seeding/records/` or `lab/seeding/reveals/`. Never write that a variant is present or absent before the reveal, and never print a selection in a workflow.

## Building a component

Each application under `lab/applications/<name>/` follows the same shape, as `orvessapay` and `payment-switch` do:

- `README.md` with the "What this demonstrates" box, components, how it works, running it, loaded data, seeded conditions, what is correct on purpose, and tests
- `compose.yaml` that starts the whole stack with `docker compose up -d --build --wait`
- `scripts/new-env.py` for per-build secrets, a loader for synthetic data, and containers that run as a non-root user
- unit tests per service, end-to-end tests against the running stack, and a test per seeded condition
- `.github/workflows/<name>.yml` running all of it

Order of work:

1. Agree a short plan: what will be built, the seeded conditions, what it costs, and anything the owner must do.
2. Build, test locally where possible, push, and wait until every workflow on the commit is green.
3. Once every workflow is green, have a separate reviewer who did not build it check the finished component for security defects outside the catalogue, whether the company works correctly (calculations, data and flows), claims in the README that no test proves, and departures from this file. Handle every finding under the rule below, push again, and review again only the files that changed substantially. Small fixes and documentation changes need no separate review.
4. Update `lab/README.md`, `lab/architecture.md` and `ROADMAP.md` where they describe the component.

Independent pieces of work, such as research across many sources or a review, can run in parallel. Building runs in sequence, because each component depends on the conventions and data of the last.

## Verification

| Area | Command |
|---|---|
| All shared checks, on Linux | `python tools/checks/run.py`, or name some of them, for example `python tools/checks/run.py catalog links`; add `--committed` before a push to check exactly what it publishes |
| Server scripts on Windows PowerShell 5.1 | `python tools/checks/windows_powershell.py` on Windows, before any Zone A run; also the `windows-powershell` job of repository checks |
| Catalog and generated docs | `python tools/build_catalog.py --check` |
| Documentation site | `python tools/build_site.py && zensical build --strict --config-file build/site.yml` |
| Secrets | `gitleaks git --redact .` |
| Workflow actions | `python tools/checks/run.py lockfile` finds an action missing from `.github/workflows/actions.lock`; after adding or changing a `uses:`, regenerate the file with `gh actions-lock`, which needs a GitHub sign-in, and never edit it by hand |
| Terraform (1.17.3) | `terraform fmt -check -recursive`, `terraform validate`, `tflint`, `checkov` in `lab/infrastructure/` |
| Zone D | `python tools/checks/run.py infrastructure` runs its Terraform and switch tests without Azure; the live tests run only in `.github/workflows/zone-d.yml`. Run `lab/infrastructure` tests on Linux only: their stand-in programs are shell scripts |
| Zone C | `python tools/checks/run.py infrastructure` runs its Terraform and switch tests without AWS; the live tests run only in `.github/workflows/zone-c.yml` |
| Monitoring platform | `lab/monitoring/new-env.py`, `docker compose up` in `lab/monitoring`, then `bash lab/monitoring/try-cluster.sh` |
| Packer (1.16.3) | `packer fmt -check -recursive -diff lab/images` |
| OrvessaPay | `.github/workflows/orvessapay.yml`: pytest per Python service, `go test ./...`, `npm run typecheck && npm test` in `web/`, then the compose end-to-end and browser tests, and the same tests on a local Kubernetes cluster with `kubernetes/deploy.py`; `python tools/checks/run.py manifests` runs the offline tests of the manifests |
| Activity simulation | `python -m pytest lab/activity` and `npm run typecheck` in `agents/browser/`, then the Windows, loan system and back office runs in `.github/workflows/activity.yml` |
| Blind seeding | `python -m pytest lab/seeding` and `python lab/seeding/seed.py check` |
| Payment switch | `pytest simulators/tests` (needs `TEST_POSTGRES_URL`), `mvn -B package` in `switch/`, then the compose end-to-end tests with the network stopped for SC-93 |
| Loan system | `dotnet test --project tests/Sendera.Lms.Tests` and `pytest tools/tests`, then the compose end-to-end, browser, bureau-stopped and rate-limit runs in `.github/workflows/loan-system.yml` |
| Settlement service | `dotnet test --project tests/Orvessa.Settlement.Tests` and `pytest tools/tests`, then the interrupted load, compose end-to-end, browser and bank-stopped runs in `.github/workflows/settlement.yml` |
| DORA register | `python -m pytest lab/dora-register` |
| Delivery | `python tools/checks/run.py delivery` assembles the company's private repository with made-up values and tests its history, workflows and scripts |

## Sessions

Start a new session for each component or program rather than continuing a long one; this file, `ROADMAP.md` and `lab/README.md` carry the state between sessions. Record a decision that is not obvious from the code in the README of the component it concerns, with the reason.

To continue in a new session, open this folder and say: "Read AGENTS.md and continue from Next up in ROADMAP.md." Before a session ends, or when a stage finishes, update Next up, commit and push, so nothing depends on the conversation.
