# Sendera Loan Management System

!!! abstract "What this demonstrates"
    - **Skills:** ASP.NET Core 10 (C#) server-rendered application engineering, SQL Server 2025 schema and permission design, cookie authentication with lockout, server-side session revocation and forced password change, role- and branch-based authorisation, flat-rate loan mathematics with effective-rate disclosure, daily late-charge accrual and early-settlement rebates, a per-build certificate authority with TLS on every service connection, container hardening, deliberate-vulnerability engineering with regression tests, synthetic financial data generation, Playwright browser testing
    - **Standards:** Moneylenders Act 1951 interest caps (18% unsecured, 12% secured), OWASP Top 10:2025 A01 and A05, OWASP ASVS 5.0 sessions and access control, NIST SP 800-63B password length and blocklist rules, CIS Controls v8.1 safeguards 3.10, 4.1, 6.2 and 8.2, MITRE ATT&CK T1190, T1565.001 and T1657
    - **Evidence:** [web application](src/Sendera.Lms.Web/), [loan domain](src/Sendera.Lms.Domain/), [schema](src/Sendera.Lms.Web/Database/Migrations/), [compose file](compose.yaml), [certificate authority](tools/lms_tools/pki.py), [loader](tools/lms_tools/loader.py), [end-to-end tests](e2e/), [seeded-condition tests](e2e/test_seeded_conditions.py), [browser tests](browser/tests/lms.spec.ts)

This is LMS01, the loan system of Sendera Microlend, the Kuching micro-lender Orvessa acquired in August 2026 ([company profile](../../../company/company-profile.md)). Sendera bought it from a local vendor as Lupar LoanDesk 7.4, a fictional product, and its 167 users run every micro-loan through it: loan officers at five branches capture borrowers and applications, credit assessment decides, finance pays out and posts repayments, collections chases arrears. It is the system Orvessa's assessment finds first in Zone B, because it holds the borrowers' MyKad numbers, bank accounts and the money. The catalogued weaknesses are built in on purpose and held in place by tests.

## Components

| Component | Built with | Plays the part of | Responsibility |
|---|---|---|---|
| [lms](src/Sendera.Lms.Web/) | ASP.NET Core 10.0 Razor Pages, Dapper, Microsoft.Data.SqlClient 8 | The vendor application on LMS01 | Sign-in, borrowers, applications, credit decisions, disbursement batches, repayments, collections, write-off, reports and export, user administration, audit trail |
| [domain](src/Sendera.Lms.Domain/) | C# class library | The vendor's loan engine | Products and statutory caps, flat-rate schedules, effective rate, arrears and late charges, payment allocation, early settlement, approval routing, MyKad validation |
| SQL Server 2025 CU11 | Developer edition on Linux | The LMS01 database | `lms` schema; TLS 1.2 or 1.3 forced on every connection |
| [migrate](src/Sendera.Lms.Web/Infrastructure/Migrator.cs) | The application image, run once | The vendor's installer | Creates the database and its two logins, applies the migrations and grants the application login its rights, all as `sa` |
| [bureau](tools/lms_tools/bureau.py) | Python | A credit reporting agency | Returns a credit report over HTTPS for a MyKad to a caller with the right bearer key and a consent reference |
| [gateway](gateway/Caddyfile) | Caddy 2.11 | The IIS front end | HTTPS on `lms.sendera.local:8443` with TLS 1.2 or 1.3, HSTS, forwarding the client address |
| [tls-init](tools/lms_tools/pki.py) | Python | IT's issuing CA | A per-build CA issues certificates for SQL Server, the bureau, the gateway and the application's data protection, then its private key is discarded; each service volume receives only its own key |
| [loader](tools/lms_tools/loader.py) | Python | The migration from LoanDesk 5 | Sendera staff from the workforce dataset and three years of synthetic loan history |

Every long-running container runs as a non-root user with all Linux capabilities dropped and privilege escalation blocked; SQL Server gets back only `NET_BIND_SERVICE`, which its binary carries as a file capability, and the application, bureau and gateway run on read-only file systems. The application connects to SQL Server as `lms_app`, which can select, insert and update in the `lms` schema but cannot delete, alter the schema, or change or delete the audit trail; the loader uses `lms_owner`. Secrets are generated per build into a git-ignored `.env`.

## How a loan flows

```mermaid
sequenceDiagram
    participant O as Loan officer (branch)
    participant L as LMS
    participant B as Credit bureau
    participant C as Credit assessment
    participant F as Finance
    O->>L: borrower with MyKad, business, income and payout account
    O->>L: application: product, amount, term (draft with quote)
    O->>L: submit with the borrower's signed consent
    L->>B: report for MyKad and consent reference
    B-->>L: score, grade, commitments, arrears
    L->>L: debt service ratio, route by product and amount
    alt fast-track (unsecured, up to RM 5,000)
        O->>L: approve at the branch
    else standard or above RM 20,000
        C->>L: assess and recommend
        C->>L: approve (another assessor, or the head of credit above RM 20,000)
    end
    F->>L: payment batch of approved loans
    L-->>F: bulk payment file for the bank, schedule from the value date
    F->>L: repayments by DuitNow, cash, FPX, IBG or cheque
```

| Rule | Value | Where |
|---|---|---|
| Products | Mikro Usahawan 16% flat, RM 1,000–20,000, 6–36 months; Tani Lestari 14% flat, RM 1,000–15,000, 6–24 months; Mikro Aset 10.5% flat secured on an asset, RM 5,000–50,000, 12–60 months | [Products.cs](src/Sendera.Lms.Domain/Products.cs) |
| Interest | Flat on the full amount for the whole term, the method moneylenders use; the effective rate on the reducing balance is disclosed beside it (18% flat over a year is 31.72%) | [Schedule.cs](src/Sendera.Lms.Domain/Schedule.cs) |
| Statutory caps | 18% a year unsecured and 12% secured, checked in the domain and by a database constraint | [schema](src/Sendera.Lms.Web/Database/Migrations/001_schema.sql) |
| Affordability | Debt service ratio is the instalment plus bureau-reported commitments over disposable income, at most 60% | [Approval.cs](src/Sendera.Lms.Domain/Approval.cs) |
| Approval routes | Fast-track at the branch for unsecured loans up to RM 5,000 with a bureau score of at least 600; a credit assessor other than the one who assessed it up to RM 20,000; the head of credit above that, after an assessor's recommendation | [Approval.cs](src/Sendera.Lms.Domain/Approval.cs) |
| Borrowers | Valid MyKad with a birthplace code in use, 18 or older, at most 70 at maturity, one record per MyKad | [MyKad.cs](src/Sendera.Lms.Domain/MyKad.cs) |
| Arrears | Days past due from the oldest unpaid instalment; buckets of 1–30, 31–60, 61–90, 91–180 and over 180 days | [Repayments.cs](src/Sendera.Lms.Domain/Repayments.cs) |
| Late charges | 8% a year on the overdue balance of each instalment, accrued day by day and kept when a partial payment reduces the balance | [Repayments.cs](src/Sendera.Lms.Domain/Repayments.cs) |
| Allocation | Late charge, then interest, then principal, oldest instalment first | [Repayments.cs](src/Sendera.Lms.Domain/Repayments.cs) |
| Early settlement | Remaining principal, late charges, and the interest of every instalment whose period, which begins the day after the previous due date, has started; the interest of later periods is rebated, including at month-ends where due dates fall on the 28th, 30th or 31st | [Repayments.cs](src/Sendera.Lms.Domain/Repayments.cs) |
| Write-off | Head of credit only, at 180 days past due or more | [Approval.cs](src/Sendera.Lms.Domain/Approval.cs) |

Branch-scoped roles (loan officers, collections and customer service) see their own branch; credit, finance and the administrator see all five. Every change is written to `lms.audit_log` with the user, client address and detail, and sign-ins, lockouts and refused actions are also logged as JSON security events (`lms.auth.*`, `lms.authz.denied`) for the SOC to collect later.

## Running it

```
cd lab/applications/loan-system
python scripts/new-env.py --scale small
docker compose up -d --build --wait
docker compose run --rm loader
docker compose run --rm tests
docker compose run --rm browser
```

The loader writes each user's password to `staff-credentials.csv` and the labelled fraud loans to `fraud-labels.csv` in the `lms-secrets` volume, so scenarios can sign in as anyone. The application is published on `https://localhost:8443`; trust `ca.crt` from the `pki` volume to verify it. SQL Server, the bureau and the application are not published to the host. The browser report is kept in the `browser-out` volume. SQL Server needs about 2 GB of memory. To stop and wipe everything: `docker compose down -v`.

## Loaded data

| Item | `small` | `standard` |
|---|---|---|
| Staff accounts from the [workforce dataset](../../population/README.md): 95 loan officers, 24 credit assessors, the head of credit, 20 collections officers, 12 finance, 13 customer service, 2 IT administrators; the 5 leavers disabled | 167 | 167 |
| Borrowers across Kuching, Sibu, Miri, Bintulu and Sri Aman and the towns each branch serves, named from the Sarawak mix of the shared [name pools](../../population/names.yaml) | 1,446 | 9,046 |
| Loans over three years: active, settled, written off, declined, and a live pipeline of drafts, submitted, assessed and approved applications | about 1,600 | about 10,000 |

Repayment behaviour is drawn per borrower: most pay on time, some are often late, a few fall into chronic arrears, default or settle early. Across the seeds the generator test checks, between 4% and 11% of outstanding principal is more than 30 days past due. Every historical decision follows the approval rules above, about a fifth of applications are declined on bureau score or affordability, the repayments reconcile to each schedule, and each disbursement batch carries the bulk payment file Finance uploaded. Work done in the last fortnight was done by staff still employed, and collections at Bintulu and Sri Aman, which have no collections officers, are worked by the branch's loan officers. One loan officer at Bintulu ran a ring of seven fictitious borrowers on fast-track loans, paid out to two shared accounts held by someone else, each loan paying its first instalment and then nothing; the loans are labelled in `fraud-labels.csv` for program 21 and are not marked in the database. MyKad numbers, phone numbers and bank accounts are synthetic.

## Seeded conditions

These weaknesses are built in on purpose and mapped to the [scenario catalogue](../../scenario-catalogue.md). Each has a test that fails if the weakness disappears by accident.

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-55 | [BorrowerStore.SearchAsync](src/Sendera.Lms.Web/Data/BorrowerStore.cs) | The borrower search, kept from LoanDesk 5 so staff can find a MyKad typed with or without dashes, builds its `LIKE` clauses by concatenating the search text; every other query is parameterised. A signed-in user can read any table with a `UNION`, including every user's password hash, escape the branch filter, and run stacked statements with the application login's insert and update rights | [end-to-end](e2e/test_seeded_conditions.py) |
| SC-94 | [ApprovalPolicy](src/Sendera.Lms.Domain/Approval.cs), [borrower edit](src/Sendera.Lms.Web/Pages/Borrowers/Edit.cshtml.cs), [disbursement](src/Sendera.Lms.Web/Data/DisbursementStore.cs) | The fast-track route, configured so rural branches can lend the same day, never checks that the approver is not the officer who captured the loan; the officer can change the payout account after approval, and Finance's batch pays whatever account is on the borrower at that moment, with no comparison to the account approved and no call-back. One person can create a borrower, approve a RM 5,000 loan and send it to their own account | [end-to-end](e2e/test_seeded_conditions.py), [unit](tests/Sendera.Lms.Tests/ApprovalTests.cs), [loaded data](e2e/test_loaded_data.py) |
| SC-95 | [borrower](src/Sendera.Lms.Web/Pages/Borrowers/Details.cshtml.cs) and [loan](src/Sendera.Lms.Web/Pages/Loans/Details.cshtml.cs) pages, [export](src/Sendera.Lms.Web/Pages/Reports/Export.cshtml.cs) | Branch scoping is applied to the list pages and to every change, but not to reading a record by number or to the export's `branch` parameter: any signed-in user, a Miri customer service officer included, can open a Kuching borrower with full MyKad and bank details, or download another branch's whole loan book | [end-to-end](e2e/test_seeded_conditions.py) |
| SC-96 | [repayment posting](src/Sendera.Lms.Web/Pages/Loans/Details.cshtml.cs) | A repayment may be dated anywhere between disbursement and today, earlier than repayments already posted, and the settlement is valued as of that date. A finance user can settle a loan in arrears as of a date months back, rebating interest for months the borrower has already had the money, and keep the difference the borrower actually paid | [end-to-end](e2e/test_seeded_conditions.py) |

The conditions chain: SC-55 yields every user's password hash and lets any account write to the database, SC-95 lets any account harvest identity and bank data across branches, and SC-94 and SC-96 turn one compromised or dishonest officer or finance account into paid-out loans and missing repayments. SC-58, the vendor's RDP access to LMS01 with a shared password, is a property of the server and is seeded by the Zone B build, as are the domain conditions around it (SC-07, SC-22 to SC-28, and SC-56 if the [sealed draw](../../seeding/README.md) selects it).

## What is correct on purpose

Outside the seeded conditions, each of these is held by the tests named:

| Area | Implementation | Proven by |
|---|---|---|
| Transport | HTTPS with HSTS at the gateway and HTTPS to the bureau, TLS 1.2 or 1.3 only, with certificates from the per-build CA; SQL Server forces encryption, the application connects with TDS 8 strict encryption and pins the server certificate, and the loader and tests verify it against the CA | [security tests](e2e/test_security.py) |
| Keys | The CA's private key is never written; each service volume holds only its own key; the application's data protection keys are encrypted with its own certificate | [workflow](../../../.github/workflows/loan-system.yml) |
| Containers | Non-root users, all capabilities dropped, no privilege escalation, read-only file systems where the service allows it | [workflow](../../../.github/workflows/loan-system.yml) |
| Passwords | ASP.NET Core Identity v3 hashes (PBKDF2-HMAC-SHA512, 210,000 iterations, upgraded at sign-in if weaker); at least 12 characters, not containing the username, not on a short list of common and Sendera-themed passwords | [security tests](e2e/test_security.py), [unit tests](tests/Sendera.Lms.Tests/WebTextTests.cs) |
| Sign-in | One message for every failure, with unknown accounts taking as long to refuse as wrong passwords; lockout for 15 minutes after five failures, counted afresh once a lock expires; 120 sign-in attempts a minute per address; an unknown username is recorded only as an HMAC-SHA256 fingerprint keyed with a per-build secret, so a password typed into the username field is neither logged in clear nor recoverable from the logs by hashing a wordlist | [security tests](e2e/test_security.py), [rate limit](e2e/test_rate_limit.py), [workflow](../../../.github/workflows/loan-system.yml) |
| Sessions | `__Host-` cookies that are Secure, HttpOnly and SameSite=Strict; a security stamp checked on every request, rotated at sign-out, password reset and disabling, so a copied cookie stops working at once; a 10-hour absolute lifetime counted from sign-in and not extended by activity; a reset password must be changed before anything else | [security tests](e2e/test_security.py), [unit tests](tests/Sendera.Lms.Tests/WebTextTests.cs) |
| Requests | Anti-forgery tokens on every form; a Content Security Policy of `default-src 'none'` with no script at all; output encoding by Razor; framing denied; `no-store` caching | [security tests](e2e/test_security.py), [browser tests](browser/tests/lms.spec.ts) |
| Access | Roles per department, branch checks on every change, separation of duties on standard and large loans, refusals logged | [lending tests](e2e/test_lending.py), [workflow](../../../.github/workflows/loan-system.yml) |
| Data | Parameterised queries outside SC-55, lengths and control characters checked on input, a database constraint on the rate caps, payment references accepted once per channel, an insert-only audit trail and no delete rights for the application login, masked MyKad in lists, exports and bank payment files that cannot carry a formula or break a record | [lending](e2e/test_lending.py), [security](e2e/test_security.py) and [unit](tests/Sendera.Lms.Tests/WebTextTests.cs) tests |
| Integration | The bureau call carries a bearer key and the borrower's consent reference, is refused without the key, and fails closed with the application left in draft | [security](e2e/test_security.py) and [lending](e2e/test_lending.py) tests, the latter run in CI with the bureau stopped |
| Supply chain | Packages and images pinned, with transitive NuGet pinning; NuGet audit fails the build on any known vulnerability, which here forced `Microsoft.Bcl.Cryptography` to 10.0.16 for the December 2026 advisories | [workflow](../../../.github/workflows/loan-system.yml) |

## Decisions

| Decision | Reason |
|---|---|
| ASP.NET Core and SQL Server rather than the Python and Go of OrvessaPay | A vendor loan system bought by a small Sarawak lender is typically a Microsoft-stack product on Windows Server, and the architecture already places LMS01 on Windows Server 2025 with an `HTTP/lms01.sendera.local` SPN; it also brings C# and SQL Server into the portfolio |
| Developer edition of SQL Server | Free for non-production use, which this is; the edition does not change any security behaviour shown |
| The application keeps its own user store | Vendor products of this kind ship with one; Kerberos sign-in against SDC01 gets its own plan once the application runs on LMS01, since it can only be tested against a domain |
| The gateway reaches the application over HTTP inside the stack | On LMS01 IIS and the application run on the same server; every connection that leaves a server is encrypted |
| The loader and tests use TDS 7.4 encryption, the application TDS 8 strict | The Python driver does not support TDS 8; both encrypt and verify the server certificate |
| Signing out ends all of a user's sessions | Rotating the security stamp is how the application revokes sessions server-side; branch staff use one workstation at a time |
| Early settlement charges interest for months already started | Paying a loan off on a due date or a few days before must not trigger a rebate of a month that has begun, nor charge one that has not |
| Sign-in rate limit counts only attempts, at 120 a minute per address | Branch staff share one address behind the branch router, so the limit sits well above a morning sign-in rush; it slows password spraying from one address, and per-account lockout stops guessing against a single account |

## Tests

| Layer | What runs |
|---|---|
| Domain and web (xUnit v3, 99 tests) | Flat interest and the published effective-rate example, schedules, month-end due dates, statutory caps, product limits, arrears buckets, daily late-charge accrual across partial and backdated payments, allocation order, early settlement and rebates, approval routes and separation of duties including SC-94 and the head of credit's route, debt service ratio, MyKad parsing, birthplace codes and masking, CSV and bank-file neutralisation, account-holder names, keyed username fingerprints, free-text line breaks, the absolute session lifetime and password rules, and every case of the [shared fixture](fixtures/loan-cases.json) |
| Tools (pytest, 28 tests) | The same shared fixture, so the generator's loan maths agrees with the domain to the sen; Identity v3 hash layout; deterministic bureau reports; staff mapping; a consistent book whose stored rates and instalments match a recomputation; every historical approval following policy; recent work by current staff in the right branch; arrears by principal across five seeds; the labelled fraud ring; balanced bulk payment files |
| End to end (pytest, 62 tests) | The stack built with Compose and loaded, then driven over HTTPS: a standard loan from application to settlement, large loans needing the head of credit, a weak bureau report refused on fast-track, branch scoping of lists and of every cross-branch change, role boundaries, validation of borrowers and loans, the database rate cap, duplicate payment references, collections promises, write-off rules, headers and cookies, anti-forgery on every form, identical and equally slow sign-in failures, lockout duration and reset, disabled leavers, revocation at sign-out, reset and disabling, forced password change, hash upgrades, output encoding, masked lists, export neutralisation, the audit trail and delete and DDL rights of the application login, refused unencrypted and wrongly verified database connections, TLS versions at the gateway and bureau, the bureau key, the loaded data, and the four seeded conditions; seeded from `TEST_SEED`, printed in the report header |
| Browser (Playwright) | A loan officer onboards a borrower and submits an application through the UI with no console or CSP errors, Finance's disbursement queue and batch files, a collections worklist, sign-out, and the sign-in page on a phone |
| Workflow | All of the above, plus non-root and capability checks on every long-running container, the discarded CA key, encrypted data protection keys, and the application log carrying sign-in, lockout and refusal events and none of the 167 staff passwords, in [loan-system.yml](../../../.github/workflows/loan-system.yml) |
