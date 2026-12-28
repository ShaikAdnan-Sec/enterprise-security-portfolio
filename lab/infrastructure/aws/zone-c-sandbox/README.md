# Zone C sandbox: the account OrvessaPay's engineers experimented in

!!! abstract "What this demonstrates"
    - **Skills:** building a weakness that is decided by a sealed random draw without the builder learning the result, silent automation, guarding a free build against anything charged by the hour
    - **Standards:** CIS AWS Foundations Benchmark v5.0.0 recommendations 1.13 (access keys rotated every 90 days or less) and 3.1 (CloudTrail enabled in all regions), CIS Controls v8.1 safeguards 1.1, 5.3 and 8.2, MITRE ATT&CK T1562.008 and T1078.004
    - **Evidence:** [settings](main.tf), [build](build.py), [workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-sandbox.yml), [Terraform tests of both outcomes](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c-sandbox/tests/zone_c_sandbox.tftest.hcl), [tests of the build and the workflow](../../test_zone_c_sandbox.py)

The organisation gave OrvessaPay's engineers an account, `orvessa-sandbox`, to try ideas outside staging and production. In December 2026 a Lead Software Engineer used it for a first version of the daily settlement report merchants had asked for. What is left of that experiment is a bucket with its [notes](files/README.txt) and [test samples](files/samples/settlement-2026-12-01.csv).

**Status:** built in AWS on 2026-12-28 by [run 1](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52256534852) of its workflow, after an independent review, with what the sealed draw decided. The build took two minutes. A count of every account afterwards, of which no record is published and which looks at nothing that differs by outcome, found nothing charged by the hour; the experiment's bucket and the archive in the security account were the only new items.

## What the draw decides

SC-32 is a variant: the [sealed draw](../../../seeding/README.md) decides whether this build carries it, and the result is not stated before the reveal.

| | With SC-32 | Without SC-32 |
|---|---|---|
| CloudTrail | No trail, so nothing the account does is recorded beyond the 90 days of management events AWS keeps in any account | A trail in every region with log file validation, writing to an archive in the security account |
| Users | `hannah.nguyen` under the path `/engineers/`, the engineer's own user, with an access key that is never rotated or used and everything the account allows | None |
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
| The draw is not told | The build writes the variable from the draw into a private file and says the same words whatever was drawn, also when it fails. It shows Terraform's output only for what both outcomes share, and builds the rest silently. The security account holds an archive of the same name in both outcomes, so the lab's counts, which list names only, tell nothing. What the archive holds and how large it is would tell, so they are not looked at before the reveal. The silent step may take a few seconds more or less in one outcome than in the other |

## Building it

[Zone C sandbox](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-sandbox.yml) runs by hand on `main` and waits for the same approval as Zone C. GitHub signs in as Zone C's build identity, which takes `lab-zone-c-sandbox-build` in the sandbox and in the security account. The state is `aws/zone-c-sandbox.tfstate`, which the plan role cannot read.

Before the first build the owner, signed in as the lab administrator, applies the [bootstrap](../bootstrap/main.tf), which lets Zone C's identity hold this state and take these roles, and [zone-c-identity](../zone-c-identity/main.tf), which creates the roles, and stores the sandbox's account number from its `account_ids` output as the repository variable `AWS_SANDBOX_ACCOUNT_ID`.

| Step | What it does |
|---|---|
| Read the draw | The seed is read through the reader role and checked against the published hash; the sandbox's variable is written to a private file and the selection is deleted |
| What both outcomes share | The archive and the experiment are planned and built with Terraform's output shown, refused if the plan holds anything charged by the hour |
| The rest | The whole sandbox is planned, checked the same way and built without any output |
| A state Terraform could not save | Pushed again after a failure, without output |

When the silent step fails, the log says only that it failed, because Terraform's own message would name the trail or the user. Everything that can fail without telling the outcome is built in the step before, with its output, and both outcomes are tested offline, so a silent failure is left to the trail or to four IAM resources. Its cause is found by running the step again with its output, which shows the result and so waits until the reveal.

## Switching off

The sandbox has no switch-off and no scheduled check, unlike the zones. Nothing in it is charged by the hour, and the only key in it can do nothing while its boundary stands. An exercise that lifts the boundary starts by giving the sandbox a switch-off that removes whatever the key started, whether or not it carries a tag. The off roles that the roles module creates for every zone are not used here.

## Cost

At most a few cents a month. The first trail of an account records management events for free, but its log files and their digests are stored in the security account's archive for a year. IAM costs nothing, and the bucket holds two small files. The sandbox is kept, because it is never charged by the hour and the key has to grow old.

## Not proven yet

| What | Waits for |
|---|---|
| An old key | Time. A key made at the first build is 0 days old, so a check for keys older than 90 days, such as CIS 1.13, finds it only 90 days after that build |

## Tests

| What | How |
|---|---|
| Both outcomes | [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c-sandbox/tests/zone_c_sandbox.tftest.hcl) build each with mocked providers: with SC-32 no trail and the user with its key, admin policy and boundary; without it the trail and no user; in each the same archive and experiment |
| The build | [pytest](../../test_zone_c_sandbox.py) with a stand-in for Terraform: the same words for both outcomes, output shown only for resources that do not depend on the draw, nothing of Terraform's output on a silent failure, a plan with something charged refused without naming it, a state Terraform could not save pushed again, the variables never written inside the repository |
| The workflow | The draw is read before anything else and deleted, nothing prints it, Terraform runs only through the build, and the summary says nothing about what was built |
| The story | The owner of the key is an active engineer of OrvessaPay in the [synthetic workforce](../../../population/README.md) and is named in the experiment's notes; the samples add up |
