# Delivery: OrvessaPay's private repository and pipeline

!!! abstract "What this demonstrates"
    - **Skills:** GitHub Actions pipeline design and its attack paths, supply-chain threat modelling, reproducible Git history, credentials in history, testing a weakness so that it cannot vanish by accident
    - **Standards:** MITRE ATT&CK T1195.001, T1195.002 and T1552.001, OWASP Top 10 CI/CD Security Risks (CICD-SEC-3, CICD-SEC-4 and CICD-SEC-6)
    - **Evidence:** [assembler](build.py), [history](history.yaml), the company's [workflows](company/.github/workflows/) and [scripts](company/ci/), [tests](test_build.py)

OrvessaPay's engineers keep their code in a private repository of the GitHub organisation `orvessa-group`. A private repository cannot be opened by a visitor, so everything in it comes from the files here: the platform's own [source](../applications/orvessapay/README.md), the company's files under [company](company/), and a [history](history.yaml) of fifteen commits between February and October 2026 by engineers of the [synthetic workforce](../population/README.md).

**Status:** the repository is assembled and tested here, and what GitHub's free plan allows a private repository was tried in one. The deployment to [staging](../infrastructure/aws/zone-c-staging/README.md) has not run yet, because staging does not exist in AWS yet.

## How a change reaches staging

| Step | Workflow | What happens |
|---|---|---|
| Pull request | [tests.yml](company/.github/workflows/tests.yml) | Tests of every service and both web applications, without any secret |
| Pull request | [preview.yml](company/.github/workflows/preview.yml) | Builds a preview image of each changed service and pushes it to the registry |
| Merge to `main` | [deploy-staging.yml](company/.github/workflows/deploy-staging.yml) | Builds the changed services, pushes them to the registry and rolls them out one after the other |

The cluster's API accepts allowlisted addresses only, and GitHub's machines are not among them. [deploy.sh](company/ci/deploy.sh) therefore reaches it through a Session Manager tunnel over the gateway instance, so nothing is opened for the pipeline.

## Seeded conditions

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-29 | `config/staging.env`, March to April 2026 | A database password and an AWS key were committed with the wallet API and removed 26 days later. They are still in the history | [Test](test_build.py) that the files are clean and the history is not |
| SC-59 | [preview.yml](company/.github/workflows/preview.yml) | The preview runs for every pull request with `pull_request_target`, checks out the contributor's code and runs its scripts while the deployment keys are present. The reason given is a common one: the registry login is not available to forks | [Test](test_build.py) |
| SC-60 | [deploy-staging.yml](company/.github/workflows/deploy-staging.yml) | The pipeline signs in to AWS with stored keys that do not expire, although GitHub offers short-lived ones | [Test](test_build.py) |
| SC-61 | Every workflow | A variant: actions of other publishers named by version tag. Whether it is present is decided by the sealed draw and is not stated before the reveal; both outcomes are tested | [Test](test_build.py) of both outcomes |

SC-63, an internal package name that is not reserved, is a variant that can be drawn here too and is not built yet. Until it is, the assembler refuses every sealed draw in the same way, whatever was selected, so that a refusal says nothing about the draw.

## Safe by design

| Rule | How |
|---|---|
| No credential reaches this public repository | The template holds names in place of values. The values come from a file outside the repository, and the assembler refuses to write inside it |
| The key in the history can do nothing outside the scenario | It will belong to a user with a boundary that denies everything; it is created with staging |
| The company's files do not speak of the lab | The assembler stops at any scenario ID or lab wording, and leaves out the platform's tests that hold a weakness in place |
| Nothing can be charged | The organisation has no payment method, and its spending limits are zero |

## What the free plan allows

Tried on 2026-12-26 in a private repository of the organisation, because GitHub's documentation leaves it open.

| Question | Answer |
|---|---|
| Do repository secrets reach a workflow? | Yes |
| Does `pull_request_target` run, which GitHub blocks by default in public repositories since December 2026? | Yes. With the opt-out that `actions/checkout` demands, it ran the branch's code while a stored value was present |
| Can a workflow get a short-lived identity? | Yes. Its subject carries the owner's and the repository's numbers. A `pull_request_target` run gets the subject of a pull request, so a cloud role that trusts pull requests would trust SC-59 as well: replacing the keys of SC-60 is not enough on its own |

Protected branches, environment secrets and required reviewers are not part of the free plan for private repositories.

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
| The repository is assembled from files here | A reader can check what the private repository holds, and it can be built again after an exercise has changed it |
| The workflows carry the reason a real team would give for each shortcut | A weakness that nobody would defend teaches nothing about finding and fixing one |
| The platform's Kubernetes files, simulators and end-to-end tests stay out | The platform team owns the cluster in this story, and the simulators belong to the lab |
