# OrvessaPay Platform

!!! abstract "What this demonstrates"
    - **Skills:** microservice backend engineering in Python and Go, OAuth2/OIDC with Keycloak, double-entry ledger design, idempotent payment APIs, container orchestration, deliberate-vulnerability engineering with regression tests
    - **Standards:** OWASP API Security Top 10 (BOLA, unrestricted resource consumption), OWASP ASVS 5.0, PCI DSS 4.0.1 tokenisation and card-data isolation, MITRE ATT&CK T1190, T1110.004, T1451
    - **Evidence:** [services](services/), [compose file](compose.yaml), [end-to-end tests](tests/test_platform.py), [Keycloak realm](keycloak/orvessapay-realm.json), [loader](loader/load.py)

OrvessaPay is Zone C of the lab: the cloud-native digital wallet described in the [IT environment](../../../company/it-environment.md). This is its backend, built as the real thing a security team would defend — an API gateway, OIDC authentication, seven services each owning its own database, and a double-entry ledger — with the catalogued weaknesses built in on purpose and held in place by tests.

## Services

| Service | Language | Owns | Responsibility |
|---|---|---|---|
| [identity](services/identity/) | Python / FastAPI | `identity` database, Keycloak | Password login with an SMS one-time passcode, token refresh, SMS-only account recovery, device registration |
| [wallet-api](services/wallet-api/) | Python / FastAPI | `wallet` database | The mobile app's public API: profile, balance, transaction history, transfers, top-ups, withdrawals, promotions, merchant payments |
| [kyc](services/kyc/) | Python / FastAPI | `kyc` database, object storage | Identity-document upload, retrieval, staff review and compliance export |
| [notifications](services/notifications/) | Python / FastAPI | `notifications` database | SMS and push messages through the network simulator; also runs as a queue-driven Lambda handler |
| [ledger](services/go/) | Go | `ledger` database | Double-entry money ledger, idempotency, per-KYC-level limits, reconciliation |
| [promotions](services/go/) | Go | `promotions` database | Top-up cashback campaigns with budgets and per-customer monthly limits |
| [merchant-api](services/go/) | Go | `merchant` database | Merchant API keys, payment requests, refunds, HMAC-signed webhooks |

Supporting containers: an [API gateway](gateway/Caddyfile) (Caddy) that exposes only customer-facing routes, [Keycloak](keycloak/) 26.8 as the OIDC provider, PostgreSQL 18, an S3-compatible object store, and a [mobile network simulator](telco-sim/) that delivers one-time passcodes and models SIM swaps for the account-takeover scenario.

## How requests flow

The gateway publishes the customer API on `:8080` and the merchant API on `:8081`. Nothing else is reachable from outside the network. The mobile app authenticates against `identity`, which drives Keycloak and returns Keycloak-signed access tokens; every other customer request carries that token and is verified against Keycloak's public keys at the service. Services never trust each other's network position: internal calls (wallet-api to ledger, promotions to ledger, wallet-api to merchant-api) carry per-caller service tokens, and the ledger only accepts the transaction types each caller is allowed to post. Money only ever moves through the ledger, in balanced debit-and-credit pairs, so the sum of every wallet's entries always equals its balance.

## Running it

```
cd lab/applications/orvessapay
python scripts/new-env.py --scale small
docker compose up -d --build --wait
docker compose run --rm loader
```

`new-env.py` writes a `.env` of fresh random secrets for this build; it is git-ignored and never committed. The loader generates the synthetic population and loads it into the running services. `--scale standard` loads the full 50,000 customers; `small` loads 2,000 for a quick start. Afterwards the customer API answers on `http://localhost:8080` and the merchant API on `http://localhost:8081`.

Generated customer logins are written to a `lab-secrets` volume (`customer-credentials.csv`, `merchant-api-keys.csv`) so scenarios can act as real customers and merchants. The loader also writes `breach-corpus.txt`: a password list in which a small share of customers' real passwords appear, for the credential-stuffing scenario.

To stop and wipe everything, including the databases: `docker compose down -v`.

## Loaded data

The loader reuses the [customer and transaction generator](../../customers/) and replays its 90-day history into the ledger as opening balances followed by every money movement, so balances, limits and histories are consistent on day one. Keycloak is populated with one user per customer. Every wallet's entries reconcile to its balance before the loader reports success.

## Seeded conditions

These weaknesses are built in on purpose and mapped to the [scenario catalogue](../../scenario-catalogue.md). Each has a test that fails if the weakness disappears by accident, so a later fix is a deliberate change, not a silent regression.

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-34 | wallet-api | `GET /v1/transactions/{id}` returns any customer's transaction (broken object-level authorisation) | [wallet-api test](services/wallet-api/tests/test_wallet_api.py), [end-to-end](tests/test_seeded_conditions.py) |
| SC-35 | identity, gateway | No credential-stuffing or rate-limit protection on login; repeated failures never lock the account | [end-to-end](tests/test_seeded_conditions.py) |
| SC-62 | every service image | Containers run as root on Debian 12 base images, which carry critical vulnerabilities; the Go services also ship the full build toolchain | [CI check](../../../.github/workflows/orvessapay.yml) that every running service is root on Debian 12; the vulnerabilities themselves are measured by image scanning in programs 08 and 11 |
| SC-66 | promotions | Cashback can be claimed more than once for one top-up through a race condition | [promotions race test](services/go/internal/promotions/promotions_test.go), [end-to-end](tests/test_seeded_conditions.py) |
| SC-67 | identity, telco-sim | Account recovery by SMS one-time passcode alone, with no device binding, so a SIM swap takes the account over | [identity test](services/identity/tests/test_identity.py), [end-to-end](tests/test_seeded_conditions.py) |
| SC-84 | gateway | No bot or rate-limit controls on public endpoints | [end-to-end test](tests/test_seeded_conditions.py) |

The remaining Zone C conditions (leaked repository secrets, the IAM and Kubernetes paths, pipeline and supply-chain weaknesses, mobile and AI conditions) are seeded by the infrastructure, pipeline and client work in later phases, not by this backend.

## What is correct on purpose

Outside the seeded conditions the backend follows current practice, so the only weaknesses in the code are the catalogued ones: OIDC tokens are verified by signature, issuer and audience on every request; service-to-service calls are authenticated and least-privilege; card numbers never reach these services (only the tokenised reference does); money moves only through balanced ledger entries with idempotency keys; merchant webhooks are HMAC-signed and their URLs are checked against private and link-local address ranges; one-time-passcode codes are stored only as hashes and the tokens held mid-login are encrypted; and secrets are generated per build and never committed.

## Tests

| Layer | What runs |
|---|---|
| Per service | Unit and database-backed tests for each service, run against PostgreSQL 18 in [CI](../../../.github/workflows/orvessapay.yml) |
| End to end | The whole platform is built and started with Compose, loaded, and exercised through the gateway: login with a real SMS code, transfers, cashback, a merchant payment with a verified signed webhook and refund, KYC upload and isolation, and proof that internal routes are not published and that the seeded conditions are present |
