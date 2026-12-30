# Zone C: OrvessaPay on AWS

!!! abstract "What this demonstrates"
    - **Skills:** Amazon EKS platform design in Terraform across two accounts, workload identity for pods and pipelines, private networking without a NAT gateway, TLS up to the gateway and to the database, environments that exist only while they are used, proving a deployment on a local cluster before paying for the real one
    - **Standards:** MITRE ATT&CK T1098.003, T1530 and T1552.007, CIS Controls v8.1 safeguards 3.3, 3.10, 4.4, 5.4 and 8.9, PCI DSS 4.0.1 requirements 1.4 and 4.2, SLSA build provenance
    - **Evidence:** [network](../modules/orvessapay/network.tf), [identities](../modules/orvessapay/identity.tf), [what runs](../modules/orvessapay/running.tf), [log archive](../modules/log-archive/main.tf), [monitoring](monitoring.tf), [on/off script](switch.py), Terraform tests of the [platform](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/modules/orvessapay/tests/orvessapay.tftest.hcl) and of [production](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c/tests/zone_c.tftest.hcl), [script and workflow tests](../../test_zone_c.py), [Kubernetes manifests and deployment](../../../applications/orvessapay/README.md#on-kubernetes), workflows for [on](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c.yml) and [off](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-c-off.yml)

OrvessaPay is the group's digital wallet. This stack builds its production environment in its own AWS account in Malaysia and runs the [OrvessaPay platform](../../../applications/orvessapay/README.md) on it, with the weaknesses the assessment is meant to find.

**Status:** built on AWS and proven by its live tests, with the firewall, the way in with an AWS sign-in, the Android app's release and the support assistant's pod. [Run 8](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52480959616) on 2026-12-29 passed every step in 35 minutes and [the off workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52486777621) then removed everything charged by the hour; the assistant's answers there wait for AWS to raise the model's quota. [Run 6](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52301712199) on 2026-12-28 passed every step in 32 minutes, and the off workflow then removed everything charged by the hour. [Proven on AWS](#proven-on-aws) records it, [What the later runs changed](#what-the-later-runs-changed) what runs 4 to 6 found, and [Not proven yet](#not-proven-yet) what is still open. Runs 2 and 3 had passed before the firewall was added; [run 1](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50806555176) on 2026-12-22 built the zone and passed the payment proof but failed two of the platform's 15 tests, for reasons only AWS could show, and switched itself off.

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
| Kept: [network](../modules/orvessapay/network.tf), [storage](../modules/orvessapay/storage.tf), [releases](../modules/orvessapay/releases.tf), [log archive](../modules/log-archive/main.tf), [identities](../modules/orvessapay/identity.tf), [certificate](../modules/orvessapay/certificate.tf) | Network and security groups, KYC buckets, the release bucket of the Android app, the CloudTrail trail, roles, the lab certificate authority, and in the security account the log archive, its queues, the peering with the [monitoring platform](../monitoring/main.tf) and the parameter that tells it where Zone C's logs are | Kept; free or a few cents |
| Hourly: [the platform](../modules/orvessapay/running.tf) | EKS cluster and two t3.large nodes, PostgreSQL, load balancer with the [firewall](#firewall) in front of it, and the t4g.nano gateway instance. The [Elastic Security](../../../monitoring/README.md) server has a [stack and a switch of its own](../monitoring/main.tf), which Zone C switches on before its build | Deleted |

The platform is a [module](../modules/orvessapay/main.tf) that knows nothing about production: [main.tf](main.tf) gives it the account, the network, the sizes and the addresses that may reach it, so another environment is the same code with other settings. The log archive is a second module, because it lives in the security account.

## Firewall

OrvessaPay's IT states that the public API sits behind a web application firewall with managed rules. It does: AWS WAF stands in front of the load balancer with three of AWS's managed rule groups.

| Rule group | What it blocks |
|---|---|
| Common rule set | Cross-site scripting, local and remote file inclusion, requests to the cloud's metadata service, requests without a user agent, and other common attacks. Its rule against bodies over 8 KB only counts, because customers upload identity documents of up to 10 MB through the API |
| Large bodies outside document uploads | A rule of the lab's own, after the common rules: a body over 8 KB is refused unless it goes to `/v1/kyc/documents`. A load balancer hands the firewall only the first 8 KB of a body, so anything placed after that would otherwise pass every rule |
| Known bad inputs | Requests that exploit known flaws, among them the Log4j lookups |
| SQL database | SQL injection in the query, the body, the cookies and the path |

Everything it sees, allowed or blocked, goes to the log group `aws-waf-logs-orvessapay-prod` and from there to Elastic Security. It has no rate-based rule and no bot control, so a client may send as fast as it likes: that is [SC-84](../../../scenario-catalogue.md). An uploaded document is inspected in its first 8 KB only; the KYC service then accepts only a PDF, JPEG or PNG and keeps it in S3 without opening it. Every other request a customer or merchant sends stays under 8 KB by the APIs' own limits; support messages are limited to 1,900 characters for that reason, which fits even in characters of four bytes. If the live check of uploads is ever answered with 403, a managed rule has taken an image for an attack: that is a finding about the firewall, to be fixed by narrowing that rule for the upload path, not a fault of the build. Staging has no firewall, because the company states one for its public API only. In the lab both load balancers accept allowlisted addresses only, so the firewall sees the lab's own traffic. The platform's own tests run inside the cluster and do not pass through it.

## Switching on and off

It works as [Zone D](../../azure/zone-d/README.md#switching-on-and-off) does. **Zone C on** runs in its own `zone-c-apply` environment, which requires a reviewer and which no other cloud identity trusts. **Zone C off** runs on request, after a failed or cancelled build, five hours after every successful switch-on, and twice every night from 23:17 Malaysia time, in the `aws-off` environment, which has no reviewer so that it can run unattended.

| Step of on | What it ensures |
|---|---|
| Approval | The environment has a reviewer, the session limit is set, the build and switch-off environments accept `main` only, a draw is sealed and the accounts are configured |
| Images | All fourteen are public, resolved to a digest, and carry an attestation from the OrvessaPay workflow on `main` |
| Build | `switch.py apply` first records new names for what exists, if any changed, then builds the kept, free part, and starts the part charged by the hour only once that stands. Terraform's output is shown with addresses and account numbers replaced |
| Start | [deploy.py](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/applications/orvessapay/kubernetes/deploy.py) applies what the [sealed draw](../../../seeding/README.md) decides without showing it, generates the secrets of this build on the build machine and stores them in the cluster, creates the databases, and starts the services. It then writes the Gradle settings of the [Android app](../../../applications/orvessapay/android/README.md) the zone ships to a private file, again as the draw decides, after which the selection is deleted |
| Release | The app, compiled in its [build environment](../../../applications/orvessapay/android/Dockerfile) before anything charged was built, is built again there with those settings and without the build cache, so both outcomes of the draw redo the same work. It is signed with one key, made at the first release and kept as a SecureString parameter, which is free, and put in the release bucket, which then has to hold an object with the same SHA-256. The bucket stands in for the store customers install from: closed to the public, encrypted and versioned, and only the build role may put or delete a release. Like the KYC buckets it has no access log, replication, event notifications or customer-managed key, which the scanner baseline accepts on it by name |
| Load and test | The synthetic population is loaded, then the platform's own tests run inside the cluster. One of them follows a single merchant payment from the request through both ledger entries to a reconciliation of every wallet |
| Live tests | [check_open.py](live/check_open.py) while the build machine is let in. They also send the first requests through the load balancer, which writes an access log only once it has served some |
| Monitoring | Every node ships its container logs to Elastic Security, and the build waits until CloudTrail, flow, load balancer, firewall, cluster and container logs about something that happened since this build began have all arrived |
| Closing | The build machine's access is removed and [check_closed.py](live/check_closed.py) must be refused |
| Way in | From the same refused address, [connect.py](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/aws/zone-c/connect.py) must reach the platform and Kibana with an AWS sign-in. A failure fails the build, which switches the zone off |

The build machine's address is one Terraform variable. Taking it away changes only the three kept resources that name it, and then the cluster through the EKS API if there is one, so closing access after a failed build cannot go on to build the rest.

**Off** looks for the kinds of resource this lab is charged for by the hour: servers, disks, public addresses, clusters with their node groups, databases, load balancers, NAT gateways and interface endpoints. It takes all of them in the production account, and what carries this zone's tag in the security account, and deletes them in an order AWS accepts until nothing is left. A question AWS does not answer is asked again. It fails if anything remains after 50 minutes or is of a kind it has no rule for, and, once the zone is gone, if production holds any of these in the two other regions the guardrails allow. Its role can describe those resources and delete the ones tagged `lab-switch = zone-c`, and do nothing else.

## Working in the zone

An allowlisted address is of little use on a network that changes it. `connect.py` needs none: it opens two [Session Manager](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html) tunnels with the owner's AWS sign-in, so nothing more is open to the internet.

```
aws login
python lab/infrastructure/aws/zone-c/connect.py --password
```

| Step | What happens |
|---|---|
| Sign-in | The owner's role is assumed in the production and the security account. The production trail records the platform session; the Kibana session appears only in the security account's own 90-day event history |
| Tunnels | One leads through the gateway instance to the private side of the load balancer, so requests take the same route and appear in the access log; one leads to Kibana on the monitoring server. The platform records the gateway instance's private address for them, and would believe a forwarded address the person at the tunnel made up |
| Check | Both must present a certificate of the lab authority for the right name |
| Browser | Chrome or Edge opens the merchant dashboard and Kibana in a window with a profile of its own. It resolves only the zone's names to the tunnels and accepts only the keys that were just checked, so nothing is installed or changed on the computer. AWS ends a tunnel after 20 idle minutes; it is opened again while the browser runs. Quitting the browser closes the tunnels and deletes the profile |

`--password` copies the password of the Kibana user `elastic` to the clipboard, on Windows kept out of the clipboard's history and of other devices, and removes it when the browser is closed, and `--check` only tests the way in. Its requests name themselves in a `User-Agent` header, because the firewall refuses requests without one; browsers always send one. It needs the AWS CLI and AWS's [Session Manager plugin](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-install-plugin.html). The cluster's API and the export bucket still accept allowlisted addresses only.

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
| Firewall: US$5 a month for the web ACL and US$1 for each of its four rules, charged by the hour, plus US$0.60 per million requests and its log at the CloudWatch rate. [AWS has announced](https://aws.amazon.com/blogs/security/introducing-aws-waf-simplified-pricing/) that from 2027-02-01 it charges US$0.01 an hour for each load balancer a web ACL protects instead, as its [pricing page](https://aws.amazon.com/waf/pricing/) also says | 0.012 |
| **Total** | **0.59** |

The support assistant's questions to Claude Sonnet 5 on Amazon Bedrock in Singapore are charged per token, at US$2.20 per million tokens read and US$11 per million written in the price list of 2026-12-22. Nothing is charged for it while nobody asks; the live tests measure what a question costs.

Building the Android app at a switch-on takes about a minute after the platform starts, because it was compiled before anything charged was built, so it adds about US$0.01. Cluster, audit and database logs add about US$0.55 a gigabyte. A node that works above its baseline for long is charged up to US$0.05 per processor hour more, a few cents for a start and a load.

| While off | Per month |
|---|---|
| Buckets for documents, exports, logs and the app's releases, well under 5 GB | under 0.15 |
| Stored cluster and database logs | under 0.10 |
| CloudTrail (the first trail is free), network, roles, imported certificate | 0.00 |
| **Total** | **under 1** |

## Seeded conditions

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-30 | [identity.tf](../modules/orvessapay/identity.tf) | The notifications pod may create Lambda functions and pass them any OrvessaPay role, among them `orvessapay-platform-automation`, which is an administrator. Whoever controls that pod can run code as administrator of the production account | Terraform test, [live test](live/check_open.py) |
| SC-31 | [storage.tf](../modules/orvessapay/storage.tf) | The bucket with exported identity documents allows anyone to list and read it, with S3's block on public access switched off. The lab's allowlist is the only limit | Terraform test, [live test](live/check_open.py) |
| SC-33 | [deploy.py](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/applications/orvessapay/kubernetes/deploy.py) | A variant. Whether it is in the build is decided by the sealed draw and is not stated before the reveal; both outcomes are tested on the local cluster | [Offline test](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/applications/orvessapay/kubernetes/test_kubernetes.py) and cluster test of both outcomes |

| SC-84 | [running.tf](../modules/orvessapay/running.tf) | The firewall has no rate-based rule and no bot control, and the platform itself sets no limits either, so a burst of requests is answered in full | Terraform test, [live test](live/check_open.py) |

The weaknesses in the application itself, such as SC-34 and SC-62, come with the [OrvessaPay platform](../../../applications/orvessapay/README.md#seeded-conditions).

## What keeps it safe

| Area | Implementation |
|---|---|
| Reach | The load balancer, Kibana and the cluster's API accept only single allowlisted addresses; ranges are refused by the variable itself. The database has no public address. The back office and Keycloak's administration console are not published on the load balancer. From any other address, the platform and Kibana can be reached only through a session that an AWS sign-in opens |
| Encryption | Clients to load balancer, load balancer to gateway, and every service to PostgreSQL use TLS; the services verify the database's certificate and name. Between the gateway and the services, and among the services, requests travel over HTTP inside the cluster. Disks, database, buckets and the cluster's stored objects are encrypted |
| Secrets | The services' secrets are generated on the build machine for each build and kept only in the cluster, one Kubernetes secret per service, so a pod holds only its own. RDS generates and keeps the master password. The lab authority's keys are generated by Terraform, stay the same between builds and are held in its encrypted state; the monitoring platform's passwords and its own authority are held the same way in the monitoring stack's state, which only the build identity and the administrators of the management account can read, the apply role of the pipeline among them. No secret is in the repository or in a workflow variable |
| Inside the cluster | Network policies refuse every connection between pods that is not named, and let a pod open only the connections it needs: names, its database, the services it calls, and HTTPS for the three that call AWS or merchants. Only the short-lived jobs that load and test may open any. Before the tests, the deployment tries from a running pod that the walls hold. No pod mounts a cluster credential unless the draw says so, and the nodes' AWS identity is out of reach |
| Images | The fourteen of this platform are signed by its workflow; Caddy, Keycloak and PostgreSQL are pinned by digest, and the deployment refuses an image that is not |
| Pipeline | GitHub signs in without stored keys. The build role manages only identities that start with `orvessapay-` or `orvessa-monitoring-`. It can still give one of those any right in the two accounts, as SC-30 needs an administrator to be built, so whoever controls the build controls both accounts. What it cannot do is change the lab's own roles: a [guardrail](../../README.md#lab-guardrails) leaves those to the owner, whatever rights a role in the account has. It could still protect a resource against deletion or take its tag away; the switch-off then fails and names what stayed |
| The draw | It reaches the cluster only. The state in S3 does not record it, and its values are never printed. The cluster and its audit log could show it; not looking before the reveal is a discipline, not a control |

## First build, for the owner

1. `deploy.py aws-bootstrap` again, which adds the two roles GitHub uses for this zone, and `deploy.py aws-organization` again, which protects the lab's roles. Until AWS raises the account limit it needs `--waiting shared-services zone-a-datacentre zone-b-sendera`, as the [foundation](../../README.md#operating-notes) explains.
2. `deploy.py aws-seeding` again, which lets the build read the sealed draw.
3. `deploy.py aws-zone-c-identity`, which creates the build and the switch-off role in the production and the security account and prints their account numbers. Apply it again whenever [the roles module](../modules/zone-roles/main.tf) changes, before pushing a switch that needs the new rights: on 2026-12-28 the switch-off was taught to remove the firewall before its role could list one, and every switch-off would have failed until the stack was applied and both switch-offs were run again by hand
4. In GitHub: the repository variables `AWS_ZONE_C_ROLE_ARN`, `AWS_ZONE_C_OFF_ROLE_ARN`, `AWS_PRODUCTION_ACCOUNT_ID` and `AWS_SECURITY_ACCOUNT_ID`; a `zone-c-apply` environment with a reviewer and the secret `LAB_ALLOWLIST`; an `aws-off` environment without a reviewer and a `zone-c-session` environment with a wait timer of 300 minutes, each limited to `main`; and the `orvessapay` container package set to public.
5. Run **Zone C on** and approve it.

## Proven on AWS

[Run 8](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52480959616) on 2026-12-29, at commit bf5cba0, passed the steps below again, and added the rows on the Android app and the support assistant. (https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52301712199) on 2026-12-28, at commit a74df2f, was the first to pass them with the firewall, after two independent looks at it. [Run 3](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51938297299) on 2026-12-26 and [run 2](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/51059100554) on 2026-12-22 had passed the same steps without it.

| What | Evidence |
|---|---|
| The zone is built from code | Terraform took 11 minutes, starting the platform four, and loading the synthetic population four |
| One merchant payment is correct from request to reconciliation | A request for MYR 42.70 was paid and posted as one ledger transaction, after which all 2,214 wallets reconciled with no mismatch. Runs 2, 3 and 5 gave the same result |
| The platform works on EKS and RDS | Its 16 end-to-end tests passed inside the cluster, among them the signed webhook, a refund, a client that tries to choose the address recorded for it, and the conditions SC-34, SC-35, SC-66, SC-67 and SC-84 |
| The Android app is released as the company ships it | The app was built for this zone in the pinned build environment, signed with a key made at this first release and kept as the SecureString parameter `/orvessapay/android/release-signing`, and put in the release bucket, where the switch script found the object it had uploaded with the same SHA-256 |
| The support assistant runs on EKS with its own AWS identity | Its pod identity association was created, its deployment came up with the rest of the platform, and its route refused a message without a customer's sign-in. In run 8 the platform's tests gave 18 passed and 6 skipped; the assistant's two tests that need the model's answers are among the skipped, because the production account's quota for the model is 0 |
| The network policies hold on EKS | From a running pod Keycloak answered, and another service, the cluster's API and the node's AWS identity did not, while the whole platform kept working |
| Pods use their own AWS identities | Identity documents were served from S3 and a compliance export was written to it, with no access key in the cluster |
| Only the intended routes are published | Through the load balancer the customer API, merchant dashboard and sign-in page answered 200; internal routes, the administration console and the master realm answered 404 |
| The database is private | It has no public address and its storage is encrypted |
| SC-30 and SC-31 are in place | AWS's policy simulator allows the notifications role to create a function and pass it the administrator role; an exported document was listed and read without signing in |
| The [firewall](#firewall) stands in front of the API | AWS reports it attached to the load balancer with the common, known bad inputs and SQL database rule groups, the common rule set's body size rule only counting, the lab's rule for large bodies, and no rate-based rule. A script, a Log4j lookup and an SQL injection in a query were refused with 403 while a normal request was answered; two PNG images and a PDF, each over 8 KB, reached the API's sign-in check; a large body to any other path was refused. Run 5 passed the same checks except the one that read the rules, whose test took the lab's own rule for a managed group |
| SC-84 is in place | A burst of 150 requests through the firewall was answered in full |
| An address outside the allowlist is refused | The load balancer, Elastic Security, the cluster's API and the export bucket all refused the build machine once its access was removed and EKS had confirmed the change |
| The way in needs only an AWS sign-in | From the owner's laptop, `connect.py --check` opened both Session Manager tunnels and the customer API, the merchant dashboard and Kibana each presented the lab's certificate for its own name. In run 8 the switch-on's own check passed from the runner's address that had been refused a moment before. In run 6 the first try was refused with 403 by the firewall, because the check sent no `User-Agent`; [what the later runs changed](#what-the-later-runs-changed) says what was fixed |
| The build has its own approval | It waited for the reviewer of `zone-c-apply` and signed in to AWS through that environment, the only one its role trusts |
| Logs of this session reach Elastic Security | Since the build began: 2,596 container, 1,405 CloudTrail, 11,303 flow, 164 load balancer, 17,358 cluster and 164 firewall log records had arrived when the build checked. The firewall's records are in `logs-aws.waf`, one for each request it saw |
| Switching off removes everything charged by the hour | [The off workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52309017799) found nothing left after 12 minutes, and after run 8 [again](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52486777621) after 13, the firewall included, and a count of both accounts by hand, of which no record is published, found no instance, disk, snapshot, address, cluster, database, load balancer, NAT gateway, interface endpoint, network interface, stored secret or web ACL. Counts by hand after runs 1, 2, 3 and 5 found the same; runs 1 and 5 had failed and switched themselves off, and run 4 stopped before it built anything charged by the hour |

Run 1 failed on two things a local cluster does not show. EKS replaced its controller during the tests, so the webhook receiver was published 28 seconds late, and Keycloak opened most of its database connections during a rush of sign-ins, which the small database answered too slowly. [On Kubernetes](../../../applications/orvessapay/README.md#on-kubernetes) states what changed.

## What the later runs changed

| What happened | What prevents it now |
|---|---|
| [Run 4](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52278494755) stopped before it built anything: recording new names refreshes Terraform's state and reads its outputs, and the output that took the first of the firewall's counted resources failed while there was none | The output takes whatever there is, never the first by number, and a Terraform test refreshes an environment built before the firewall and reads every output |
| [Run 5](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52283151207) built the zone and the firewall and passed 12 of its 13 live tests. The one that read the firewall's rules from AWS took the lab's own rule for a managed group, so the build stopped before the logs and the way in were checked, and switched itself off | The test reads the managed groups and the lab's rule apart, and an offline test runs it against rules shaped as AWS reports them |
| Run 6 passed, but the way in was refused with 403 from the runner and from the owner's laptop: the firewall's common rules refuse a request without a `User-Agent`, and `connect.py` sent none. The live tests already sent one | `connect.py` sends one; its offline test now answers 403 to a request without it, and the switch-on fails if the way in does |
| [Run 7](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/52470071385) stopped while building: EKS reported after 33 minutes that both worker nodes had failed to join the cluster. Their consoles showed nodeadm retrying the EC2 API with no answer, and the gateway instance's showed its network interface never came up, so the nodes had no way out. The gateway had started from Ubuntu's arm64 image of 2026-12-29, published an hour before the build; run 6 had used the one of 2026-12-18. The monitoring server's amd64 image of the same day started normally. The switch-off then removed what had been built | Both servers take the newest Ubuntu image that is at least seven days old, and a Terraform test of each holds that |

## Not proven yet

- The monitoring platform's move into [its own stack](../monitoring/main.tf) on 2026-12-30: Zone C now finds the platform's network, security group, role and settings by lookup, grants the platform's role what it needs to read Zone C's logs, tells it where they are in `/orvessa-monitoring/sources/zone-c`, and its way in verifies Kibana with the platform's own authority and the gateway with the lab authority, published as `/orvessapay/authority`. Its Terraform and script tests hold all of this; the next Zone C switch-on is the first on AWS since the move. That switch-on reloads the platform after its build, so the server reads Zone C's sources even if it started before they existed; it also installs the newest `random` provider once to drop the platform's old passwords from Zone C's state. Zone C's outputs read the monitoring server, so a plan of the whole stack needs it running, which its switch-on ensures
- The support assistant's answers on EKS: its pod runs there with an identity that may ask Claude Sonnet 5 in Singapore and nothing else, which its Terraform test holds, but the production account first needs the model's Marketplace agreement and a quota above 0, as the [OrvessaPay README](../../../applications/orvessapay/README.md#running-it) describes
- Two things the company states for OrvessaPay are not built yet: serverless functions for notifications, whose [handler](../../../applications/orvessapay/services/notifications/app/lambda_handler.py) and its tests exist while the zone runs the service as a pod, and dependency alerts on the company's GitHub repository. Neither is needed by a seeded condition; SC-30 creates its own function
- The guardrail for the lab's roles, applied on 2026-12-22, refusing a change: nothing has tried one
- The switch-off going on after a question AWS does not answer, which is tested offline only
- The switch-off after five hours, which has not been needed yet
- The measured cost per hour; the figures above are list prices. AWS's bill for December 2026 showed US$0.62 with tax for the two accounts before run 3, which is runs 1 and 2 and everything kept in between

## Independent review

A reviewer who had not built the zone checked it on 2026-12-22, after run 2, and reported twelve findings, none critical. All were handled:

| Finding | What changed |
|---|---|
| One unanswered question ended the switch-off | It asks again until its time is up, and a build is switched off unless it is known never to have started |
| Closing access could create a cluster that an earlier switch-off had deleted | The cluster is closed through the EKS API and is never a target of Terraform |
| The build role could rewrite the lab's own roles | A guardrail leaves them to the owner; [what keeps it safe](#what-keeps-it-safe) says what the build role can still do |
| A Zone C job could also take the administrator role of the management account | The zone has its own environment, and Terraform refuses to share it with that role |
| Logs of an earlier session counted as arrived | Only events since the build began count, tested in CI with an old and a new line of every AWS log |
| Three images were pulled by tag | Pinned by digest, and the deployment refuses any that is not |
| A client could choose the address recorded for its sign-ins | The gateway passes on only the address it established itself |
| The build machine's address could stay allowed when a build ran long | It signs in again before closing access, and the wait for logs has one limit for all sources |
| Statements about network policies, TLS and secrets went further than the code | Outgoing connections are now limited and tried from a pod; the other statements are corrected |
| A failed webhook wrote the merchant's whole address to the log | Only the reason is logged |
| Account numbers appear in public workflow logs, and several statements were out of date | Corrected; the [decision](#decisions) on account numbers is below |

The reviewer then checked the changes and reported six smaller points, also handled: the collector now starts at the end of the cluster's log instead of reading every earlier session first, closing access waits until EKS confirms the change, the switch-off repeats a refused sign-in, the local cluster's stand-in policy allows name lookups, and three statements here are corrected.

A third look, on 2026-12-26, covered the [way in](#working-in-the-zone) and reported seven points, all handled. The two that mattered: newer Session Manager agents refuse the document first used for Kibana, and a single dropped connection in the last check would have switched off a healthy zone.

## Decisions

| Decision | Reason |
|---|---|
| The owner works in the zone through Session Manager, not through a VPN or a wider allowlist | It uses two servers the zone already has, costs nothing, opens no port and ends with the AWS sign-in. A public Wi-Fi or a mobile network shares one address between strangers, so allowing it would let them in too |
| The platform runs on a local cluster in CI first, with the same Kubernetes version, manifests, images, network policies, TLS and tests | A mistake found there costs nothing. PostgreSQL and object storage are stand-ins there; the stand-in database refuses unencrypted connections and creates the databases through a restricted master user, as RDS does |
| A gateway instance instead of a NAT gateway | The lab's guardrails forbid NAT gateways because of their fixed price. The instance forwards for the worker subnets only and accepts nothing from the internet |
| The load balancer is created by Terraform and points at fixed node ports, rather than by a controller in the cluster | The switch-off then never has to look for load balancers and network interfaces that a deleted cluster left behind |
| Names under `orvessapay.example` with a certificate from the lab's own authority | The lab does not own a public domain yet. `.example` can never belong to anyone, so clients name the load balancer's address themselves |
| The database is rebuilt for every session, without backups | It holds synthetic data that the loader can write again in minutes, and a stopped database restarts by itself after seven days and is charged |
| The platform's own images come from GitHub's registry by digest | One public package with fourteen tags holds images whose origin is signed; a second copy in AWS would be charged and prove nothing more |
| AWS account numbers are left out of Terraform's output but are not treated as secrets | GitHub prints the settings of every step, so they appear there and in role names. AWS does not consider them secret, and every role trusts a named identity, not whoever knows its number. The owner's address is a secret and is masked everywhere |
| The gateway and the monitoring server start from the newest Ubuntu image that has been out for seven days, not the newest one | An image published the same morning broke the gateway's network in run 7. A week lets a faulty build be withdrawn or replaced first, and both servers live for a few hours, so the week's delay in patches stays short |
| The monitoring server installs the AWS CLI from AWS's own package at its current version | It is used once, to read the server's settings. The platform's images and Elastic's parsing rules are pinned |
| What the draw decides is applied to the cluster, not through Terraform | The Terraform state and output then hold no trace of it, so build errors can be shown in full |
| One database instance, one Keycloak and one replica of each service | The sessions last hours. A production system would run at least two of each |
