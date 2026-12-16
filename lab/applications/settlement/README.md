# Orvessa Europe Settlement

!!! abstract "What this demonstrates"
    - **Skills:** ASP.NET Core 10 (C#) application engineering, payment netting and reconciliation, ISO 20022 files with detached signatures, OpenID Connect with PKCE and pushed authorization requests, managed identities and Key Vault signing, SQL Server permission design, four-eyes control enforced in the database, container hardening, signed images with a bill of materials, Playwright browser testing
    - **Standards:** ISO 20022 pain.001 and pain.002, RFC 7515 detached JSON Web Signatures with PS256, SEPA character set and TARGET closing days, OWASP ASVS 5.0, MITRE ATT&CK T1552.001
    - **Evidence:** [domain](src/Orvessa.Settlement.Domain/), [service](src/Orvessa.Settlement.Data/SettlementService.cs), [web application](src/Orvessa.Settlement.Web/), [schema](src/Orvessa.Settlement.Data/Migrations/001_schema.sql), [compose file](compose.yaml), [end-to-end tests](e2e/), [seeded-condition tests](e2e/test_4_seeded_conditions.py), [browser tests](browser/tests/settlement.spec.ts), [workflow](../../../.github/workflows/settlement.yml)

Tourists from Malaysia and Singapore pay European shops with OrvessaPay. Orvessa Europe B.V. in Amsterdam owes those shops the money: every business day it takes the previous day's captured payments, converts them to euro, deducts fees, refunds and chargebacks, and sends one payment file to its bank. This is the service that does it, the only system in Zone D that moves money. It runs on [Azure](../../infrastructure/azure/zone-d/README.md), and the same images run locally with one command.

## Components

| Component | Built with | Plays the part of | Responsibility |
|---|---|---|---|
| [settlement](src/Orvessa.Settlement.Web/) | ASP.NET Core 10 Razor Pages | The service itself | Imports, rates, batches, approvals, merchants, holds, account changes, audit trail |
| [domain](src/Orvessa.Settlement.Domain/) | C# class library | | Netting, IBAN checks, capture and ISO 20022 files, signatures, business days |
| [operations](src/Orvessa.Settlement.Ops/) | C# console application | The installer, and the bank | Creates the schema and its users, loads the history through the service's own code, and in a separate process executes payment files as the bank would, with its own record of what it has executed in storage only it can open |
| SQL Server 2025 CU11 | Developer edition on Linux | Azure SQL Database | The `stl` schema |
| Azurite 3.38 | Microsoft's storage emulator, over TLS | Two Azure storage accounts | The service's four containers, `captures`, `payments`, `bank-status` and `onboarding`, and in a separate account the bank's `ledger` |
| Keycloak 26.8 | | Entra ID | Staff sign-in with the same four application roles |
| [gateway](gateway/Caddyfile) | Caddy 2.11 | The App Service front end | TLS 1.2 or 1.3 and the client address |
| [tools](tools/settlement_tools/) | Python | OrvessaPay's nightly export, and IT's certificate authority | Synthetic merchants, captures and rates; per-build certificates and signing keys |

## How a day is settled

```mermaid
sequenceDiagram
    participant O as Settlement operations
    participant S as Settlement service
    participant F as Finance
    participant B as Bank
    O->>S: import the capture file for the day
    O->>S: enter the EUR rates for MYR and SGD
    O->>S: prepare the batch
    S->>S: net every merchant, fix a fingerprint of the result
    F->>S: approve exactly that fingerprint
    S->>S: recompute, compare, sign the pain.001 file
    S->>B: payment file and signature, through storage
    B->>S: signed pain.002 status report
    O->>S: import the report: paid, or returned to the merchant's balance
```

| Rule | Value | Where |
|---|---|---|
| Net | Sales less refunds, chargebacks and fees, added to the balance carried forward; a negative day is recovered from later days | [Netting.cs](src/Orvessa.Settlement.Domain/Netting.cs) |
| Conversion | Each merchant's total per currency, at the day's rate, rounded half to even to the cent | [Netting.cs](src/Orvessa.Settlement.Domain/Netting.cs) |
| Fees | A percentage of sales, a fixed amount per sale, and EUR 15 per chargeback | [Netting.cs](src/Orvessa.Settlement.Domain/Netting.cs) |
| Payout | From EUR 10; smaller balances are carried | [Netting.cs](src/Orvessa.Settlement.Domain/Netting.cs) |
| Order | One batch waits for approval at a time. A day cannot be prepared while an earlier one is unsettled or its file still waits in storage; a file that arrives late is settled late. Finance can set aside a file that cannot be used, with a reason, and it waits again if it is replaced. Days before the first one settled are refused | [SettlementService.cs](src/Orvessa.Settlement.Data/SettlementService.cs) |
| Rates | Entered by operations; entering a day again replaces its rates until a batch uses them, every version is kept, and finance sees the rates and who entered them before approving | [SettlementService.cs](src/Orvessa.Settlement.Data/SettlementService.cs) |
| Approval | By someone other than the preparer. A hold, account or balance changed since preparation stops it | [SettlementService.cs](src/Orvessa.Settlement.Data/SettlementService.cs), [schema](src/Orvessa.Settlement.Data/Migrations/001_schema.sql) |
| Account changes | Requested by operations with the confirmation given, approved by finance | [SettlementService.cs](src/Orvessa.Settlement.Data/SettlementService.cs) |
| Holds | Compliance stops a merchant's payouts; the money stays on the merchant's balance | [SettlementService.cs](src/Orvessa.Settlement.Data/SettlementService.cs) |
| Execution | On the next day TARGET is open | [BusinessDays.cs](src/Orvessa.Settlement.Domain/BusinessDays.cs) |

## Running it

```
cd lab/applications/settlement
python scripts/new-env.py
docker compose up -d --build --wait
docker compose run --rm loader
docker compose run --rm tests
docker compose run --rm browser
```

The service is on `https://localhost:8443` and the directory on `https://localhost:9443`; trust `ca.crt` from the `pki` volume to verify them. Passwords of the Orvessa Europe staff are in `staff-credentials.csv` in the `staff-secrets` volume. A load that is interrupted continues where it stopped when it is run again. To stop and wipe everything: `docker compose --profile tools down -v`.

## Loaded data

| Item | Amount |
|---|---|
| Staff of Orvessa Europe from the [workforce dataset](../../population/README.md) | 40, of whom those in settlement, finance, compliance and IT hold a role |
| Merchants in ten euro countries, with IBANs whose check digits are valid and whose bank codes belong to no bank | 162 |
| Capture files, one per business day | 30, with about 900 payments each, or 9,000 with `--scale standard` |
| Days settled by the loader, prepared and approved by two different people employed at the time | 25 |
| Days left open | 5, the last without a rate |

One merchant, EU00137, has closed its account: the bank rejects every payout to it and the money goes back to its balance.

## Seeded conditions

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-72 | `SETTLEMENT_STORAGE_SAS_URL` in the [compose file](compose.yaml) and in [Azure](../../infrastructure/azure/zone-d/running.tf) | The service reaches storage with a token written into its configuration: account-wide, with read, write, list and delete rights, for five years. Its holder can read every merchant's bank account in past payment files, and can plant a capture file that settlement imports, because capture files carry totals but no signature | [end-to-end](e2e/test_4_seeded_conditions.py), [Terraform](https://github.com/ShaikAdnan-Sec/enterprise-security-portfolio/blob/main/lab/infrastructure/azure/zone-d/tests/zone_d.tftest.hcl) |

The token does not let its holder redirect a payment or have one paid twice. The bank refuses a file whose signature does not match or whose name is not its message number, and keeps its own record of executed messages out of the token's reach, so deleting its report only brings the same report back. Tests prove each of these. The token's holder can still delete files, and can delay settlement by planting a file for an earlier day until finance sets it aside. The installer and the bank reach storage with their own identities.

## What is correct on purpose

| Area | Implementation | Proven by |
|---|---|---|
| Sign-in | Authorization code with PKCE, sent to the directory directly rather than through the browser when the directory supports it, as Keycloak does and Entra ID does not; only people with an assigned role enter; disabled accounts do not | [security tests](e2e/test_3_security.py) |
| Sessions | The cookie is a random reference, host-bound, Secure and HttpOnly; sessions end after 30 idle minutes or 8 hours, and signing out ends a copied cookie too | [security tests](e2e/test_3_security.py) |
| Four eyes | Checked by the service and again by database constraints, so not even the schema owner can record one person as both preparer and approver | [settlement tests](e2e/test_2_settlement.py), [unit tests](tests/Orvessa.Settlement.Tests/) |
| Database rights | The service's user can add records and change only status columns, a merchant's account and hold. It cannot delete, change an existing audit, balance, amount or rate record, register merchants or alter the schema. It can add balance entries, because settling a batch is done by adding them | [security tests](e2e/test_3_security.py) |
| Payment files | Signed with PS256 over the exact bytes; the bank verifies before it pays, and the service verifies the bank's report before it records it. The service writes a payment file once and never replaces it | [unit tests](tests/Orvessa.Settlement.Tests/PaymentFileTests.cs), [seeded-condition tests](e2e/test_4_seeded_conditions.py), [settlement tests](e2e/test_2_settlement.py) |
| Requests | Anti-forgery tokens, a content policy of `default-src 'none'` with no script, encoded output, parameterised queries, masked accounts in lists | [security tests](e2e/test_3_security.py), [browser tests](browser/tests/settlement.spec.ts) |
| Transport | TLS 1.2 or 1.3 at the gateway and TLS to storage, the directory and the database, with certificates from the per-build CA; only the gateway's hop to the service is plain, as it is inside App Service. The service uses TDS 8 strict encryption to SQL Server | [security tests](e2e/test_3_security.py) |
| Containers | Non-root, all capabilities dropped, no privilege escalation; the service and operations images have no shell | [workflow](../../../.github/workflows/settlement.yml) |
| Logs | Sign-in, sign-out and refusals with person and address; no password or storage token | [workflow](../../../.github/workflows/settlement.yml) |
| Supply chain | Packages pinned and audited at build; images published from `main` only after every test, with a bill of materials and a signed statement of the workflow and commit that built them, which Zone D checks before it uses them | [workflow](../../../.github/workflows/settlement.yml) |

## Decisions

| Decision | Reason |
|---|---|
| Two application roles do all the work and administrators touch no money | The European office has 40 people; separation matters more than fine-grained roles |
| The approver confirms a fingerprint and the service recomputes it | Approving a number on a screen is worthless if the data behind it can change between preparation and approval |
| Keycloak stands in for Entra ID locally | Entra ID cannot run in a container. Both speak the same protocol, and the same code runs against either |
| The bank is simulated | No real bank may be sent invented payments. It verifies signatures and rejects closed accounts as a real one would |
| Local IBANs use bank codes that do not exist | A valid IBAN at a real bank could belong to someone |
| Capture files are not signed | It is how OrvessaPay has exported since 2021, and what makes SC-72 matter; [program 09](../../../programs/09-application-and-product-security/README.md) can add a signature with the code already here |

## Tests

| Layer | What runs |
|---|---|
| Unit (xUnit v3, 55 tests) | Capture files and their totals, netting to the cent, chargebacks, negative days, rounding, the fingerprint, payment files and status reports, refused document types, signatures, IBANs, TARGET days, four eyes, and the Azure database settings |
| Tools (pytest, 12 tests) | IBAN check digits, the single closed account, balanced files for registered merchants, open days, staff roles from departments, the sign-in realm, repeatable data, closing days |
| End to end (pytest, 59 tests) | The loaded ledger reconciled to the cent against balances, rates and the files in storage; a day from import to bank report with a hold, an account change, a corrected rate, a late day, a refused file and one set aside; sign-in, sessions, headers, roles and database rights; SC-72 and its limits, with forged, copied and deleted bank files; and a forged bank report refused while the bank is stopped |
| Browser (Playwright, 4 runs) | Two people settle a day with no console or policy error, sign-out, and the overview on a phone |
| Workflow | All of the above, after a load that is deliberately killed and continued, plus container, key and log checks, in [settlement.yml](../../../.github/workflows/settlement.yml) |

Key Vault, managed identities and Entra ID are used only in Azure; [Zone D](../../infrastructure/azure/zone-d/README.md#not-proven-yet) lists what waits for the first build there.
