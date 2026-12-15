# Sendera Loan Management System

!!! abstract "What this demonstrates"
    - **Skills:** ASP.NET Core 10 (C#) server-rendered application engineering, SQL Server 2025 schema and permission design, cookie authentication with lockout, session revocation and forced password change, role- and branch-based authorisation, flat-rate loan mathematics with effective-rate disclosure, arrears ageing and early-settlement rebates, TLS everywhere including a pinned SQL Server certificate, deliberate-vulnerability engineering with regression tests, synthetic financial data generation, Playwright browser testing
    - **Standards:** Moneylenders Act 1951 interest caps (18% unsecured, 12% secured), OWASP Top 10:2025 A01 and A05, OWASP ASVS 5.0 sessions and access control, NIST SP 800-63B password rules, CIS Controls v8.1 safeguards 3.10, 6.2 and 8.2, MITRE ATT&CK T1190 and T1657
    - **Evidence:** [web application](src/Sendera.Lms.Web/), [loan domain](src/Sendera.Lms.Domain/), [schema](src/Sendera.Lms.Web/Database/Migrations/001_schema.sql), [compose file](compose.yaml), [loader](tools/lms_tools/loader.py), [end-to-end tests](e2e/), [seeded-condition tests](e2e/test_seeded_conditions.py), [browser tests](browser/tests/lms.spec.ts)

This is LMS01, the loan system of Sendera Microlend, the Kuching micro-lender Orvessa acquired in August 2026 ([company profile](../../../company/company-profile.md)). Sendera bought it from a local vendor as Lupar LoanDesk 7.4, a fictional product, and its 167 users run every micro-loan through it: loan officers at five branches capture borrowers and applications, credit assessment decides, finance pays out and posts repayments, collections chases arrears. It is the system Orvessa's assessment finds first in Zone B, because it holds the borrowers' MyKad numbers, bank accounts and the money. The catalogued weaknesses are built in on purpose and held in place by tests.

## Components

| Component | Built with | Plays the part of | Responsibility |
|---|---|---|---|
| [lms](src/Sendera.Lms.Web/) | ASP.NET Core 10.0 Razor Pages, Dapper, Microsoft.Data.SqlClient 8 | The vendor application on LMS01 | Sign-in, borrowers, applications, credit decisions, disbursement batches, repayments, collections, write-off, reports and export, user administration, audit trail |
| [domain](src/Sendera.Lms.Domain/) | C# class library | The vendor's loan engine | Products and statutory caps, flat-rate schedules, effective rate, arrears and late charges, payment allocation, early settlement, approval routing, MyKad validation |
| SQL Server 2025 CU11 | Developer edition on Linux | The LMS01 database | `lms` schema; TLS forced with a per-build certificate |
| [migrate](src/Sendera.Lms.Web/Infrastructure/Migrator.cs) | The application image, run once | The vendor's installer | Creates the database and its two logins, applies migrations, grants the application login its rights |
| [bureau](tools/lms_tools/bureau.py) | Python | A credit reporting agency | Returns a credit report for a MyKad to an authenticated caller with a consent reference |
| [gateway](gateway/Caddyfile) | Caddy 2 | The IIS front end | HTTPS on `lms.sendera.local:8443` with an internal CA, HSTS, forwarding the client address |
| [tls-init](tools/lms_tools/pki.py) | Python | IT issuing the database certificate | RSA-3072 server certificate for SQL Server and the `mssql.conf` that forces encryption |
| [loader](tools/lms_tools/loader.py) | Python | The migration from LoanDesk 5 | Sendera staff from the workforce dataset and three years of synthetic loan history |

Every long-running container runs as a non-root user. The application connects to SQL Server as `lms_app`, which can select, insert and update in the `lms` schema but cannot delete, alter the schema, or change or delete the audit trail; the migrator uses `sa` only to create the database and logins, and the loader uses `lms_owner`. Secrets are generated per build into a git-ignored `.env`.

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
| Approval routes | Fast-track at the branch for unsecured loans up to RM 5,000 with a bureau score of at least 600; a credit assessor other than the one who assessed it up to RM 20,000; the head of credit above that | [Approval.cs](src/Sendera.Lms.Domain/Approval.cs) |
| Borrowers | Valid MyKad, 18 or older, at most 70 at maturity, one record per MyKad | [MyKad.cs](src/Sendera.Lms.Domain/MyKad.cs) |
| Arrears | Days past due from the oldest unpaid instalment; buckets of 1–30, 31–60, 61–90, 91–180 and over 180 days; late charge of 8% a year on the overdue instalment, accrued daily | [Repayments.cs](src/Sendera.Lms.Domain/Repayments.cs) |
| Allocation | Late charge, then interest, then principal, oldest instalment first | [Repayments.cs](src/Sendera.Lms.Domain/Repayments.cs) |
| Early settlement | Remaining principal, overdue interest, late charges and the interest of the current instalment; later interest is rebated | [Repayments.cs](src/Sendera.Lms.Domain/Repayments.cs) |
| Write-off | Head of credit only, at 180 days past due or more | [Approval.cs](src/Sendera.Lms.Domain/Approval.cs) |

Branch-scoped roles (loan officers, collections and customer service) see their own branch; credit, finance and the administrator see all five. Every change is written to `lms.audit_log` with the user, client address and detail, and sign-in, lockout and denied actions are also logged as JSON security events for the SOC to collect later.

## Running it

```
cd lab/applications/loan-system
python scripts/new-env.py --scale small
docker compose up -d --build --wait
docker compose run --rm loader
docker compose run --rm tests
docker compose run --rm browser
```

The loader writes each user's password to `staff-credentials.csv` and the labelled fraud loans to `fraud-labels.csv` in the `lms-secrets` volume, so scenarios can sign in as anyone. The application is published on `https://localhost:8443`; the certificate comes from Caddy's internal CA in the `caddy-data` volume (`caddy/pki/authorities/local/root.crt`). SQL Server and the application are not published to the host. SQL Server needs about 2 GB of memory. To stop and wipe everything: `docker compose down -v`.

## Loaded data

| Item | `small` | `standard` |
|---|---|---|
| Staff accounts from the [workforce dataset](../../population/README.md): 95 loan officers, 24 credit assessors, the head of credit, 20 collections officers, 12 finance, 13 customer service, 2 IT administrators; the 5 leavers disabled | 167 | 167 |
| Borrowers across Kuching, Sibu, Miri, Bintulu and Sri Aman and the towns each branch serves, named from the Sarawak mix of the shared [name pools](../../population/names.yaml) | 1,446 | 9,046 |
| Loans over three years: active, settled, written off, rejected, and a live pipeline of drafts, submitted, assessed and approved applications | about 1,600 | about 10,000 |

Repayment behaviour is drawn per borrower: most pay on time, some are often late, a few fall into chronic arrears, default or settle early, which gives a portfolio at risk over 30 days of 4–8%, the range the generator test holds. Every historical decision follows the approval rules above, the repayments reconcile to each schedule, and each disbursement batch carries the bulk payment file Finance uploaded. One loan officer at Bintulu ran a ring of seven fictitious borrowers on fast-track loans, paid out to two shared accounts held by someone else, each loan paying its first instalment and then nothing; the loans are labelled in `fraud-labels.csv` for program 21 and are not marked in the database. MyKad numbers, phone numbers and bank accounts are synthetic.

## Seeded conditions

These weaknesses are built in on purpose and mapped to the [scenario catalogue](../../scenario-catalogue.md). Each has a test that fails if the weakness disappears by accident.

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-55 | [BorrowerStore.SearchAsync](src/Sendera.Lms.Web/Data/BorrowerStore.cs) | The borrower search, kept from LoanDesk 5 so staff can find a MyKad typed with or without dashes, builds its `LIKE` clauses by concatenating the search text; every other query is parameterised. A signed-in user can read any table with a `UNION`, including every user's password hash, and escape the branch filter | [end-to-end](e2e/test_seeded_conditions.py) |
| SC-94 | [ApprovalPolicy](src/Sendera.Lms.Domain/Approval.cs), [borrower edit](src/Sendera.Lms.Web/Pages/Borrowers/Edit.cshtml.cs), [disbursement](src/Sendera.Lms.Web/Data/DisbursementStore.cs) | The fast-track route, configured so rural branches can lend the same day, never checks that the approver is not the officer who captured the loan; the officer can change the payout account after approval, and Finance's batch pays whatever account is on the borrower at that moment, with no comparison to the account approved and no call-back. One person can create a borrower, approve a RM 5,000 loan and send it to their own account | [end-to-end](e2e/test_seeded_conditions.py), [unit](tests/Sendera.Lms.Tests/ApprovalTests.cs), [loaded data](e2e/test_loaded_data.py) |
| SC-95 | [borrower](src/Sendera.Lms.Web/Pages/Borrowers/Details.cshtml.cs) and [loan](src/Sendera.Lms.Web/Pages/Loans/Details.cshtml.cs) pages, [export](src/Sendera.Lms.Web/Pages/Reports/Export.cshtml.cs) | Branch scoping is applied to the list pages and to every change, but not to reading a record by number or to the export's `branch` parameter: any signed-in user, a Miri customer service officer included, can open a Kuching borrower with full MyKad and bank details, or download another branch's whole loan book | [end-to-end](e2e/test_seeded_conditions.py) |

The conditions chain: SC-55 yields every user's password hash, SC-95 lets any account harvest identity and bank data across branches, and SC-94 turns one compromised or dishonest officer account into paid-out loans. SC-58, the vendor's RDP access to LMS01 with a shared password, is a property of the server and is seeded by the Zone B build, as are the domain conditions around it (SC-07, SC-22 to SC-28, SC-56).

## What is correct on purpose

Outside the seeded conditions the system follows current practice:

| Area | Implementation | Proven by |
|---|---|---|
| Transport | HTTPS only with HSTS; SQL Server forces TLS 1.2 and the application pins its certificate with `ServerCertificate`, so there is no `TrustServerCertificate` | [security tests](e2e/test_security.py) |
| Passwords | ASP.NET Core Identity v3 hashes (PBKDF2-HMAC-SHA512, 210,000 iterations, rehashed on sign-in if weaker); at least 12 characters, not containing the username, not on a common-password list | [security tests](e2e/test_security.py), [tools tests](tools/tests/test_model.py) |
| Sign-in | One message for every failure; a dummy hash is checked for unknown or disabled accounts; lockout for 15 minutes after five failures; 120 sign-in attempts a minute per address | [security tests](e2e/test_security.py), [rate limit](e2e/test_rate_limit.py) |
| Sessions | `__Host-` cookies that are Secure, HttpOnly and SameSite=Strict, and a security stamp checked on every request, so disabling an account or resetting its password ends its sessions at once; a reset password must be changed before anything else | [security tests](e2e/test_security.py) |
| Requests | Anti-forgery tokens on every form; a Content Security Policy of `default-src 'none'` with no script at all; output encoding by Razor; framing denied; `no-store` caching | [security tests](e2e/test_security.py), [browser tests](browser/tests/lms.spec.ts) |
| Access | Roles per department, branch checks on every change, separation of duties on standard and large loans | [lending tests](e2e/test_lending.py) |
| Data | Parameterised queries outside SC-55, a database constraint on the rate caps, insert-only audit trail for the application login, masked MyKad in lists, CSV export protected against formula injection | [lending](e2e/test_lending.py) and [security](e2e/test_security.py) tests |
| Integration | The bureau call carries a bearer key and the borrower's consent reference, and fails closed with the application left in draft | [lending tests](e2e/test_lending.py), run in CI with the bureau stopped |
| Supply chain | Packages pinned centrally with transitive pinning; NuGet audit fails the build on any known vulnerability, which here forced `Microsoft.Bcl.Cryptography` to 10.0.16 for the December 2026 advisories | [workflow](../../../.github/workflows/loan-system.yml) |

## Decisions

| Decision | Reason |
|---|---|
| ASP.NET Core and SQL Server rather than the Python and Go of OrvessaPay | A vendor loan system bought by a small Sarawak lender is typically a Microsoft-stack product on Windows Server, and the architecture already places LMS01 on Windows Server 2025 with an `HTTP/lms01.sendera.local` SPN; it also brings C# and SQL Server into the portfolio |
| Developer edition of SQL Server | Free for non-production use, which this is; the edition does not change any security behaviour shown |
| The application keeps its own user store | Vendor products of this kind ship with one; Kerberos sign-in against SDC01 is added when the application moves onto LMS01 in the Zone B build |
| Early settlement charges the current instalment's interest | Paying the last instalment a few days early must not trigger a rebate; interest is earned to the next due date, and only later instalments are rebated |
| Sign-in rate limit counts only attempts, at 120 a minute per address | Branch staff share one address behind the branch router, so the limit is set well above a morning sign-in rush; it slows password spraying from one address, and per-account lockout stops guessing against a single account |

## Tests

| Layer | What runs |
|---|---|
| Domain (xUnit v3, 57 tests) | Flat interest and the published effective-rate example, schedules that add up exactly, month-end due dates, statutory caps, product limits, arrears buckets, late charges, allocation order, early settlement and rebates, approval routes and separation of duties including SC-94, debt service ratio, MyKad parsing and masking |
| Tools (pytest) | The Python loan maths agrees with the domain on the same reference values, Identity v3 hash layout, deterministic bureau reports, staff mapping, a consistent and realistic generated book, every historical approval following policy, the labelled fraud ring, balanced bulk payment files |
| End to end (pytest) | The stack built with Compose and loaded, then driven over HTTPS: a standard loan from application to settlement, large loans needing the head of credit, a weak bureau report refused on fast-track, branch scoping of lists and changes, role boundaries, validation of borrowers and loans, the database rate cap, collections promises, write-off rules, headers and cookies, anti-forgery, identical sign-in failures, lockout and unlock, disabled leavers, session revocation, forced password change, output encoding, the audit trail and DDL rights of the application login, refused unencrypted database connections, TLS versions, the loaded data, and the three seeded conditions |
| Browser (Playwright) | A loan officer onboards a borrower and submits an application through the UI with no console or CSP errors, Finance's disbursement queue and batch files, a collections worklist, sign-out, and the sign-in page on a phone |
| Workflow | All of the above, plus every long-running container running as non-root and the application log carrying security events and no passwords, in [loan-system.yml](../../../.github/workflows/loan-system.yml) |
