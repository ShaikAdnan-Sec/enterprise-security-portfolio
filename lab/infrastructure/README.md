# Cloud Foundation

!!! abstract "What this demonstrates"
    - **Skills:** multi-account cloud landing zones, infrastructure as code, workload identity federation, preventive guardrails, policy as code, cloud cost governance
    - **Standards:** AWS Organizations service control and tag policies, centralised root access management, Azure Policy, GitHub OIDC trust scoped to repository, branch and environment
    - **Evidence:** [AWS bootstrap](aws/bootstrap/main.tf), [AWS organization](aws/organization/main.tf), [Azure foundation](azure/foundation/main.tf), [deploy script](deploy.py), [Zone C](aws/zone-c/README.md), [Zone D](azure/zone-d/README.md), [lab safety check](policies/no_open_ingress.py), [tests](test_deploy.py)

The foundation is the ground every zone is built on: the AWS Organization and its accounts, the Azure subscription for Orvessa Europe, the identities GitHub Actions uses to deploy, and the spending limits. Zones A to D are built on top of it as separate Terraform stacks, so each zone can be created and destroyed on its own, as set out in the [architecture](../architecture.md).

## Two kinds of control

The infrastructure carries two kinds of control, and they are kept apart on purpose.

| Kind | Purpose | Where it lives | Assessed by the programs? |
|---|---|---|---|
| Lab guardrails | Keep the lab safe and affordable: approved regions, small instance sizes, no root user, no fixed-cost networking, budgets | This folder, named `lab-*` and described as lab limits | No. They are the laboratory's walls, not Orvessa's security |
| Orvessa as-found controls | What the company has before the programs start, including its gaps | Zone stacks | Yes. [Program 00](../../programs/00-initial-assessment/README.md) finds the gaps; later programs fix them |

This is why the organization has no organisation-wide CloudTrail, GuardDuty or Security Hub. Orvessa runs CloudTrail in production only, and whether the forgotten sandbox account is in the state [SC-32](../scenario-catalogue.md) describes is decided by the [sealed draw](../seeding/README.md). Turning those on here would quietly remove findings that [program 08](../../programs/08-cloud-and-saas-security/README.md) is meant to discover and fix.

## Stacks

| Stack | Creates | Applied by | State |
|---|---|---|---|
| [AWS bootstrap](aws/bootstrap/main.tf) | Encrypted, versioned state bucket with its KMS key; GitHub OIDC provider; plan, apply, Zone C and Zone D roles; organization-wide monthly budget | The author, from the laptop, once | `aws/bootstrap.tfstate` after migration |
| [AWS organization](aws/organization/main.tf) | Organizational units, seven member accounts, centralised root access management, home region enabled in every account, lab guardrail and tag policies, a budget per account | The author, from the laptop | `aws/organization.tfstate` |
| [AWS seeding](aws/seeding/main.tf) | Sealed store for the [blind seeding](../seeding/README.md) seed and the only role that can read it | The seeding workflow, through the apply role | `aws/seeding.tfstate` |
| [Azure foundation](azure/foundation/main.tf) | Resource groups, resource provider registration, guardrail policy assignments, plan, apply and switch-off identities federated to GitHub, subscription budget | The author, from the laptop | `azure/foundation.tfstate` |
| [Azure Europe identity](azure/europe-identity/main.tf) | Managed identities of the settlement service, installer and bank; the staff sign-in application with its roles; four staff accounts; the two contractor guests of [SC-73](../scenario-catalogue.md) | The author, from the laptop | `azure/europe-identity.tfstate` |
| [AWS Zone C identity](aws/zone-c-identity/main.tf) | A build role and a switch-off role for production, staging and the sandbox, each in its own account and in the security account | The author, from the laptop | `aws/zone-c-identity.tfstate` |
| [AWS images identity](aws/images-identity/main.tf) | The role the images workflow builds with in the shared-services account, and the build instances' profile | The author, from the laptop | `aws/images-identity.tfstate` |
| [AWS Zone A identity](aws/zone-a-identity/main.tf) | A build role and a switch-off role in Zone A's account | The author, from the laptop | `aws/zone-a-identity.tfstate` |
| [AWS Zone B identity](aws/zone-b-identity/main.tf) | A build role and a switch-off role in Zone B's account, and the link role in Zone A's account through which Zone B's build joins the networks and makes corp's side of the trust | The author, from the laptop | `aws/zone-b-identity.tfstate` |
| [AWS monitoring identity](aws/monitoring-identity/main.tf) | A build role and a switch-off role of the monitoring platform in the security account, which both Zone A's and Zone C's GitHub roles may take | The author, from the laptop | `aws/monitoring-identity.tfstate` |
| [Monitoring](aws/monitoring/main.tf) | Elastic Security's network, server, role, certificate authority and settings in the security account, which every AWS zone peers with | The Zone A on and Zone C on workflows, before their own build | `aws/monitoring.tfstate` |
| [Zone A](aws/zone-a/README.md) | The Group's data centre: network, gateway and the two domain controllers of `corp.orvessa.internal`, and its peering with the monitoring platform | The Zone A on workflow | `aws/zone-a.tfstate` |
| [Zone B](aws/zone-b/README.md) | Sendera Microlend: its network, gateway, SDC01 and the forest `sendera.local`, and its peering with Zone A's domain controllers | The Zone B on workflow | `aws/zone-b.tfstate` |
| [Zone C](aws/zone-c/README.md) | OrvessaPay's production environment, the log archive in the security account, and what the monitoring platform collects from them | The Zone C on workflow | `aws/zone-c.tfstate` |
| [Zone C staging](aws/zone-c-staging/README.md) | OrvessaPay's staging environment, from the same modules as production | The Zone C staging on workflow | `aws/zone-c-staging.tfstate` |
| [Zone C sandbox](aws/zone-c-sandbox/README.md) | The account OrvessaPay's engineers experimented in, with what the sealed draw decides for SC-32, and its log archive in the security account | The Zone C sandbox workflow | `aws/zone-c-sandbox.tfstate` |
| [Zone D](azure/zone-d/README.md) | Orvessa Europe's platform, and everything that runs while the zone is on | The Zone D on workflow | `azure/zone-d.tfstate` |

All state lives in the one S3 bucket, encrypted with its own KMS key and locked with S3 native locking. Foundation stacks are applied by the author because they create the identities and permissions everything else uses; the seeding stack and the zone stacks are applied by GitHub Actions through those identities.

## AWS accounts

| Organizational unit | Account | Zone | Monthly budget (USD) |
|---|---|---|---|
| Root | Management | — | Organization total, set at bootstrap |
| Security | `orvessa-security` | Shared | 60 |
| Infrastructure | `orvessa-shared-services` | Shared | 10 |
| Workloads / Group | `orvessa-zone-a-datacentre` | A | 70 |
| Workloads / Sendera | `orvessa-zone-b-sendera` | B | 25 |
| Workloads / OrvessaPay | `orvessa-zone-c-prod` | C | 60 |
| Workloads / OrvessaPay | `orvessa-zone-c-staging` | C | 15 |
| Sandbox | `orvessa-sandbox` | C | 5 |

Account budgets total US$245, the top of the active-phase estimate in the architecture. Each account receives a unique address derived from one mailbox with plus addressing, so every account's mail arrives in one inbox. Member accounts are created without root credentials, are protected from accidental deletion, and are administered through `OrganizationAccountAccessRole`.

## Lab guardrails

The `lab-guardrails` service control policy applies to every member account.

| Statement | Effect | Reason |
|---|---|---|
| `DenyLeavingOrganization` | No account can leave the organization | Budgets and guardrails always apply |
| `DenyRootUser` | Root user sessions are refused | Root is never used; centralised root access management removes the credentials as well |
| `DenyUnapprovedRegions` | Only ap-southeast-5 (Malaysia), ap-southeast-1 (Singapore) and us-east-1 accept regional actions; global services are exempt | Malaysia is home; Singapore covers services not yet in Malaysia; us-east-1 covers global service endpoints |
| `DenyLargeInstances` | EC2 is limited to T3 and T4g | The sizes the architecture needs; ap-southeast-5 offers T3 and T4g but not T3a |
| `DenyLargeDatabases` | RDS is limited to `db.t3` and `db.t4g` | Same reason |
| `DenyFixedCostNetworking` | No NAT gateways or Transit Gateways | The architecture uses a WireGuard gateway and VPC peering instead |
| `DenyChangesToLabRoles` | In a member account only `OrganizationAccountAccessRole` changes the roles named `lab-*` and itself | A compromised build must not be able to change the identity that switches a zone off |
| `DenyLongTermCommitments` | No Reserved Instances, Savings Plans or Dedicated Hosts | A lab must never commit to a year of spend |

The `lab-tags` tag policy reports resources whose `lab-zone` tag is outside `shared`, `a`, `b`, `c` and `d`, and standardises `lab-phase`; it reports rather than enforces, so a mistagged resource is visible in cost reports without breaking a build.

In Azure the same limits are policy assignments on the subscription: allowed locations (Sweden Central), allowed virtual machine sizes (D2as v7 and D2as v6), and a required `lab-zone` tag on resource groups.

## Identity for automation

GitHub Actions never holds cloud keys. It exchanges its OIDC token for short-lived credentials, and each cloud trusts only this repository.

| Identity | AWS | Azure | Usable from |
|---|---|---|---|
| Plan | `lab-github-terraform-plan`: `ReadOnlyAccess` plus state bucket and key | `lab-github-terraform-plan`: Reader on the subscription | Pull requests and `main` |
| Apply | `lab-github-terraform-apply`: `AdministratorAccess` | `lab-github-terraform-apply`: Contributor on the subscription, and the right to grant three data roles to service principals on the Orvessa Europe platform group | Only jobs in the `aws-apply` or `azure-apply` GitHub environment |
| Zone C | `lab-github-zone-c`: its own state file, the [sealed draw](../seeding/README.md) through the reader role, and `lab-zone-c-build` in the zone's two accounts, which manages services there and only the identities whose names start with the zone's prefixes | — | Only jobs in `zone-c-apply`, which the apply role does not trust |
| Zone C switch-off | `lab-github-zone-c-off`: `lab-zone-c-off` in the zone's two accounts, which reads what runs and deletes what carries the zone's tag | — | Only jobs in `aws-off`, which has no reviewer |
| Zone C staging | The two Zone C identities, through `lab-zone-c-staging-build` and `lab-zone-c-staging-off` in the staging and the security account. The build role also manages the staging users, and the off role may delete the keys of the pipeline's user | — | The same two environments as Zone C |
| Zone C sandbox | The Zone C build identity, through `lab-zone-c-sandbox-build` in the sandbox and the security account. In the sandbox it also manages users under the path `/engineers/`; in the security account it manages no identity at all. The module gives each account a `lab-zone-c-sandbox-off` as well, which nothing uses, because nothing in the sandbox is charged by the hour | — | `zone-c-apply` |
| Zone D | `lab-github-zone-d`: its own state file, and the [sealed draw](../seeding/README.md) through the reader role | The apply identity | Only jobs in `azure-apply` |
| Zone A | `lab-github-zone-a`: its own state file, the [sealed draw](../seeding/README.md) through the reader role, and `lab-zone-a-build` in the zone's account; `lab-github-zone-a-off`: `lab-zone-a-off`, which reads what runs and deletes what carries the zone's tag | — | Build: only jobs in `zone-a-apply`, which requires the owner as reviewer; switch-off: only jobs in `aws-off` |
| Images | `lab-github-images`: only `lab-images-build` in the shared-services account, which builds the machine images with Packer and nothing else | — | Only jobs in `images`, which requires the owner as reviewer and accepts `main` only |
| Switch off | — | `lab-github-switch-off`: read and delete inside `rg-orvessa-europe-running` | Only jobs in `azure-off`, which has no reviewer so the nightly run needs nobody |

Both clouds trust GitHub's immutable subject, which carries the numeric owner and repository IDs (`repo:ShaikAdnan-Sec@353197477/enterprise-security-portfolio@1486685435:…`), so the trust cannot pass to anyone who later registers the same names. The apply identities trust the environment claim, not the branch, so an apply runs only in a job on `main` that names the environment. The seeding workflow also refuses to start unless that environment has a required reviewer. Pull requests from forks receive no OIDC token.

The [cloud access workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/cloud-access.yml) tests this every Monday and on demand: each plan identity must sign in without stored credentials, must be refused when it tries to change anything, and each apply identity must refuse a job that is not in its protected environment.

## Deploying

Prerequisites on the laptop: Terraform 1.10 or later (CI uses 1.17.3), AWS CLI v2 signed in as the lab administrator rather than the root user, Azure CLI signed in to the lab tenant, and Python 3.12.

```
python lab/infrastructure/deploy.py aws-bootstrap --budget 250 --alert-email you@example.com
python lab/infrastructure/deploy.py aws-organization --owner-email you@example.com --alert-email you@example.com
python lab/infrastructure/deploy.py aws-zone-c-identity
python lab/infrastructure/deploy.py aws-images-identity
python lab/infrastructure/deploy.py aws-zone-a-identity
python lab/infrastructure/deploy.py aws-zone-b-identity
python lab/infrastructure/deploy.py aws-monitoring-identity
python lab/infrastructure/deploy.py azure-foundation --subscription-id <subscription-guid> --budget 100 --alert-email you@example.com
python lab/infrastructure/deploy.py azure-europe-identity --subscription-id <subscription-guid> --contractor-owner joris@contractor.example --contractor-reader nadia@contractor.example
```

The last command also opens the contractor guests' sign-in for an exercise with `--open-contractor-sign-in`; running it again without the option closes it. Add `--plan-only` to any command to review the plan without changing anything. Terraform asks for confirmation before every apply.

In AWS CloudShell, whose home directory holds only 1 GB and whose default Python is older than the Azure CLI supports, run `bash lab/infrastructure/azure-cli-cloudshell.sh` once per session before the Azure stack. It installs a current Python and the Azure CLI into the temporary disk, reuses them while the session lasts, and leaves the Azure sign-in in the home directory.

| Step | What the script does |
|---|---|
| Provider cache | One shared copy of each provider plugin in the system temporary folder, linked into every stack, so all stacks fit in a small home directory such as CloudShell's 1 GB |
| Checks | Terraform version; signed-in AWS identity is not root; Azure subscription is reachable |
| Home region | Enables ap-southeast-5 in the management account if it is off, and waits until it is ready |
| First bootstrap | Runs on local state, writes `backend.hcl` from the stack's output, then moves the state into the new bucket |
| Later runs | Initialises every stack against `backend.hcl`; if the file is lost, rebuilds it from the existing bucket and key instead of starting again |

`backend.hcl` holds the bucket name and key ARN, which include the account ID, so it is kept out of git.

## Running costs

What the deployed foundation costs while nothing else runs, from the AWS and Azure price lists:

| Item | Cost | Why it is there |
|---|---|---|
| KMS customer managed key `alias/orvessa-lab-tfstate` | US$1.00 a month, charged by the hour; automatic yearly rotation adds US$1 after the first rotation and US$1 after the second, then stops at US$3 | Encrypts Terraform state under a key policy limited to the deploy roles, so every read of state is a logged KMS decrypt |
| Secrets Manager secret `orvessa-lab/variant-seed` | US$0.40 a month once the seeding stack is applied, from the first draw until the secret is deleted | Holds the sealed seed |
| KMS requests | Free below 20,000 a month; Terraform runs use a few dozen | |
| Parameter `/orvessa-lab/delivery-app-key` in the security account | Free, standard parameter | Key of the GitHub App that writes OrvessaPay's private repository |
| Free part of [Zone C staging](aws/zone-c-staging/README.md#cost) | A few cents a month for logs and image storage | Network, buckets, registry and users that stay between sessions |
| [Zone C sandbox](aws/zone-c-sandbox/README.md#cost) | At most a few cents a month for log storage in the security account | The account of SC-32, kept so that its key grows old |
| S3 state bucket | Under US$0.01 a month; state files are a few kilobytes with 90 days of versions | |
| AWS Budgets for the organization and each account | Free; none uses budget actions, which are the only paid feature | |
| Organizations, SCPs, tag policy, IAM roles, GitHub OIDC provider, member accounts | Free | |
| Azure resource groups, policy assignments, consumption budget, app registrations | Free | |
| GitHub Actions on the public repository | Free | |

The standing cost of the foundation is therefore about US$1 a month for the state key, and US$1.40 once the first draw is sealed. Everything that runs compute or stores images is created per phase and listed with its cost before it is built; the [machine images](../images/README.md#build-access-without-open-ports) cost about US$1.50 to US$4 a month for one version of each; [Zone D](azure/zone-d/README.md#cost) costs about US$0.51 an hour while on and under US$1 a month while off, and [Zone C](aws/zone-c/README.md#cost) about US$0.58 an hour with its monitoring and under US$1 a month while off.

## Checks

The [infrastructure workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/infrastructure.yml) runs on every change to this folder.

| Check | Tool |
|---|---|
| Formatting | `terraform fmt -check` |
| Validity of every stack | `terraform validate` |
| Seeded conditions, reach and refusals of the zone stacks | `terraform test` with stand-in providers, which create nothing |
| Lint, including AWS and Azure provider rules | TFLint with the `all` preset of the Terraform ruleset |
| Security misconfiguration | Checkov against the accepted baseline |
| Lab safety rule | Custom Checkov check `CKV_ORV_1` fails any security group or network security group rule that allows ingress from `0.0.0.0/0`, `::/0`, `*` or `Internet`, as required by the [safety rules](../../docs/safety-and-rules-of-engagement.md); it can never be accepted in the baseline |
| Deploy script, Zone C and Zone D switches and safety check behaviour | pytest with fake `terraform`, `aws` and `az` programs, and open and allowlisted fixtures |
| Promises about identities and the sealed draw | pytest over the Terraform and workflow files: the pipeline cannot grant Owner in Azure or change the lab's own roles in AWS, the switch-off identities can only read and delete, the plan role cannot read the sealed states, no step prints the draw |

## Accepted scanner findings

The [Checkov baseline](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/.checkov.baseline) records findings accepted on specific resources. Anything new fails the build, including the same check on a different resource.

| Resource | Checks | Why it is accepted |
|---|---|---|
| `aws_iam_policy_document.state_key` | CKV_AWS_109, CKV_AWS_111, CKV_AWS_356 | This is a KMS key policy, where `Resource: "*"` means the key itself; access is limited to the account and the three Terraform roles |
| `aws_s3_bucket.state` | CKV_AWS_18 | Access logging would need a second bucket with the same finding; only the Terraform roles can read the bucket |
| `aws_s3_bucket.state` | CKV_AWS_144 | State is versioned with 90 days of history and every stack can be rebuilt from code, so a second region doubles cost for no recovery gain |
| `aws_s3_bucket.state` | CKV2_AWS_62 | Nothing consumes state change events |
| `aws_secretsmanager_secret.seed` | CKV2_AWS_57 | Rotation would replace a sealed seed that must stay unchanged until it is revealed |
| `aws_secretsmanager_secret.seed` | CKV_AWS_149 | The secret is read by one role in the same account, so the AWS managed key protects it as well as a customer key that costs US$1 a month |
| `azuread_application_federated_identity_credential.settlement` | CKV_AZURE_249 | The check expects a GitHub trust; this one trusts the service's own managed identity |
| `azurerm_storage_account.settlement` | CKV2_AZURE_40, CKV2_AZURE_41 | SC-72: shared keys and a token without an expiry policy are the seeded weakness |
| `azurerm_storage_account.settlement` | CKV_AZURE_59, CKV2_AZURE_33 | Files are exchanged by allowlisted address, so the account keeps a public name behind a firewall that denies by default; the service comes through a service endpoint |
| `azurerm_storage_account.settlement` | CKV_AZURE_33, CKV_AZURE_206, CKV2_AZURE_1 | It has no queues; synthetic files can be generated again, so one region is enough; Microsoft-managed encryption keys suffice for them |
| `azurerm_storage_account.bank`, `azurerm_storage_container.ledger` | CKV_AZURE_33, CKV_AZURE_36, CKV_AZURE_59, CKV_AZURE_206, CKV2_AZURE_1, CKV2_AZURE_21, CKV2_AZURE_33 | The simulated bank's record: reached only by the bank's identity from the application subnet, without even Azure's own services; it has no queues, holds synthetic data, and belongs to another company, so its reads are not Orvessa's to log |
| `azurerm_storage_container.settlement` | CKV2_AZURE_21 | Reads, writes and deletions are logged to Sentinel by a diagnostic setting, which the check does not recognise |
| `azurerm_linux_web_app.europe` | CKV_AZURE_13, CKV_AZURE_17, CKV_AZURE_88, CKV_AZURE_222 | The service signs staff in itself with Entra ID; people use browsers without client certificates; the containers keep nothing on disk; staff reach it by allowlisted address |
| `azurerm_service_plan.europe` | CKV_AZURE_212, CKV_AZURE_225 | One instance in one zone, for sessions of a few hours |
| `azurerm_windows_virtual_machine.management` | CKV_AZURE_50 | Entra ID sign-in and the Azure Monitor agent that sends its sign-ins to Sentinel are extensions |
| `azurerm_network_interface.management` | CKV_AZURE_119 | The server needs a way out for updates and Entra ID without a NAT gateway; its security group refuses everything else in |
| `aws_s3_bucket_public_access_block.kyc`, `aws_s3_bucket.kyc` | CKV_AWS_54, CKV_AWS_56, CKV2_AWS_6 | SC-31: the exports bucket is public to the allowlist; the documents bucket blocks public access |
| `aws_s3_bucket.kyc`, the log archive's `aws_s3_bucket.this` | CKV_AWS_18, CKV_AWS_144, CKV_AWS_145, CKV2_AWS_62 | Synthetic documents that can be loaded again, and logs with a year of history: one region and S3-managed keys suffice, only production's log archive has a reader that consumes change events, and object access is a gap [program 08](../../programs/08-cloud-and-saas-security/README.md) can find |
| `aws_cloudtrail.this`, `aws_cloudwatch_log_group.this` and `.firewall` | CKV_AWS_35, CKV_AWS_158, CKV_AWS_252, CKV2_AWS_10 | Encrypted with service keys; each trail goes to a log archive in the security account, where monitoring reads production's, not to a second paid copy |
| `aws_eks_cluster.this` | CKV_AWS_38, CKV_AWS_39, CKV_AWS_58, CKV_AWS_339 | The API is public to single allowlisted addresses, which the check cannot see in a variable; EKS encrypts all stored objects by default since version 1.28; the check does not know version 1.37 yet |
| `aws_db_instance.this`, `aws_lb.this` | CKV_AWS_118, CKV_AWS_133, CKV_AWS_150, CKV_AWS_157, CKV_AWS_161, CKV_AWS_293, CKV_AWS_353 | Rebuilt with synthetic data for every session and deleted unattended: backups, a second instance and deletion protection would only cost money or keep it running. Services sign in with a password generated for the build |
| `aws_lb.this` | CKV2_AWS_28, CKV2_AWS_76 | The scanner reads the shared module once for both environments: production's load balancer sits behind AWS WAF with the common rules, the SQL injection rules and the known bad inputs, which include Log4j, and staging's has no firewall, because the company states one for its public API only. Neither has bot or rate controls, which is SC-84 |
| `aws_instance.egress`, `aws_instance.siem` | CKV_AWS_88, CKV_AWS_126 | Without a NAT gateway each needs a public address for its own way out. The gateway instance accepts nothing from the internet, the monitoring server only HTTPS from the allowlist; five-minute metrics suffice |
| `aws_ssm_parameter.siem`, `aws_vpc.security` | CKV_AWS_337, CKV2_AWS_11 | The AWS managed key encrypts the settings of the monitoring server, which one role reads; its network holds that one server, whose own traffic is in the production flow logs where it matters |
| `aws_autoscaling_attachment.gateway`, `aws_availability_zones.available` | CKV2_AWS_15, CKV_AWS_394 | EKS replaces unhealthy nodes itself; the region has three zones and no optional ones |
| `aws_iam_user.pipeline`, `aws_iam_user.developer` and their policies | CKV_AWS_273, CKV_AWS_40 | SC-60 and SC-29: a pipeline and a developer with keys of their own |
| `aws_iam_user.forgotten` and its policy | CKV_AWS_273, CKV_AWS_40 | SC-32: an engineer's user in the sandbox with a key of its own and everything the account allows, which the code builds only when the draw selects SC-32 |
| `aws_s3_bucket.experiment` | CKV_AWS_18, CKV_AWS_144, CKV_AWS_145, CKV2_AWS_62 | Test files of the sandbox's experiment that can be written again: one region and S3-managed keys suffice, and nothing consumes change events |
| `aws_ecr_repository.service` | CKV_AWS_136 | Encrypted with a key AWS manages; the images live for a day |
| `aws_iam_policy_document.build`, `aws_iam_policy_document.off` | CKV_AWS_356 | Reading identities and seeing what runs have no narrower resource; every deletion is limited by tag |

Seeded weaknesses in the zone stacks are accepted the same way, each with its scenario ID, so the scanner output stays a true list of the unintended.

## Operating notes

| Situation | Action |
|---|---|
| A privileged root task is needed in a member account, for example unlocking a bucket whose policy denies everyone | Detach `lab-guardrails` from that account's organizational unit, run the task with `aws sts assume-root` from the management account, then reattach |
| A new organization refuses to create more accounts (`ConstraintViolationException`) | New organizations start with a limit of 5 accounts including the management account; the lab needs 8. In Service Quotas, in US East (N. Virginia), request 10 for the AWS Organizations quota "Default maximum number of accounts", then run the organization stack again; it creates only the missing accounts. Until AWS answers, add `--waiting shared-services zone-a-datacentre zone-b-sendera`: a run that stops at the limit leaves the existing accounts without their home region and budget |
| Zone C is still on after its nightly switch-off | The workflow failed and names what is left. Run **Zone C off** again; if a resource is of a kind it has no rule for, delete it in the console and add a rule to [switch.py](aws/zone-c/switch.py) |
| Zone D is still on after its nightly switch-off | The workflow failed and names what is left. Run **Zone D off** again; if a resource has a type it does not know, delete that resource in the portal and add the type to [switch.py](azure/zone-d/switch.py) |
| An account is no longer needed | Remove `prevent_destroy` for that account in a reviewed change; AWS keeps a closed account suspended for 90 days |
| Spend alert | Budgets email at 80% of an account's limit and when the forecast passes 100%; the organization budget also emails at 50% |
