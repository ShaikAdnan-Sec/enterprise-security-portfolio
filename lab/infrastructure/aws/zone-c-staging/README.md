# Zone C staging: where OrvessaPay's changes are tried

!!! abstract "What this demonstrates"
    - **Skills:** a second environment from the same Terraform modules as production, separated by account, network, state and switch, sized from what the platform asks for
    - **Standards:** CIS Controls v8.1 safeguard 16.8, PCI DSS 4.0.1 requirement 6.5.3
    - **Evidence:** [settings](main.tf), [registry and pipeline identity](pipeline.tf), [switch](switch.py), [platform module](../modules/orvessapay/main.tf), [log archive module](../modules/log-archive/main.tf), [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c-staging/tests/zone_c_staging.tftest.hcl), [test that it differs from production only in its settings](../../test_zone_c.py)

OrvessaPay tries its changes in an AWS account of its own before they reach [production](../zone-c/README.md).

**Status:** written and tested offline with stand-in providers: the environment, the registry, the switch, its workflows and its live checks. The roles that build it and switch it off exist in AWS since 2026-12-26; nothing else does. [Run 1](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51970082147) on 2026-12-26 stopped after 22 seconds of building, before anything charged by the hour: a step that gives production's resources their new names cannot run in an empty account. It switched itself off, and the step now runs only where old names remain.

## How it differs from production

| Setting | Production | Staging |
|---|---|---|
| Account | `orvessa-zone-c-prod` | `orvessa-zone-c-staging` |
| Network | 10.50.0.0/16 | 10.51.0.0/16 |
| Worker nodes | Two t3.large | One t3.large |
| Switch-off tag | `zone-c` | `zone-c-staging`, so switching one off leaves the other alone |
| Monitoring | Elastic Security | None; its trail, flow logs and load balancer log go to an archive of their own in the security account |
| Lab authority | Its own | Its own, so a certificate of one is not trusted in the other. Both use the names under `orvessapay.example`, which never exist outside a client's own settings |

Everything else is the same code. The seeded conditions SC-30 and SC-31 belong to that code, so staging carries them too.

## What the delivery pipeline uses

[OrvessaPay's private repository](../../../delivery/README.md) deploys here.

| Part | What it is | Lives |
|---|---|---|
| Registry | One private repository per service. A tag cannot be used twice, images are scanned when they are pushed, and they are deleted after a day | Always; a few cents while it holds images |
| User `orvessapay-ci` | Pushes images, finds the cluster, forwards one port through the gateway instance, and works in the `orvessapay` namespace with the rights EKS calls edit, which include reading the services' secrets | Always, without a key |
| Its key | The stored key of SC-60 | One session: the switch-off deletes it |
| User `orvessapay-wallet-dev` | Owner of the key in the repository's history. A boundary denies it everything | Always |

## Seeded conditions

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-29 | [pipeline.tf](pipeline.tf) | The AWS key in the company repository's history still works. The lab's boundary, which no real company would have, keeps it from doing anything until an exercise lifts it | Terraform test |
| SC-60 | [running.tf](running.tf) | The pipeline deploys with a stored key that does not expire. Whoever gets it can read the secrets of every service in staging | Terraform test |

## Switching on

[Zone C staging on](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-staging.yml) works as production's workflow does and asks for the same approval. What is different:

| Step | What it does |
|---|---|
| Pipeline off | The company's pipeline is told to wait, so that it does not deploy to a half-built environment |
| Load and test | The same synthetic population and the same tests as in production |
| Live checks | [The committed key](live/check_staging_open.py) works and may do nothing, and the pipeline's key works within its own task |
| Size | The memory and processor use of the one worker node is written to the run's summary |
| Company repository | It is assembled with what the sealed draw decides and with the key and password that were once committed, and replaces the private repository. Nothing of it is shown |
| Pipeline key | Stored in the private repository as a secret, without appearing in the log |
| Closing | The build machine is shut out, an [outside address](live/check_staging_closed.py) must be refused, and only then may the pipeline deploy |

## Cost

List prices for Malaysia from the AWS price list, in US dollars before tax. The parts marked were read again on 2026-12-26.

| While on | Per hour |
|---|---|
| EKS control plane, standard support (read again) | 0.100 |
| One t3.large worker node | 0.095 |
| Load balancer, with one capacity unit (read again) | 0.031 |
| PostgreSQL, db.t4g.micro (read again), with 20 GB | 0.026 |
| Three public addresses (read again) | 0.015 |
| Gateway instance, t4g.nano | 0.005 |
| Disks, 38 GB | 0.005 |
| **Total** | **0.28** |

Cluster and database logs add about US$0.55 a gigabyte. While off, buckets, logs and images that wait to be deleted cost a few cents a month.

## Switching off

[switch.py](switch.py) is production's [switch](../zone-c/switch.py) with staging's names, so both are removed by the same tested code, and its [off](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-staging-off.yml) and [five-hour](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-staging-session.yml) workflows are production's with other names, which a test compares. It has one more duty: the pipeline's key is deleted with everything that is charged by the hour, and the switch-off fails if the key is still there.

## Size

The platform's twelve deployments ask for 2 GB of memory and 0.8 processors together, and their limits add up to 6.6 GB. One t3.large has 8 GB and two processors. This is the sum of the settings in the [manifests](../../../applications/orvessapay/kubernetes/base/services.yaml), not a measurement; the first switch-on measures it.
