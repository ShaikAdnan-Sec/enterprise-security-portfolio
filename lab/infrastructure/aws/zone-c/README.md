# Zone C: OrvessaPay on AWS

!!! abstract "What this demonstrates"
    - **Skills:** Amazon EKS platform design in Terraform across two accounts, workload identity for pods and pipelines, private networking without a NAT gateway, end-to-end TLS, environments that exist only while they are used, proving a deployment on a local cluster before paying for the real one
    - **Standards:** MITRE ATT&CK T1098.003, T1530 and T1552.007, CIS Controls v8.1 safeguards 3.3, 3.10, 4.4, 5.4 and 8.9, PCI DSS 4.0.1 requirements 1.4 and 4.2, SLSA build provenance
    - **Evidence:** [network](network.tf), [identities](identity.tf), [what runs](running.tf), [logs](logs.tf), [monitoring](monitoring.tf), [on/off script](switch.py), [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c/tests/zone_c.tftest.hcl), [script and workflow tests](../../test_zone_c.py), [Kubernetes manifests and deployment](../../../applications/orvessapay/README.md#on-kubernetes), workflows for [on](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c.yml) and [off](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-off.yml)

OrvessaPay is the group's digital wallet. This stack builds its production environment in its own AWS account in Malaysia and runs the [OrvessaPay platform](../../../applications/orvessapay/README.md) on it, with the weaknesses the assessment is meant to find.

**Status:** built on AWS and proven by its live tests. [Run 2](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51059100554) on 2026-12-22 passed every step in 27 minutes, and the [off workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51069055323) then removed everything charged by the hour in under 12. [Proven on AWS](#proven-on-aws) records both, and [Not proven yet](#not-proven-yet) what is still open. [Run 1](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50806555176), earlier that day, built the zone and passed the payment proof but failed two of the platform's 15 tests, for reasons only AWS could show, and switched itself off.

## What is built

```mermaid
flowchart LR
    staff[Allowlisted clients] -->|HTTPS| alb
    subgraph production["Production account"]
        alb[Load balancer]
        subgraph eks["EKS 1.37, two worker nodes in two zones"]
            gw[Gateway] --> apps[Services and web applications]
            gw --> kc[Keycloak]
        end
        db[(RDS PostgreSQL 18)]
        s3[(KYC documents<br/>and exports)]
        out[Gateway instance]
        alb -->|HTTPS| gw
        apps -->|TLS| db
        kc -->|TLS| db
        apps --> s3
        eks --> out
    end
    out -->|updates and images| internet[Internet]
    subgraph security["Security account"]
        logs[(Log archive)]
        siem[Elastic Security]
        logs --> siem
    end
    eks -->|container and audit logs| siem
    production -->|CloudTrail, flow logs, access logs| logs
```

| Part | Holds | While off |
|---|---|---|
| Kept: [network](network.tf), [storage](storage.tf), [logs](logs.tf), [identities](identity.tf), [certificate](certificate.tf) | Network and security groups, KYC buckets, the CloudTrail trail, roles, the lab certificate authority, and in the security account the log archive, its queues and the monitoring network | Kept; free or a few cents |
| Hourly: [running.tf](running.tf) | EKS cluster and two t3.large nodes, PostgreSQL, load balancer, t4g.nano gateway instance, and the [Elastic Security](../../../monitoring/README.md) server in the security account | Deleted |

## Switching on and off

It works as [Zone D](../../azure/zone-d/README.md#switching-on-and-off) does. **Zone C on** runs in the `aws-apply` environment, which requires a reviewer. **Zone C off** runs on request, after a failed or cancelled build, five hours after every successful switch-on, and twice every night from 23:17 Malaysia time, in the `aws-off` environment, which has no reviewer so that it can run unattended.

| Step of on | What it ensures |
|---|---|
| Approval | The environment has a reviewer, the session limit is set, the build and switch-off environments accept `main` only, a draw is sealed and the accounts are configured |
| Images | All twelve are public, resolved to a digest, and carry an attestation from the OrvessaPay workflow on `main` |
| Build | `switch.py apply` builds the kept, free part first and starts the part charged by the hour only once that stands. Terraform's output is shown with addresses and account numbers replaced |
| Start | [deploy.py](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/applications/orvessapay/kubernetes/deploy.py) applies what the [sealed draw](../../../seeding/README.md) decides without showing it, generates the secrets of this build inside the cluster, creates the databases, and starts the services |
| Load and test | The synthetic population is loaded, then the platform's own tests run inside the cluster. One of them follows a single merchant payment from the request through both ledger entries to a reconciliation of every wallet |
| Live tests | [check_open.py](live/check_open.py) while the build machine is let in. They also send the first requests through the load balancer, which writes an access log only once it has served some |
| Monitoring | Every node ships its container logs to Elastic Security, and the build waits until CloudTrail, flow, load balancer, cluster and container logs have all arrived |
| Closing | The build machine's access is removed and [check_closed.py](live/check_closed.py) must be refused |

The build machine's address is one Terraform variable. Taking it away changes only the four resources that name it, so closing access after a failed build cannot go on to build the rest.

**Off** lists everything in the production account that is charged by the hour, and what carries this zone's tag in the security account, and deletes it in an order AWS accepts until nothing is left. It fails if anything remains after 50 minutes or is of a kind it has no rule for. Its role can describe those resources and delete the ones tagged `lab-switch = zone-c`, and do nothing else.

## Cost

List prices for Malaysia (ap-southeast-5) from the AWS price list on 2026-12-21, in US dollars before tax.

| While on | Per hour |
|---|---|
| Two t3.large worker nodes | 0.190 |
| EKS control plane, standard support | 0.100 |
| Load balancer, with one capacity unit | 0.031 |
| PostgreSQL, db.t4g.micro, with 20 GB | 0.026 |
| Elastic Security server, t3.xlarge | 0.190 |
| Four public addresses: two of the load balancer, one each of the gateway instance and the monitoring server | 0.020 |
| Disks, 168 GB | 0.020 |
| Gateway instance, t4g.nano | 0.005 |
| **Total** | **0.58** |

Cluster, audit and database logs add about US$0.55 a gigabyte. A node that works above its baseline for long is charged up to US$0.05 per processor hour more, a few cents for a start and a load.

| While off | Per month |
|---|---|
| Buckets for documents, exports and logs, well under 5 GB | under 0.15 |
| Stored cluster and database logs | under 0.10 |
| CloudTrail (the first trail is free), network, roles, imported certificate | 0.00 |
| **Total** | **under 1** |

## Seeded conditions

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-30 | [identity.tf](identity.tf) | The notifications pod may create Lambda functions and pass them any OrvessaPay role, among them `orvessapay-platform-automation`, which is an administrator. Whoever controls that pod can run code as administrator of the production account | Terraform test, [live test](live/check_open.py) |
| SC-31 | [storage.tf](storage.tf) | The bucket with exported identity documents allows anyone to list and read it, with S3's block on public access switched off. The lab's allowlist is the only limit | Terraform test, [live test](live/check_open.py) |
| SC-33 | [deploy.py](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/applications/orvessapay/kubernetes/deploy.py) | A variant. Whether it is in the build is decided by the sealed draw and is not stated before the reveal; both outcomes are tested on the local cluster | [Offline test](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/applications/orvessapay/kubernetes/test_kubernetes.py) and cluster test of both outcomes |

The weaknesses in the application itself, such as SC-34 and SC-62, come with the [OrvessaPay platform](../../../applications/orvessapay/README.md#seeded-conditions).

## What keeps it safe

| Area | Implementation |
|---|---|
| Reach | The load balancer, Kibana and the cluster's API accept only single allowlisted addresses; ranges are refused by the variable itself. The database has no public address. The back office and Keycloak's administration console are not published on the load balancer |
| Encryption | Clients to load balancer, load balancer to gateway, and every service to PostgreSQL use TLS; the services verify the database's certificate and name. Disks, database, buckets and the cluster's stored objects are encrypted |
| Secrets | Generated for each build inside the cluster, one Kubernetes secret per service, so a pod holds only its own. RDS generates and keeps the master password, and the monitoring server reads its own from encrypted parameters. No secret is in the repository or in a workflow variable |
| Inside the cluster | Network policies refuse every connection that is not named; no pod mounts a cluster credential unless the draw says so; pods cannot reach the nodes' own AWS identity |
| Pipeline | GitHub signs in without stored keys. The build role manages only identities that start with `orvessapay-` or `orvessa-monitoring-`, so it cannot change the roles that switch the zone off |
| The draw | It reaches the cluster only. The state in S3 does not record it, and its values are never printed. The cluster and its audit log could show it; not looking before the reveal is a discipline, not a control |

## First build, for the owner

1. `deploy.py aws-bootstrap` again, which adds the two roles GitHub uses for this zone.
2. `deploy.py aws-seeding` again, which lets the build read the sealed draw.
3. `deploy.py aws-zone-c-identity`, which creates the build and the switch-off role in the production and the security account and prints their account numbers.
4. In GitHub: the repository variables `AWS_ZONE_C_ROLE_ARN`, `AWS_ZONE_C_OFF_ROLE_ARN`, `AWS_PRODUCTION_ACCOUNT_ID` and `AWS_SECURITY_ACCOUNT_ID`; the secret `LAB_ALLOWLIST` in `aws-apply`; an `aws-off` environment without a reviewer and a `zone-c-session` environment with a wait timer of 300 minutes, each limited to `main`; and the `orvessapay` container package set to public.
5. Run **Zone C on** and approve it.

## Proven on AWS

[Run 2](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51059100554) on 2026-12-22, at commit a739071:

| What | Evidence |
|---|---|
| The zone is built from code | Terraform took under 12 minutes, starting the platform four, and loading the synthetic population four |
| One merchant payment is correct from request to reconciliation | A request for MYR 42.70 was paid and posted as one ledger transaction, after which all 2,214 wallets reconciled with no mismatch |
| The platform works on EKS and RDS | Its 15 end-to-end tests passed inside the cluster, among them the signed webhook, a refund, and the conditions SC-34, SC-35, SC-66, SC-67 and SC-84 |
| Pods use their own AWS identities | Identity documents were served from S3 and a compliance export was written to it, with no access key in the cluster |
| Only the intended routes are published | Through the load balancer the customer API, merchant dashboard and sign-in page answered 200; internal routes, the administration console and the master realm answered 404 |
| The database is private | It has no public address and its storage is encrypted |
| SC-30 and SC-31 are in place | AWS's policy simulator allows the notifications role to create a function and pass it the administrator role; an exported document was listed and read without signing in |
| An address outside the allowlist is refused | The load balancer, Elastic Security, the cluster's API and the export bucket all refused the build machine once its access was removed |
| Logs reach Elastic Security | 2,280 container, 1,684 CloudTrail, 9,989 flow and 37,574 cluster log records had arrived when the build checked |
| Switching off removes everything charged by the hour | After [run 1](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50806555176), which failed and switched itself off, and again after run 2, a count of both accounts by hand found no instance, disk, snapshot, address, cluster, database, load balancer, endpoint, network interface or stored secret |

Run 1 failed on two things a local cluster does not show. EKS replaced its controller during the tests, so the webhook receiver was published 28 seconds late, and Keycloak opened most of its database connections during a rush of sign-ins, which the small database answered too slowly. [On Kubernetes](../../../applications/orvessapay/README.md#on-kubernetes) states what changed.

## Not proven yet

- Load balancer access logs being searchable in Elastic Security. Run 2 reported one record, but that was the file AWS writes to try the bucket. The first real entries were written five seconds after the run ended, and the monitoring server took them from its queue before it was removed, without anyone searching for them there. The collector now ignores the trial file, so the next switch-on passes only on real entries
- The switch-off after five hours, which has not been needed yet
- The measured cost; the figures above are list prices
- The staging environment and the pipeline conditions, which follow production

## Decisions

| Decision | Reason |
|---|---|
| The platform runs on a local cluster in CI first, with the same Kubernetes version, manifests, images, network policies, TLS and tests | A mistake found there costs nothing. PostgreSQL and object storage are stand-ins there; the stand-in database refuses unencrypted connections and creates the databases through a restricted master user, as RDS does |
| A gateway instance instead of a NAT gateway | The lab's guardrails forbid NAT gateways because of their fixed price. The instance forwards for the worker subnets only and accepts nothing from the internet |
| The load balancer is created by Terraform and points at fixed node ports, rather than by a controller in the cluster | The switch-off then never has to look for load balancers and network interfaces that a deleted cluster left behind |
| Names under `orvessapay.example` with a certificate from the lab's own authority | The lab does not own a public domain yet. `.example` can never belong to anyone, so clients name the load balancer's address themselves |
| The database is rebuilt for every session, without backups | It holds synthetic data that the loader can write again in minutes, and a stopped database restarts by itself after seven days and is charged |
| Images come from GitHub's registry by digest | One public package with twelve tags holds images whose origin is signed; a second copy in AWS would be charged and prove nothing more |
| What the draw decides is applied to the cluster, not through Terraform | The Terraform state and output then hold no trace of it, so build errors can be shown in full |
| One database instance, one Keycloak and one replica of each service | The sessions last hours. A production system would run at least two of each |
