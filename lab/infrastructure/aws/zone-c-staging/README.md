# Zone C staging: where OrvessaPay's changes are tried

!!! abstract "What this demonstrates"
    - **Skills:** a second environment from the same Terraform modules as production, separated by account, network, state and switch, sized from what the platform asks for
    - **Standards:** CIS Controls v8.1 safeguard 16.8, PCI DSS 4.0.1 requirement 6.5.3
    - **Evidence:** [settings](main.tf), [registry and pipeline identity](pipeline.tf), [switch](switch.py), [platform module](../modules/orvessapay/main.tf), [log archive module](../modules/log-archive/main.tf), [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c-staging/tests/zone_c_staging.tftest.hcl), [test that it differs from production only in its settings](../../test_zone_c.py)

OrvessaPay tries its changes in an AWS account of its own before they reach [production](../zone-c/README.md).

**Status:** switched on completely for the first time on 2026-12-28 by [run 4](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52232446422), proven by its live tests, and switched off again 20 minutes later once the company's pipeline had deployed to it; [Proven on AWS](#proven-on-aws) has the evidence. The free part (network, storage, log archive, registry, roles and the two users) stays built. Three switch-ons before it stopped and switched themselves off: [run 1](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51970082147) on a step that cannot run in an empty account, [run 2](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51972241375) because the shared module still held production's address range, and [run 3](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52225857743) after 11 minutes of the hourly part, on a firewall rule that AWS refused. [What the failures changed](#what-the-first-attempts-changed) says what keeps them from coming back.

## Proven on AWS

[Run 4](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52232446422) on 2026-12-28, at commit 1edc6d3. The switch-on took 28 minutes: 11 for the part charged by the hour, 5 to start the platform and 4 to load the synthetic population.

| What | Evidence |
|---|---|
| One merchant payment is correct from request to reconciliation | A request for MYR 42.70 was paid and posted as one ledger transaction, after which all 2,214 wallets reconciled with no mismatch, as in production |
| The platform works on one node | Its 16 end-to-end tests passed inside the cluster, and the identity pod reached Keycloak while another service, the cluster's API and the node's AWS identity stayed out of its reach |
| The open checks | [The live checks](live/check_staging_open.py) passed: the customer API answered with staging's own certificate, the database has no public address and is encrypted, the documents are private, the committed key of SC-29 works and may do nothing, and the pipeline's key of SC-60 works within its own task |
| SC-98 is in place | The private repository's `main` has no protection and no required review |
| An address outside the allowlist is refused | Once the build machine was shut out, [the closed checks](live/check_staging_closed.py) found the load balancer, the cluster's API and the export bucket refusing it |
| The pipeline deploys through the tunnel | The company's "Deploy to staging" ran for the `kyc` service by hand and completed. In AWS, staging's registry then held a new image tagged with the company's commit, the run and the attempt, and the `kyc` deployment ran exactly that image, one of one ready. Only the list of the company's runs was looked at, not their logs, so that nothing of the sealed draw was seen |
| Switching off removes everything charged by the hour | [The off workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52237286163) took 12 minutes. A count by hand of staging, the security account and production, of which no record is published, found no instance, disk, snapshot, address, cluster, database, load balancer, NAT gateway, interface endpoint, network interface or stored secret, and `orvessapay-ci` without a key. The same was found after run 3 had switched itself off |

Both sessions of the day were charged for about 70 minutes together, about US$0.35 at the list prices below.

## Not proven yet

| What | Waits for |
|---|---|
| SC-59 on a live system: a pull request whose changed build script runs with the deployment key | A pull request made for it, at a later session. Until then SC-59 is held in place by the [delivery tests](../../../delivery/test_build.py) only |
| SC-60 leading to the whole staging account | An exercise; the policies allow it, nobody has tried it |

## How it differs from production

| Setting | Production | Staging |
|---|---|---|
| Account | `orvessa-zone-c-prod` | `orvessa-zone-c-staging` |
| Network | 10.50.0.0/16 | 10.51.0.0/16 |
| Worker nodes | Two t3.large | One t3.large |
| Switch-off tag | `zone-c` | `zone-c-staging`, so switching one off leaves the other alone |
| Firewall | AWS WAF with AWS's managed rules in front of the load balancer | None, because the company states a firewall for its public API only |
| Monitoring | Elastic Security | None, which is SC-99; its trail, flow logs and load balancer log go to an archive of their own in the security account |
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
| SC-99 | [main.tf](main.tf), [the on workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-staging.yml) | Nothing watches staging or the pipeline that deploys to it. CloudTrail, flow and load balancer logs reach an archive in the security account that nothing reads, the cluster's audit log stays in staging's own CloudWatch, container logs are lost with the node, and the company's pipeline runs are collected nowhere. Production's logs reach Elastic Security, so an attacker who comes in through the pipeline or the committed key is unseen in staging. The reason given is a common one: staging holds no real customers | [Test](../../test_zone_c_staging.py) that staging starts none of the log shipping that production starts |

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

Cluster and database logs add about US$0.55 a gigabyte. The one node carries what two carry in production, so it is likelier to work above its baseline, which is charged up to US$0.05 per processor hour more. While off, buckets, logs and images that wait to be deleted cost a few cents a month. The shared module also gives staging an empty release bucket for the Android app; only production's switch-on ships the app.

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

The platform's fourteen deployments, with the support assistant and its tool server added after run 4, ask for 2.25 GB of memory and 0.9 processors together, and their limits add up to 7.25 GB, which is the sum of the settings in the [manifests](../../../applications/orvessapay/kubernetes/base/services.yaml). One t3.large has 8 GB and two processors. Measured by run 4 after all its tests, the one worker node had 1,616 MiB of memory in use and 6,203 MiB free, and used 0.08 of a processor, so one node is enough for staging's work.
