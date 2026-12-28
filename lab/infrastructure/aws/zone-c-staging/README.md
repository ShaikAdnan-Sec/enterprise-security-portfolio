# Zone C staging: where OrvessaPay's changes are tried

!!! abstract "What this demonstrates"
    - **Skills:** a second environment from the same Terraform modules as production, separated by account, network, state and switch, sized from what the platform asks for
    - **Standards:** CIS Controls v8.1 safeguard 16.8, PCI DSS 4.0.1 requirement 6.5.3
    - **Evidence:** [settings](main.tf), [registry and pipeline identity](pipeline.tf), [switch](switch.py), [platform module](../modules/orvessapay/main.tf), [log archive module](../modules/log-archive/main.tf), [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c-staging/tests/zone_c_staging.tftest.hcl), [test that it differs from production only in its settings](../../test_zone_c.py)

OrvessaPay tries its changes in an AWS account of its own before they reach [production](../zone-c/README.md).

**Status:** the free part (network, storage, log archive, registry, roles and the two users) is built in AWS since 2026-12-27; the part charged by the hour has never been built completely. Two switch-ons on 2026-12-26 and 27 stopped in the free part and switched themselves off: [run 1](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51970082147) on a step that cannot run in an empty account, [run 2](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51972241375) because the shared module still held production's address range. [Run 3](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52225857743) on 2026-12-28 built the free part and most of the hourly part, then stopped after 11 minutes on a firewall rule that AWS refused, and switched itself off. [What the failures changed](#what-the-first-attempts-changed) says what keeps them from coming back.

## How it differs from production

| Setting | Production | Staging |
|---|---|---|
| Account | `orvessa-zone-c-prod` | `orvessa-zone-c-staging` |
| Network | 10.50.0.0/16 | 10.51.0.0/16 |
| Worker nodes | Two t3.large | One t3.large |
| Switch-off tag | `zone-c` | `zone-c-staging`, so switching one off leaves the other alone |
| Monitoring | Elastic Security | None; its trail, flow logs and load balancer log go to an archive of their own in the security account |
| Who may build it | The same GitHub identity and the same approval as production, through a role of its own in each account. That role has wide rights in the security account, where production's logs are kept, so staging is separate from production for an attacker inside it, not for whoever controls the build |
| Lab authority | Its own | Its own, so a certificate of one is not trusted in the other. Both use the names under `orvessapay.example`, which never exist outside a client's own settings |

Everything else is the same code. The seeded conditions SC-30 and SC-31 belong to that code, so staging carries them too.

## What the delivery pipeline uses

[OrvessaPay's private repository](../../../delivery/README.md) deploys here.

| Part | What it is | Lives |
|---|---|---|
| Registry | One private repository per service. A tag cannot be used twice, images are scanned when they are pushed, and they are deleted after a day | Always; a few cents while it holds images |
| User `orvessapay-ci` | Pushes images, finds the cluster, forwards one port through the gateway instance, and works in the `orvessapay` namespace with the rights EKS calls [edit](https://docs.aws.amazon.com/eks/latest/userguide/access-policy-permissions.html), which include reading secrets and running pods as any service | Always, without a key |
| Its key | The stored key of SC-60 | One session: the switch-off deletes it |
| User `orvessapay-wallet-dev` | Owner of the key in the repository's history. A boundary denies it everything | Always |

## Seeded conditions

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-29 | [pipeline.tf](pipeline.tf) | The AWS key in the company repository's history still works. The lab's boundary, which no real company would have, keeps it from doing anything until an exercise lifts it. The database password beside it opens nothing: no database of that name exists | Terraform test |
| SC-60 | [running.tf](running.tf) | The pipeline deploys with a stored key that does not expire. Whoever gets it can read every service's secrets and run a pod as the notifications service, whose role can create a function that runs as administrator (SC-30). By the policies the key therefore leads to the whole staging account; nobody has tried it yet | Terraform test |

## Switching on

[Zone C staging on](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-staging.yml) works as production's workflow does and asks for the same approval. What is different:

| Step | What it does |
|---|---|
| Pipeline off | The company's pipeline is told to wait, so that it does not deploy to a half-built environment |
| Free part first | Everything that costs nothing is planned, refused if the plan holds a kind of resource that is charged by the hour, and built. The company's repository is published before the first paid resource starts |
| Company repository | It is assembled with what the sealed draw decides and with the key and password that were once committed, and replaces the private repository. Nothing of it is shown |
| Load and test | The same synthetic population and the same tests as in production |
| Live checks | [The committed key](live/check_staging_open.py) works and may do nothing, and the pipeline's key works within its own task |
| Size | The memory and processor use of the one worker node is written to the run's summary; a failed measurement only warns |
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

Cluster and database logs add about US$0.55 a gigabyte. The one node carries what two carry in production, so it is likelier to work above its baseline, which is charged up to US$0.05 per processor hour more. While off, buckets, logs and images that wait to be deleted cost a few cents a month.

## What the first attempts changed

| What happened | What prevents it now |
|---|---|
| Run 1: the step that gives existing resources their new names cannot run where nothing exists | It runs only while old names are in the state; tested with an old, a renamed and an empty state |
| Run 2: the module held production's address range, so no subnet fitted | The range is a setting. A test compares the network with it, and another refuses any environment's name or range in the shared modules |
| A rehearsal on 2026-12-27 found that the cluster's network policy named production's database range, which would have cut every service in staging off from its database | The range comes from Terraform, a zone that does not state it is refused, and a test keeps environments' ranges out of the manifests |
| A build of the free part by hand, meant to prove it, also started the cluster and the gateway instance for ten minutes, because a user's policy read a value that was grouped with values of the cluster. It cost about US$0.02 and was removed by the off workflow | The free part is planned first, and the switch refuses to build it if the plan holds a server, disk, address, cluster, node group, database, load balancer, NAT gateway or interface endpoint, which are the kinds the switch-off looks for. A test finds such a dependency in the code |
| The log of run 2 showed the identifier of the committed key, without its secret | Identifiers are shortened to four characters, and that key was deleted |
| Run 3: AWS refused the rule that lets the gateway instance reach the cluster's API, because its description held an apostrophe. AWS checks a description only when the rule is created, so neither a plan nor the free part could show it | The description has no apostrophe, and a [test](../../test_zone_c.py) checks every firewall description in the AWS code against the characters AWS accepts |

## Switching off

[switch.py](switch.py) is production's [switch](../zone-c/switch.py) with staging's names, so both are removed by the same tested code, and its [off](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-staging-off.yml) and [five-hour](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-staging-session.yml) workflows are production's with other names, which a test compares. It has one more duty: the pipeline's key is deleted with everything that is charged by the hour, and the switch-off fails if the key is still there. The company's pipeline is not told that staging is off: a push between two sessions fails at its sign-in, which costs nothing.

## Size

The platform's twelve deployments ask for 2 GB of memory and 0.8 processors together, and their limits add up to 6.6 GB. One t3.large has 8 GB and two processors. This is the sum of the settings in the [manifests](../../../applications/orvessapay/kubernetes/base/services.yaml), not a measurement; the first switch-on measures it.
