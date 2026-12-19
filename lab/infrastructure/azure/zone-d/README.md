# Zone D: Orvessa Europe on Azure

!!! abstract "What this demonstrates"
    - **Skills:** Azure platform design in Terraform, private networking for PaaS, managed identities instead of secrets, constrained role delegation, Microsoft Sentinel collection, environments that exist only while they are used, building a sealed random draw without revealing it
    - **Standards:** MITRE ATT&CK T1552.001, T1078.004, T1199 and T1133, CIS Controls v8.1 safeguards 3.10, 4.4, 5.4 and 8.9, SLSA build provenance, DORA Article 9
    - **Evidence:** [platform](main.tf), [network](network.tf), [what runs](running.tf), [identities](../europe-identity/main.tf), [on/off script](switch.py), [Terraform tests](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/azure/zone-d/tests/zone_d.tftest.hcl), [script and workflow tests](../../test_zone_d.py), [live tests](live/check_open.py), workflows for [on](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-d.yml) and [off](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/.github/workflows/zone-d-off.yml)

Orvessa Europe B.V. runs its [settlement service](../../../applications/settlement/README.md) in one Azure subscription in Sweden Central, under the Group's Entra ID tenant, administered by two outside contractors. This stack builds that estate with the weaknesses the assessment is meant to find.

**Status:** built in Azure and proven, by its live tests and by hand. [Run 4](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50217371449) and [run 5](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50232787592), on 2026-12-18, passed every step; run 5 built the zone in 11 minutes and was followed by an evidence session in which staff, the server administrator and a contractor signed in by hand, and the [off workflow](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50239402990) emptied the running group in seven minutes. [Proven in Azure](#proven-in-azure) records both. The first three builds, on 2026-12-17, stopped on limits only Azure could show, each before anything was left running.

## What is built

```mermaid
flowchart LR
    staff[Allowlisted staff] -->|HTTPS| app
    admin[Server administrator] -->|HTTPS| bastion
    subgraph running["rg-orvessa-europe-running: exists only while Zone D is on"]
        app[App Service<br/>settlement, bank, installer]
        bastion[Azure Bastion]
        vm[OEU management server<br/>Windows Server 2025]
        pe[Private endpoints]
    end
    subgraph platform["rg-orvessa-europe-platform: kept"]
        sql[(Azure SQL)]
        kv[Key Vault]
        st[(Settlement files)]
        bk[(The bank's record)]
        law[Sentinel workspace]
    end
    bastion --> vm
    app --> pe
    pe --> sql
    pe --> kv
    app -->|service endpoint| st
    app -->|service endpoint| bk
    platform --> law
    app --> law
```

| Resource group | Holds | While off |
|---|---|---|
| `rg-orvessa-europe-platform` | Network and security groups, storage accounts for the settlement files and for the simulated bank, Key Vault with three RSA keys, Azure SQL serverless database, Log Analytics workspace with Sentinel, and the rule that collects the management server's sign-ins | Kept: data, keys and 90 days of logs survive |
| `rg-orvessa-europe-running` | App Service plan and three applications, Bastion, management server with its disk and Azure Monitor agent, two public addresses, two private endpoints and their DNS zones | Empty |

## Switching on and off

Two workflows do it. **Zone D on** runs in the `azure-apply` environment, which requires a reviewer. **Zone D off** runs on request, after a failed or cancelled build, five hours after every switch-on, and twice every night from 23:07 Malaysia time, in the `azure-off` environment, which has no reviewer so that it can run unattended. The five hours are a wait timer on the `zone-d-session` environment, started afresh by every switch-on. They do not depend on GitHub's schedule, whose first nightly run started more than seven hours late. The workflows are separate so that a build nobody approved can never hold up the nightly switch-off; off waits only for a build that is really running, at most two hours, and on waits only for a switch-off that has begun deleting, whichever of the three workflows runs it, so they cannot wait for each other. When a session's five hours end, its switch-off first asks whether a later switch-on has since built the zone successfully, which starts five hours of its own; only then does the zone stay on, and the run's summary says that nothing was removed. A later switch-on that is still waiting for approval, was rejected or failed does not count, and only a successful build can replace the waiting timer, so none of them can cancel it. Rejecting a build before it begins leaves a running zone alone.

| Step of on | What it ensures |
|---|---|
| Approval | The environment has a required reviewer, the session limit is set, the build and switch-off environments accept `main` only, a draw is sealed and the accounts are configured |
| Images | Both are public, resolved to a digest, and carry an attestation from the settlement workflow on `main` |
| Draw | The [sealed draw](../../../seeding/README.md) is read through the reader role and turned into a variables file outside the repository |
| Build | `switch.py apply` builds the kept, free part first and starts the part charged by the hour only once that stands. It runs Terraform with all output withheld; a failure shows only the error code and the type of resource, because a provider's message can quote the address it refused. A lock left by an interrupted build is removed once it is older than the longest build or was left on the same runner, the database's audit setting is adopted if Azure creates it but answers with an error, and a state Terraform could not save is saved afterwards with fresh credentials |
| Load | The runner's own address is let in, 30 days of synthetic captures are published once and marked complete last, and the installer creates the schema and settles the first 25 days. On later builds it finds the work done |
| Live tests | [check_open.py](live/check_open.py) while the runner is let in, including that the vault unwrapped the data protection keys and that database sign-ins reached Sentinel since the build began, then its access is removed and [check_closed.py](live/check_closed.py) must be refused |

**Off** deletes every resource in the running group in an order Azure accepts, repeats until the group is empty, and fails if anything is left after 45 minutes or is of a type it does not know. Its identity can read and delete inside that one resource group and do nothing else, so a stolen token can end a lab session but not change or read the data behind it.

## Cost

List prices for Sweden Central from the Azure retail price list on 2026-12-16, in US dollars before tax.

| While on | Per hour |
|---|---|
| Azure Bastion, Basic | 0.190 |
| Management server, Standard_D2as_v7 with Windows | 0.189 |
| App Service plan, P0v3 Linux | 0.089 |
| Two private endpoints | 0.020 |
| Two public addresses | 0.010 |
| Management server disk, 64 GB Standard SSD, and two private DNS zones | 0.009 |
| **Total** | **0.51** |

Logs add US$5.59 a gigabyte with a daily cap of 0.1 GB, so about US$0.56 on a busy day; Azure can pass the cap slightly before it stops, and bills what it took in. An evening of four hours costs about US$2 to US$2.60.

| While off | Per month |
|---|---|
| Azure SQL, serverless under the free offer: 100,000 vCore-seconds and 32 GB a month, and it pauses instead of charging when they run out | 0.00 |
| Two storage accounts, well under 1 GB | under 0.05 |
| Key Vault, charged per 10,000 operations | under 0.05 |
| Log Analytics and Sentinel: 90 days of retention are included and activity logs are free | under 0.50 |
| **Total** | **under 1** |

## Seeded conditions

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-72 | [main.tf](main.tf), [running.tf](running.tf) | The storage account accepts shared keys, and the settlement service's configuration carries an account-wide token with read, write, list and delete rights that lasts five years. Whoever reads the configuration can read every merchant's bank account and plant sales | Terraform test, [live test](live/check_open.py), [settlement tests](../../../applications/settlement/README.md#seeded-conditions) |
| SC-73 | [europe-identity](../europe-identity/main.tf) | A contractor's guest account is a permanent Owner of the whole subscription, with no expiry, approval or review | [Terraform test](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/azure/europe-identity/tests/identity.tftest.hcl) |
| SC-74 | [network.tf](network.tf) | A variant. Whether it is in the build is decided by the sealed draw and is not stated before the reveal; both outcomes are tested | Terraform test of both outcomes |
| SC-75 | [main.tf](main.tf) | Sentinel receives the subscription's activity logs, but nothing sends it Entra ID sign-in or audit logs, so a guest signing in from a new country leaves no trace there | Terraform test, [a test that no stack exports them](../../test_zone_d.py) |
| SC-97 | [main.tf](main.tf) | The payment-signing and data protection keys have no expiry date and no rotation policy, so a key that leaked years ago still signs payment files the bank accepts | [Terraform test](tests/zone_d.tftest.hcl) |

SC-76, the incomplete DORA register, is a document: see the [register](../../../dora-register/README.md).

## What keeps it safe

| Area | Implementation |
|---|---|
| Reach | Applications, their deployment endpoints, storage and Bastion are configured to refuse every address outside the allowlist, and the live tests prove it for the settlement service, the bank and storage; the vault and the database have no public address; remote desktop is never open to the internet, whatever the draw says. Single addresses only: ranges are refused by the variable itself |
| Secrets | The service signs in to Entra ID, SQL, the vault and the registry without a stored secret. The one token in its configuration is SC-72 |
| Guests | Both contractors are outside addresses that reach the owner's lab mailbox, with no account in the Group's tenant. They sign in with a one-time code sent by email. Their sign-in is blocked except while the owner opens it for an exercise, and `deploy.py` asks Entra ID after every change whether each guest can sign in and fails if the answer is not what the run set |
| Delegation | The pipeline may grant only four data roles, only to service principals and only on the platform group. It cannot create an Owner |
| The draw | The state that records it is denied to the plan role and read by a role usable only from the reviewed environment. The AWS apply role and the owner's administrator could also read it, and the owner and Azure's plan identity could list the network rules. No workflow does, and not looking before the reveal is a discipline, not a control |

### When Azure cannot read the SQL audit setting

During the first builds, Azure recorded a successful write to the audit setting on the master database. Repeated reads of the same setting sometimes returned HTTP 409 with `InvalidAuthenticationToken`. A failed read cannot establish that the setting is missing.

The switch verifies the existing setting's name, workspace and enabled SQL audit category before importing it. On this conflict it waits 2, 4, 8, 16 and 30 seconds before retrying a read, import or pre-change refresh. Some provider errors give only HTTP 409. The switch accepts that shorter response only for the SQL audit setting, and checks state again before repeating an import. If Azure created the setting during the free stage but reported an error, the switch can adopt it and retry that stage. It never automatically repeats the hourly stage after changes have begun. Persistent failures stop the build. The local tests reproduce these responses with stand-ins. [Run 4](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50217371449) adopted the existing setting and completed with the retries in place; its log does not show whether Azure answered 409 that time.

## First build, for the owner

1. `deploy.py aws-bootstrap` again, which adds the role that holds this stack's state.
2. `deploy.py azure-foundation` again, which moves the region to Sweden Central, adds the running group and the switch-off identity, and lets the pipeline grant Storage Blob Data Reader.
3. `deploy.py azure-europe-identity`, with two outside addresses for the contractors. It also gives the server administrator the login and Reader roles on the running group. Entra ID refuses addresses with a plus sign; Gmail ignores dots, so one Gmail mailbox gives several valid addresses.
4. `az feature register --namespace Microsoft.Compute --name EncryptionAtHost`, once per subscription. Repository variables `AWS_ZONE_D_ROLE_ARN`, `AZURE_OFF_CLIENT_ID` and `SETTLEMENT_CLIENT_ID` from the outputs, the secret `LAB_ALLOWLIST`, both container packages set to public, the `azure-apply` and `azure-off` environments limited to the `main` branch, and a `zone-d-session` environment with a wait timer of 300 minutes, limited to `main` as well.
5. Seal the first draw with the Seeding workflow, then run **Zone D on**.

## Proven in Azure

[Run 4](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50217371449) on 2026-12-18, at commit 65d26f6, built the zone from code and ran the [live tests](live/check_open.py) against it:

| What | Evidence |
|---|---|
| The service signs in to Azure SQL with its managed identity, the server administrator being the installer's identity named by its client ID | `/readyz` answered 200; the installer prepared the database and the settlement history loaded |
| Payment files are signed with a Key Vault key and executed by the bank stand-in | At least 25 executed files, each with a signed payment file and bank report in storage |
| The vault's keys were created through Azure Resource Manager with the vault open to Azure's trusted services only | The build created them; the vault and the SQL server report public network access disabled |
| Staff are sent to the Group's directory | The service's page answered 302 to `login.microsoftonline.com` with the Group's tenant |
| SC-72 is in place | The configuration holds a storage token that lasts for years, is wide and uses the shared key |
| An address outside the allowlist is refused | The settlement service, the bank and the storage account answered 403 to the runner once its access was taken away |
| The Windows image starts on a D2as v7 server and its Entra sign-in extension installs | The server ran and the extension reported `Succeeded` |
| Logs reach Sentinel | Two minutes after the tests the workspace held 274 Azure activity records, 273 diagnostic records, 1,069 storage records, and 25 HTTP and 32 console records from App Service, counted since the first build on 2026-12-17 |
| The data protection keys are unwrapped by Key Vault | The vault's audit log in Sentinel records two successful `KeyUnwrap` calls on the `data-protection` key, and 25 `KeySign` calls on each signing key |
| Database sign-ins reach Sentinel | Ten `DATABASE AUTHENTICATION SUCCEEDED` events from the SQL audit arrived in the workspace |
| The SQL audit setting is adopted | The build adopted the setting Azure had created and completed with the [retries](#when-azure-cannot-read-the-sql-audit-setting) in place |
| Switching off removes everything | The switch removed all 19 resources in ten minutes, retrying through two passing Azure errors, and left the running group empty |

### Evidence session, 2026-12-18

[Run 5](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50232787592), at commit 150b4f4, built the zone with the fixes from the independent review, and its live tests also found the data protection keys unwrapped in the vault and database sign-ins in Sentinel. The zone was on from 05:32 to 06:29 UTC. Counts come from the Sentinel workspace for that hour; addresses and the lab mailbox are left out.

| What | Evidence |
|---|---|
| A member of staff signs in by hand and works | Anouk Hendriks changed her first password and reached the settlement service with her role ([screenshot](evidence/staff-sign-in.jpg)). The service logged `settlement.auth.signed_in` for her |
| The client address reaches the audit trail | Each sign-in and refusal carries the browser's public address, the same one the owner's machine reports |
| An account without a settlement role is refused by the service | The owner's administrator signed in and the service logged three `settlement.authz.denied`. Entra ID let that account through because Microsoft [exempts Global Administrators](https://learn.microsoft.com/en-us/entra/identity-platform/howto-restrict-your-app-to-a-set-of-users) from "assignment required", so the service's own role check is the layer that held |
| The server administrator signs in to the management server with Entra ID through Bastion Basic | Bas de Jong reached the OEU-MGT-00005 desktop from the Azure portal with no server password ([screenshot](evidence/server-sign-in.jpg)) |
| The server's sign-ins reach Sentinel | `SecurityEvent` holds his remote desktop sign-in (4624, type 10), explicit credentials (4648) and Entra ID adding him to Administrators (4732), within seconds |
| SC-73: an outside guest is Owner of the whole subscription | The guests were opened through `deploy.py --open-contractor-sign-in` at 06:14 UTC. Joris Kuiper signed in with a code sent to the lab mailbox and saw the subscription with the Owner role ([screenshot](evidence/contractor-owner.jpg)). At 06:21 both guests were blocked again, Entra ID confirmed it, and their sessions were revoked |
| SC-75: that sign-in leaves no trace in Sentinel | For the same hour the workspace holds no `SigninLogs` or `AuditLogs` record and no activity by a guest |
| The off workflow removes a running zone on its own | [Zone D off](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/actions/runs/50239402990), started by hand, removed every resource with the switch-off identity in six and a half minutes; the running group was empty afterwards |

Screenshots have the account names, the tenant name, the subscription ID and the Bastion address blurred.

## Not proven yet

- The scheduled checks at night and after five hours, which have run against an empty group but not yet against a running zone
- That a specific change to settlement data can be traced in the SQL audit to the identity that made it; database sign-ins reach Sentinel, individual changes have not been traced yet

## If a build is interrupted

| Situation | Action |
|---|---|
| The runner was lost or the run was cancelled | The off workflow follows by itself. Run **Zone D on** again; it removes the old lock |
| Terraform reports that a resource already exists, which means it was created in the moments before the state was lost | Add an `import` block for it in a reviewed commit, run **Zone D on**, then remove the block |
| A runner's address was left in the storage firewall | The next build restores the list to the allowlist; to do it sooner, remove it in the portal |
| The nightly run started late or not at all | The five-hour limit has already switched the zone off. GitHub can start schedules hours late, and stops them in a repository with no activity for 60 days; then enable the workflow again before switching Zone D on after a long pause |

## Decisions

| Decision | Reason |
|---|---|
| Resources are deleted one by one rather than with `terraform destroy` or an empty template in Complete mode | Destroying would need the state, and with it the draw, in an unattended job. Microsoft no longer recommends Complete mode and is retiring it, and it would need the right to create deployments |
| The management server's computer name carries the run number | Entra ID refuses to join a server under a name it already knows, and the old name outlives the server |
| The bank and the installer run beside the service | Only the bank is a simulation, because a real one cannot be sent invented payments. The installer runs inside the network because the database has no public address |
| The bank keeps its record in its own storage account | A real bank's records are not in its customer's storage. If they were, the SC-72 token could erase them and have a file paid twice |
| The contractors are guests by email address, not from a tenant of their own | Microsoft creates a second workforce tenant only for a tenant with a paid Entra ID licence, which the lab does not need before the identity phase. The weakness is the same, a real outside guest with permanent Owner, and small contractors are often given access this way. What it cannot show is trust between two tenants, such as accepting the other side's multi-factor sign-in. [Program 06](../../../../programs/06-identity-and-access-management/README.md) needs the licence anyway, and the contractor gets its own tenant then |
| The load happens once | Later builds continue with the same merchants, balances and audit trail. Five captured days are left open for exercises |
| The vault's firewall lets Azure's trusted services pass | Without it, Azure's own management service cannot create the signing keys. Every caller still has to sign in and hold a role on the key, and no public address is opened |
| P0v3 rather than a Basic plan | Three containers need its 4 GB of memory |
| A Windows Server Azure Edition image with hotpatching | Security updates apply without restarts during short sessions |
| Storage is reached through a service endpoint, the vault and database through private endpoints | Files are exchanged with other parties by allowlisted address, so storage needs its public name; the other two do not |
| The bank may read only `payments` and write only `bank-status` in the settlement account | It needs nothing else, and a compromised bank workload must not rewrite captures, onboarding or the payment files it executes |
| The management server encrypts at the host as well | The temporary disk and caches are encrypted too, at no extra cost |
| Bas de Jong, the settlement administrator, signs in to the management server, with the roles on the running group | Entra ID refuses guest accounts on Windows servers, and Owner does not include sign-in. Roles on the group cost nothing, survive the switch-off and apply to each new server |
| The server's sign-ins go to Sentinel through an Azure Monitor agent | Successful and failed sign-ins, logoffs, explicit credentials, special privileges, new accounts, group changes and lockouts on the server an outsider would reach first |
| Logs are capped at 0.1 GB a day | It keeps a forgotten session from running up a bill. Once the cap is reached the workspace stops taking in every table, including the vault and database audit, until the next day; a session that needs more raises it first. A real company would not cap security logs |
| GitHub Actions are referenced by their major version from their publishers | A digest is safer but, without the version comment Renovate writes beside it, cannot be read or updated, and this repository allows no comments. Python packages and Terraform providers are pinned exactly, the providers with hashes in each stack's lock file |
