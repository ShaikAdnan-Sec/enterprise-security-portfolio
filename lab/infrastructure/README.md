# Cloud Foundation

!!! abstract "What this demonstrates"
    - **Skills:** multi-account cloud landing zones, infrastructure as code, workload identity federation, preventive guardrails, policy as code, cloud cost governance
    - **Standards:** AWS Organizations service control and tag policies, centralised root access management, Azure Policy, GitHub OIDC trust scoped to repository, branch and environment
    - **Evidence:** [AWS bootstrap](aws/bootstrap/main.tf), [AWS organization](aws/organization/main.tf), [Azure foundation](azure/foundation/main.tf), [deploy script](deploy.py), [lab safety check](policies/no_open_ingress.py), [tests](test_deploy.py)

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
| [AWS bootstrap](aws/bootstrap/main.tf) | Encrypted, versioned state bucket with its KMS key; GitHub OIDC provider; plan and apply roles; organization-wide monthly budget | The author, from the laptop, once | `aws/bootstrap.tfstate` after migration |
| [AWS organization](aws/organization/main.tf) | Organizational units, seven member accounts, centralised root access management, home region enabled in every account, lab guardrail and tag policies, a budget per account | The author, from the laptop | `aws/organization.tfstate` |
| [AWS seeding](aws/seeding/main.tf) | Sealed store for the [blind seeding](../seeding/README.md) seed and the only role that can read it | The seeding workflow, through the apply role | `aws/seeding.tfstate` |
| [Azure foundation](azure/foundation/main.tf) | Resource groups, resource provider registration, guardrail policy assignments, plan and apply identities federated to GitHub, subscription budget | The author, from the laptop | `azure/foundation.tfstate` |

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
| `DenyLongTermCommitments` | No Reserved Instances, Savings Plans or Dedicated Hosts | A lab must never commit to a year of spend |

The `lab-tags` tag policy reports resources whose `lab-zone` tag is outside `shared`, `a`, `b`, `c` and `d`, and standardises `lab-phase`; it reports rather than enforces, so a mistagged resource is visible in cost reports without breaking a build.

In Azure the same limits are policy assignments on the subscription: allowed locations (West Europe and North Europe), allowed virtual machine sizes (small B-series), and a required `lab-zone` tag on resource groups.

## Identity for automation

GitHub Actions never holds cloud keys. It exchanges its OIDC token for short-lived credentials, and each cloud trusts only this repository.

| Identity | AWS | Azure | Usable from |
|---|---|---|---|
| Plan | `lab-github-terraform-plan`: `ReadOnlyAccess` plus state bucket and key | `lab-github-terraform-plan`: Reader on the subscription | Pull requests and `main` |
| Apply | `lab-github-terraform-apply`: `AdministratorAccess` | `lab-github-terraform-apply`: Contributor on the subscription | Only jobs in the `aws-apply` or `azure-apply` GitHub environment |

Both clouds trust GitHub's immutable subject, which carries the numeric owner and repository IDs (`repo:ShaikAdnan-Sec@353197477/enterprise-security-portfolio@1486685435:…`), so the trust cannot pass to anyone who later registers the same names. The apply identities trust the environment claim, not the branch, so an apply runs only in a job on `main` that names the environment. The seeding workflow also refuses to start unless that environment has a required reviewer. Pull requests from forks receive no OIDC token.

The [cloud access workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/cloud-access.yml) tests this every Monday and on demand: each plan identity must sign in without stored credentials, must be refused when it tries to change anything, and each apply identity must refuse a job that is not in its protected environment.

## Deploying

Prerequisites on the laptop: Terraform 1.10 or later (CI uses 1.17.3), AWS CLI v2 signed in as the lab administrator rather than the root user, Azure CLI signed in to the lab tenant, and Python 3.12.

```
python lab/infrastructure/deploy.py aws-bootstrap --budget 250 --alert-email you@example.com
python lab/infrastructure/deploy.py aws-organization --owner-email you@example.com --alert-email you@example.com
python lab/infrastructure/deploy.py azure-foundation --subscription-id <subscription-guid> --budget 100 --alert-email you@example.com
```

Add `--plan-only` to any command to review the plan without changing anything. Terraform asks for confirmation before every apply.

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
| S3 state bucket | Under US$0.01 a month; state files are a few kilobytes with 90 days of versions | |
| AWS Budgets for the organization and each account | Free; none uses budget actions, which are the only paid feature | |
| Organizations, SCPs, tag policy, IAM roles, GitHub OIDC provider, member accounts | Free | |
| Azure resource groups, policy assignments, consumption budget, app registrations | Free | |
| GitHub Actions on the public repository | Free | |

The standing cost of the foundation is therefore about US$1 a month for the state key, and US$1.40 once the first draw is sealed. Everything that runs compute or stores images is created per phase and listed with its cost before it is built.

## Checks

The [infrastructure workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/infrastructure.yml) runs on every change to this folder.

| Check | Tool |
|---|---|
| Formatting | `terraform fmt -check` |
| Validity of every stack | `terraform validate` |
| Lint, including AWS and Azure provider rules | TFLint with the `all` preset of the Terraform ruleset |
| Security misconfiguration | Checkov against the accepted baseline |
| Lab safety rule | Custom Checkov check `CKV_ORV_1` fails any security group or network security group rule that allows ingress from `0.0.0.0/0`, `::/0`, `*` or `Internet`, as required by the [safety rules](../../docs/safety-and-rules-of-engagement.md); it can never be accepted in the baseline |
| Deploy script and safety check behaviour | pytest with fake `terraform`, `aws` and `az` programs, and open and allowlisted fixtures |

## Accepted scanner findings

The [Checkov baseline](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/.checkov.baseline) records findings accepted on specific resources. Anything new fails the build, including the same check on a different resource.

| Resource | Checks | Why it is accepted |
|---|---|---|
| `aws_iam_policy_document.state_key` | CKV_AWS_109, CKV_AWS_111, CKV_AWS_356 | This is a KMS key policy, where `Resource: "*"` means the key itself; access is limited to the account and the two Terraform roles |
| `aws_s3_bucket.state` | CKV_AWS_18 | Access logging would need a second bucket with the same finding; only the two Terraform roles can read the bucket |
| `aws_s3_bucket.state` | CKV_AWS_144 | State is versioned with 90 days of history and every stack can be rebuilt from code, so a second region doubles cost for no recovery gain |
| `aws_s3_bucket.state` | CKV2_AWS_62 | Nothing consumes state change events |
| `aws_secretsmanager_secret.seed` | CKV2_AWS_57 | Rotation would replace a sealed seed that must stay unchanged until it is revealed |
| `aws_secretsmanager_secret.seed` | CKV_AWS_149 | The secret is read by one role in the same account, so the AWS managed key protects it as well as a customer key that costs US$1 a month |

Seeded weaknesses in the zone stacks will be accepted the same way, each with its scenario ID, so the scanner output stays a true list of the unintended.

## Operating notes

| Situation | Action |
|---|---|
| A privileged root task is needed in a member account, for example unlocking a bucket whose policy denies everyone | Detach `lab-guardrails` from that account's organizational unit, run the task with `aws sts assume-root` from the management account, then reattach |
| A new organization refuses to create more accounts (`ConstraintViolationException`) | New organizations start with a limit of 5 accounts including the management account; the lab needs 8. In Service Quotas, in US East (N. Virginia), request 10 for the AWS Organizations quota "Default maximum number of accounts", then run the organization stack again; it creates only the missing accounts |
| An account is no longer needed | Remove `prevent_destroy` for that account in a reviewed change; AWS keeps a closed account suspended for 90 days |
| Spend alert | Budgets email at 80% of an account's limit and when the forecast passes 100%; the organization budget also emails at 50% |
