# Delivery: OrvessaPay's private repository and pipeline

!!! abstract "What this demonstrates"
    - **Skills:** GitHub Actions pipeline design and its attack paths, supply-chain threat modelling, reproducible Git history, credentials in history, testing a weakness so that it cannot vanish by accident
    - **Standards:** MITRE ATT&CK T1195.001, T1195.002 and T1552.001, OWASP Top 10 CI/CD Security Risks (CICD-SEC-3, CICD-SEC-4 and CICD-SEC-6)
    - **Evidence:** [assembler](build.py), [history](history.yaml), [the App's tool](repository.py), the company's [workflows](company/.github/workflows/) and [scripts](company/ci/), [tests](test_build.py)

OrvessaPay's engineers keep their code in a private repository of the GitHub organisation `orvessa-group`. A private repository cannot be opened by a visitor, so everything in it comes from the files here: the platform's own [source](../applications/orvessapay/README.md), the company's files under [company](company/), and a [history](history.yaml) of sixteen commits between February and October 2026 by engineers of the [synthetic workforce](../population/README.md).

**Status:** the repository is assembled here, and on 2026-12-26 a copy with made-up values was published to `orvessa-group/orvessapay` and passed its own tests there. On 2026-12-27 GitHub also accepted the history with a real, since deleted, key in it. On 2026-12-28 the pipeline made its first deployment to [staging](../infrastructure/aws/zone-c-staging/README.md#proven-on-aws): "Deploy to staging", started by hand for the `kyc` service, built and pushed a new image through the tunnel, and staging's `kyc` deployment ran it. A pull request that shows SC-59 reaching the deployment key has not been made yet; until then SC-59 is held in place by its test only.

## How a change reaches staging

| Step | Workflow | What happens |
|---|---|---|
| Pull request | [tests.yml](company/.github/workflows/tests.yml) | Tests of every service and both web applications, without any secret |
| Pull request | [preview.yml](company/.github/workflows/preview.yml) | Builds a preview image of each changed service and pushes it to the registry |
| Merge to `main` | [deploy-staging.yml](company/.github/workflows/deploy-staging.yml) | Runs the tests again, builds what changed since the last successful deployment, pushes them to the registry and rolls them out one after the other |

The cluster's API accepts allowlisted addresses only, and GitHub's machines are not among them. [deploy.sh](company/ci/deploy.sh) therefore reaches it through a Session Manager tunnel over the gateway instance, so nothing is opened for the pipeline.

## Seeded conditions

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-29 | `config/staging.env`, March to April 2026 | A database password and an AWS key were committed with the wallet API and removed 26 days later. They are still in the history | [Test](test_build.py) that the files are clean and the history is not |
| SC-59 | [preview.yml](company/.github/workflows/preview.yml) | The preview runs for every pull request with `pull_request_target`, checks out the contributor's code and runs its scripts while the deployment keys are present. The reason given is a common one: the registry login is not available to forks | [Test](test_build.py) |
| SC-60 | [deploy-staging.yml](company/.github/workflows/deploy-staging.yml) | The pipeline signs in to AWS with stored keys that do not expire, although GitHub offers short-lived ones. With SC-59, a pull request is enough to reach them, and [staging's README](../infrastructure/aws/zone-c-staging/README.md#seeded-conditions) says how far they lead | [Test](test_build.py) |
| SC-98 | The private repository's settings | `main` has no protected branch and no required review. GitHub offers neither for private repositories on its free plan, so the fix costs the Team plan, listed at US$4 a user a month in December 2026 | `repository.py unprotected`, which fails once the branch is protected. The switch-on only turns that into a warning, on purpose: it must not end a paid session |
| SC-99 | Outside the repository | Nothing collects the pipeline's runs, and staging's logs reach no monitoring; [staging's README](../infrastructure/aws/zone-c-staging/README.md#seeded-conditions) has the details | [Test](../infrastructure/test_zone_c_staging.py) that neither the company's workflows and scripts nor staging send anything to monitoring |
| SC-61 | Every workflow | A variant: actions of other publishers named by version tag. Whether it is present is decided by the sealed draw and is not stated before the reveal; both outcomes are tested | [Test](test_build.py) of both outcomes |
| SC-63 | `web/common/package.json` | A variant: the web applications share an internal package whose name is not reserved, so anyone could register it publicly and wait for an installation that does not find the internal one. Without the variant the name belongs to the company's own scope, which is bound to its registry | [Test](test_build.py) of both outcomes |

The catalogue's safety note for SC-63 speaks of a private package registry. This build needs none: the package always comes from its own folder, so the free name is real but an installation of a stranger's package cannot be shown here. The note stays as it is until the reveal, because the sealed draw's published hash covers it.

The sealed draw is applied when staging is switched on. The assembler prints the same words whatever was drawn, and the repository is not looked at between a switch-on and the reveal; both are a discipline, not a control, since the owner could open it.

## Safe by design

| Rule | How |
|---|---|
| No credential reaches this public repository | The template holds names in place of values. The values come from a file outside the repository, and the assembler refuses to write inside it |
| The key in the history can do nothing outside the scenario | It will belong to a user with a boundary that denies everything; it is created with staging |
| The company's files do not speak of the lab | The assembler stops at any scenario ID or lab wording, and leaves out the platform's tests that hold a weakness in place |
| Nobody can use the free package name against this lab | Every installation takes the package from its own folder. On 2026-12-26 a clean installation of each outcome fetched 139 packages and never asked a registry for this one; a test keeps the folder in place and `npm install` out of the pipeline |
| Nothing can be charged | The organisation has no payment method, and its spending limits are zero |

## Who may write it

The lab's automation writes the private repository as a GitHub App, `orvessa-lab-delivery`. It is not a person, its sign-ins end after an hour, and [repository.py](repository.py) asks for only the permissions of the task at hand.

| Limit | Shown on 2026-12-26 by `repository.py limits` |
|---|---|
| One repository | It lists `orvessa-group/orvessapay` and nothing else |
| Four permissions | Contents, workflows, secrets and variables of that repository |
| Nothing else | It was refused the organisation's other private repository, the organisation's secrets, the repository's deploy keys and the organisation's Apps |

Its private key is kept encrypted in the security account. It is not in the staging account, because staging is attacked in later exercises and whoever takes it over would get the key as well.

## What the free plan allows

Tried on 2026-12-26 in a private repository of the organisation, because GitHub's documentation leaves it open.

| Question | Answer |
|---|---|
| Do repository secrets reach a workflow? | Yes |
| Does `pull_request_target` run, which GitHub blocks by default in public repositories since December 2026? | Yes. With the opt-out that `actions/checkout` demands, it ran the branch's code while a stored value was present |
| Can a workflow get a short-lived identity? | Yes. Its subject carries the owner's and the repository's numbers. A `pull_request_target` run gets the subject of a pull request, so a cloud role that trusts pull requests would trust SC-59 as well: replacing the keys of SC-60 is not enough on its own |

Protected branches, environment secrets and required reviewers are not part of the free plan for private repositories, which is SC-98.

## Assemble it

```
pip install -r lab/delivery/requirements.txt
python lab/delivery/build.py --out ../orvessapay --leak ../leak.json
python -m pytest lab/delivery
```

`leak.json` gives a value for each name in the [template](company/config/staging.env.template). The same input always gives the same commits.

## Decisions

| Decision | Reason |
|---|---|
| A GitHub App with a stored key, not a personal token | A token would act as the owner. GitHub also lets an App trust a workflow without any key, since 2026-12-18 as a preview and only for workflows of the App's own organisation; the lab's workflows live elsewhere |
| The App's key is stored in AWS Systems Manager, not in AWS KMS | A key in KMS can sign and never be read, for US$1 a month. The App can change one private repository of made-up code, so the free store is enough |
| The repository is assembled from files here | A reader can check what the private repository holds, and it can be built again after an exercise has changed it |
| The workflows carry the reason a real team would give for each shortcut | A weakness that nobody would defend teaches nothing about finding and fixing one |
| The platform's Kubernetes files, simulators and end-to-end tests stay out | The platform team owns the cluster in this story, and the simulators belong to the lab |
