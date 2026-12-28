# Zone C sandbox: the account OrvessaPay's engineers experimented in

!!! abstract "What this demonstrates"
    - **Skills:** building a weakness that is decided by a sealed random draw without the builder learning the result, silent automation, guarding a free build against anything charged by the hour
    - **Standards:** CIS AWS Foundations Benchmark v5.0.0 recommendations 1.13 (access keys rotated every 90 days or less) and 3.1 (CloudTrail enabled in all regions), CIS Controls v8.1 safeguards 1.1 and 8.2, MITRE ATT&CK T1562.008
    - **Evidence:** [settings](main.tf), [build](build.py), [workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-sandbox.yml), [Terraform tests of both outcomes](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c-sandbox/tests/zone_c_sandbox.tftest.hcl), [tests of the build and the workflow](../../test_zone_c_sandbox.py)

The organisation gave OrvessaPay's engineers an account, `orvessa-sandbox`, to try ideas outside staging and production. In December 2026 a Lead Software Engineer used it for a first version of the daily settlement report merchants had asked for. What is left of that experiment is a bucket with its [notes](files/README.txt) and [test samples](files/samples/settlement-2026-12-01.csv).

**Status:** built in code and tested offline in both outcomes; not built in AWS yet.

## What the draw decides

SC-32 is a variant: the [sealed draw](../../../seeding/README.md) decides whether this build carries it, and the result is not stated before the reveal.

| | With SC-32 | Without SC-32 |
|---|---|---|
| CloudTrail | No trail, so nothing the account does is recorded beyond the 90 days of management events AWS keeps in any account | A trail in every region with log file validation, writing to an archive in the security account |
| Users | `sandbox-hannah.nguyen`, the engineer's own user, with an access key that is never rotated and everything the account allows | None |
| Everything else | The same: the experiment's bucket and files, and an archive in the security account | |

The key is created when the sandbox is first built and is never replaced, so its age, as AWS shows it, is real.

## Seeded conditions

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-32 | [main.tf](main.tf) | A variant: a forgotten account with no CloudTrail and an old access key. The engineer still works for OrvessaPay, so nothing in the leaver process would ever look at it | Terraform tests of both outcomes |

## Safe by design

| Rule | How |
|---|---|
| The key can do nothing outside an exercise | A boundary that denies every action, as for [SC-29](../zone-c-staging/README.md#seeded-conditions). An exercise lifts it on purpose |
| The key's secret goes nowhere | The stack has no outputs, so the secret stays in the encrypted state, which only the build identity and the administrators of the management account can read |
| Nothing charged by the hour | The build plans first and refuses the plan if it holds a server, disk, address, cluster, node group, database, load balancer, NAT gateway or interface endpoint, the same kinds the switch-offs look for |
| The draw is not told | The build writes the variable from the draw into a private file, never prints Terraform's plan or its output, and says the same words whatever was drawn, also when it fails. The security account holds the same archive in both outcomes, so the lab's counts of what exists there tell nothing either |

## Building it

[Zone C sandbox](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-sandbox.yml) runs by hand on `main` and waits for the same approval as Zone C. GitHub signs in as Zone C's build identity, which takes `lab-zone-c-sandbox-build` in the sandbox and in the security account. Those roles come from [zone-c-identity](../zone-c-identity/main.tf), and the state is `aws/zone-c-sandbox.tfstate`, which the plan role cannot read.

| Step | What it does |
|---|---|
| Read the draw | The seed is read through the reader role and checked against the published hash; the sandbox's variable is written to a private file and the selection is deleted |
| Plan and refuse | Terraform plans; a plan with anything charged by the hour is refused without naming it |
| Build | Terraform applies the plan it checked |

When a step fails, the log says which step failed and nothing else, because Terraform's own message would name what is being built. Both outcomes are tested offline so that this is rare, and the cause is found by running the step again with its output, which shows the result and so waits until the reveal.

## Cost

Nothing while it exists: the first trail of an account records management events for free, IAM costs nothing, and the bucket holds two small files. It is kept and never switched off, because it is never charged by the hour and the key has to grow old.

## Tests

| What | How |
|---|---|
| Both outcomes | [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c-sandbox/tests/zone_c_sandbox.tftest.hcl) build each with mocked providers: with SC-32 no trail and the user with its key, admin policy and boundary; without it the trail and no user; in both the archive and the experiment |
| The build | [pytest](../../test_zone_c_sandbox.py) with a stand-in for Terraform: the same words for both outcomes, nothing of Terraform's output on a failure, a plan with something charged refused without naming it, the variables never written inside the repository |
| The workflow | The draw is read before anything else and deleted, nothing prints it, Terraform runs only through the build, and the summary says nothing about what was built |
| The story | The owner of the key is an active engineer of OrvessaPay in the [synthetic workforce](../../../population/README.md) and is named in the experiment's notes; the samples add up |
