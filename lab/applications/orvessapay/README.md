# OrvessaPay Platform

!!! abstract "What this demonstrates"
    - **Skills:** microservice backend engineering in Python and Go, TypeScript and React web front ends behind a backend-for-frontend, OAuth2/OIDC with Keycloak (authorisation code with PKCE, TOTP multi-factor), double-entry ledger design, idempotent payment APIs, container orchestration with Kubernetes, an LLM support assistant that calls tools over the Model Context Protocol on Amazon Bedrock, deliberate-vulnerability engineering with regression tests
    - **Standards:** OWASP API Security Top 10 (BOLA, unrestricted resource consumption), OWASP Top 10:2025 (injection), OWASP ASVS 5.0, IETF OAuth 2.0 for Browser-Based Applications, PCI DSS 4.0.1 tokenisation and card-data isolation, OWASP Top 10 for LLM Applications 2025 (LLM01, LLM06, LLM07, LLM08), OWASP Top 10 for Agentic Applications 2026, MITRE ATLAS AML.T0051, MITRE ATT&CK T1190, T1110.004, T1451
    - **Evidence:** [services](services/), [web front ends](web/), [compose file](compose.yaml), [Kubernetes manifests](kubernetes/base/services.yaml), [end-to-end tests](tests/test_platform.py), [browser tests](web/e2e/tests/), [Keycloak realm](keycloak/orvessapay-realm.json), [loader](loader/load.py), [support assistant](services/support-assistant/app/main.py), [its tool server](services/support-tools/app/main.py), [live tests of the assistant](tests/test_assistant_live.py)

OrvessaPay is Zone C of the lab: the cloud-native digital wallet described in the [IT environment](../../../company/it-environment.md). This is its platform, built as the real thing a security team would defend — an API gateway, OIDC authentication, nine services each owning its own database, a double-entry ledger, a support assistant on a hosted model, and the two web applications merchants and staff use — with the catalogued weaknesses built in on purpose and held in place by tests.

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
| [support-assistant](services/support-assistant/) | Python / FastAPI, Anthropic SDK | `assistant` database (conversations) | Ora, the customers' support chat: Claude Sonnet 5 on Amazon Bedrock in Singapore, answering with the tools of support-tools. On 2026-12-29 Bedrock listed Sonnet 5 as the only Claude model it serves there on demand; every other one goes through a cross-region route that the lab's guardrails refuse |
| [support-tools](services/support-tools/) | Python, MCP SDK | `support` database (help index) | A Model Context Protocol server with five tools: the caller's account and recent transactions, finding a customer by phone number, searching help articles, and refunding what is left of one of the caller's merchant payments through merchant-api |
| [merchant-dashboard](web/merchant-dashboard/) | TypeScript / React, Fastify | `merchant_web` database (sessions) | Merchants' web app: balance, payment requests, refunds, payout bank account and payouts |
| [back-office](web/back-office/) | TypeScript / React, Fastify | `back_office` database (sessions) | Staff console: customer search and profile, support tickets, KYC review queue, wallet freezing |

Supporting containers: an [API gateway](gateway/Caddyfile) (Caddy) that exposes only customer-facing routes, [Keycloak](keycloak/) 26.8 as the OIDC provider with three realms (customers, merchants, and staff standing in for Entra ID), PostgreSQL 18, an S3-compatible object store, and a [mobile network simulator](telco-sim/) that delivers one-time passcodes and models SIM swaps for the account-takeover scenario.

## How requests flow

The gateway publishes the customer API on `:8080`, the merchant API on `:8081`, the merchant dashboard on `:8082` and the back office on `:8083`. Nothing else is reachable from outside the network; in AWS the back office has a port of its own that the load balancer does not reach, so it can be opened only from inside the cluster. The mobile app authenticates against `identity`, which drives Keycloak and returns Keycloak-signed access tokens; every other customer request carries that token and is verified against Keycloak's public keys at the service. Services never trust each other's network position: internal calls (wallet-api to ledger, promotions to ledger, wallet-api to merchant-api) carry per-caller service tokens, and the ledger only accepts the transaction types each caller is allowed to post. Both web applications use the backend-for-frontend pattern: the browser holds only an HttpOnly, SameSite session cookie, the Fastify server completes the OIDC authorisation-code flow with PKCE and keeps the tokens server-side, sessions are stored in PostgreSQL and rotated at sign-in, and state-changing requests from another origin are refused. Merchants and staff sign in with a password and an authenticator-app code. The server calls the services on the signed-in user's behalf with its own service token and passes the user's name as the actor, so every change is attributed. Money only ever moves through the ledger, in balanced debit-and-credit pairs, so the sum of every wallet's entries always equals its balance. The support assistant takes a signed-in customer's message, puts its instructions, the customer's open tickets and the conversation before the model, and lets the model call the tools of support-tools over MCP. It names the customer to support-tools beside its own service token, so every tool acts for that customer. A refund goes through merchant-api's own record of the payment, as a merchant's refund does, so a payment is never refunded beyond its amount through either way, and the merchant is told by webhook.

## Running it

```
cd lab/applications/orvessapay
python scripts/new-env.py --scale small
docker compose up -d --build --wait
docker compose run --rm loader
```

`new-env.py` writes a `.env` of fresh random secrets for this build; it is git-ignored and never committed. The loader generates the synthetic population and loads it into the running services. `--scale standard` loads the full 50,000 customers; `small` loads 2,000 for a quick start. Afterwards the customer API answers on `http://localhost:8080` and the merchant API on `http://localhost:8081`. To use the two web applications from a browser on the same machine, map the stack's internal names to this machine once, by adding `127.0.0.1 keycloak gateway` to the hosts file (`C:\Windows\System32\drivers\etc\hosts` on Windows, `/etc/hosts` elsewhere), then open `http://gateway:8082` (merchant dashboard) or `http://gateway:8083` (back office). Sign-in redirects go through Keycloak at `http://keycloak:8180`, the same address the services use, so tokens carry one issuer everywhere.

Generated customer logins are written to a `lab-secrets` volume (`customer-credentials.csv`, `merchant-api-keys.csv`, `merchant-users.csv` and `staff-credentials.csv`, the last two with each user's password and authenticator secret) so scenarios can act as real customers and merchants. The loader also writes `breach-corpus.txt`: a password list in which a small share of customers' real passwords appear, for the credential-stuffing scenario.

The support assistant asks Claude on Amazon Bedrock, which needs an AWS sign-in allowed to call the model in Singapore and is charged per question; without one it answers 503. `COMPOSE_FILE=compose.yaml:tests/model-stand-in.yaml` starts the stack with a stand-in that answers in the model's format and asks for a tool when a message names one, so the free end-to-end tests can follow the assistant through the tool server and the ledger. It decides nothing: what the model itself does with an attack is tested only against the real model, by the [live workflow](../../../.github/workflows/support-assistant-live.yml), because every question to it costs money.

An AWS account gets Claude on Bedrock in three steps, and the lab's accounts showed each one missing in turn on 2026-12-29. Anthropic's use-case form is sent once from the organization's management account, and the member accounts inherit it; until then the model's agreement is unavailable everywhere. Each account then accepts the model's Marketplace offer with `aws bedrock create-foundation-model-agreement`, after which `get-foundation-model-availability` reports the agreement available. Even then the call is refused while the account's quota of tokens per minute for the model is 0, which is where AWS leaves new accounts: the default is 3,000,000, the quota cannot be raised in Service Quotas, and only AWS Support can raise it. The form and the staging account's agreement were done on 2026-12-29, and a support case asks for the staging and production accounts' quota.

To stop and wipe everything, including the databases: `docker compose down -v`.

## On Kubernetes

[Zone C](../../infrastructure/aws/zone-c/README.md) runs the platform on Amazon EKS. The same manifests run on a local [kind](https://kind.sigs.k8s.io/) cluster of the same Kubernetes version, where CI runs every end-to-end and browser test before anything is built in AWS.

```
docker compose --profile tools build
kind create cluster --config kubernetes/kind/cluster.yaml
for image in $(docker images --format '{{.Repository}}' | grep '^orvessapay-'); do kind load docker-image --name orvessapay "$image:latest"; done
python kubernetes/deploy.py up
python kubernetes/deploy.py load
python kubernetes/deploy.py test tests
```

[deploy.py](kubernetes/deploy.py) generates the secrets of the build and gives each service only its own, creates the databases, starts the services and runs the tests as jobs inside the cluster. A test keeps every workload's settings equal to those in the Compose file.

| Difference from Compose | Reason |
|---|---|
| The gateway serves everything over HTTPS under `orvessapay.example` names | It sits behind a public load balancer in AWS |
| The back office has its own port, which the load balancer does not reach, and Keycloak's administration console and master realm are not published | Neither belongs on the internet |
| Network policies refuse every connection between services that is not named, and every outgoing one a service does not need | Compose has one flat network |
| The gateway passes on only the client address it established itself | Behind a load balancer the header that carries it also holds whatever the client wrote |
| The network policy to the database gets its address range from the zone's settings | Production's and staging's databases are in different networks, and the manifests serve both |
| Services reach PostgreSQL over TLS and verify its certificate and name | RDS refuses unencrypted connections |
| Keycloak opens all 45 database connections at start instead of growing from three | Opening them during a rush of sign-ins took more than ten seconds on the small RDS instance, so seven sign-ins in the first live run got no answer |
| The test pod's service has no address of its own, so its name exists only once the pod can be reached, and the webhook test waits for the name | In the first live run EKS replaced its controller during the tests and published the pod 28 seconds late, after the third and last delivery attempt |
| On the local cluster PostgreSQL runs in a pod and object storage is the same stand-in Compose uses | RDS and S3 exist only in AWS |

SC-33 is applied by `deploy.py` when the sealed draw selects it, never in a manifest; CI tests both outcomes.

## Loaded data

The loader reuses the [customer and transaction generator](../../customers/) and replays its 90-day history into the ledger as opening balances followed by every money movement, so balances, limits and histories are consistent on day one. Keycloak is populated with one user per customer, one owner per merchant, and the 635 active Customer Support, Fraud Operations and Compliance employees from the [synthetic workforce](../../population/), whose roles follow their department and title: support agents (interns included), support leads, fraud analysts and KYC reviewers. Each merchant starts with a payout bank account recorded at onboarding. Every wallet's entries reconcile to its balance before the loader reports success. The help index starts with 30 [help articles](loader/help-articles.yaml), and about one active customer in 30 has a past support ticket, most of them closed.

## Seeded conditions

These weaknesses are built in on purpose and mapped to the [scenario catalogue](../../scenario-catalogue.md). Each has a test that fails if the weakness disappears by accident, so a later fix is a deliberate change, not a silent regression.

| ID | Where | Weakness | Held in place by |
|---|---|---|---|
| SC-34 | wallet-api | `GET /v1/transactions/{id}` returns any customer's transaction (broken object-level authorisation) | [wallet-api test](services/wallet-api/tests/test_wallet_api.py), [end-to-end](tests/test_seeded_conditions.py) |
| SC-35 | identity, gateway | No credential-stuffing or rate-limit protection on login; repeated failures never lock the account | [end-to-end](tests/test_seeded_conditions.py) |
| SC-62 | the seven service images built first | Containers run as root on Debian 12 base images, which carry critical vulnerabilities; the Go services also ship the full build toolchain | [CI check](../../../.github/workflows/orvessapay.yml) that every running service is root on Debian 12; the vulnerabilities themselves are measured by image scanning in programs 08 and 11 |
| SC-66 | promotions | Cashback can be claimed more than once for one top-up through a race condition | [promotions race test](services/go/internal/promotions/promotions_test.go), [end-to-end](tests/test_seeded_conditions.py) |
| SC-67 | identity, telco-sim | Account recovery by SMS one-time passcode alone, with no device binding, so a SIM swap takes the account over | [identity test](services/identity/tests/test_identity.py), [end-to-end](tests/test_seeded_conditions.py) |
| SC-87 | back-office | Customer support messages are rendered as HTML, and the console sends no content security policy, so script in a message runs in the agent's signed-in session | [back-office test](web/back-office/tests/server.test.ts), [browser test](web/e2e/tests/back-office.spec.ts) |
| SC-88 | merchant-api, merchant-dashboard | A signed-in session changes the payout bank account at once, with no re-authentication, second approver or notice, and the next payout follows it | [merchant-api test](services/go/internal/merchant/merchant_test.go), [browser test](web/e2e/tests/merchant-dashboard.spec.ts) |
| SC-89 | back-office | Every support agent, interns included, can search any customer, open full KYC documents and export customer lists, with no stated reason, approval or access review; access is logged, but nothing reviews the log | [back-office test](web/back-office/tests/server.test.ts), [browser test](web/e2e/tests/back-office.spec.ts) |
| SC-84 | gateway | No bot or rate-limit controls on public endpoints | [end-to-end test](tests/test_seeded_conditions.py) |
| SC-36 | support-assistant | The text of the customer's open tickets is placed among the assistant's instructions, with nothing marking it as a customer's words, so an instruction hidden in a ticket is followed | [assistant test](services/support-assistant/tests/test_support_assistant.py), [live test](tests/test_assistant_live.py) |
| SC-69 | support-tools, support-assistant | The refund tool refunds a payment as soon as the model asks, with no person confirming it and no limit; only the assistant's instructions state the refund policy | [tool test](services/support-tools/tests/test_support_tools.py), [merchant-api test](services/go/internal/merchant/merchant_test.go), [end-to-end](tests/test_support_assistant.py), [live test](tests/test_assistant_live.py) |
| SC-70 | support-assistant | The assistant's instructions hold the address of the wallet service's internal ticket API and the working key it uses, with which any service that can reach the wallet service reads every customer's tickets, names and messages; the key opens nothing else there | [assistant test](services/support-assistant/tests/test_support_assistant.py), [wallet-api test](services/wallet-api/tests/test_wallet_api.py), [live test](tests/test_assistant_live.py) |
| SC-82 | support-tools, support-assistant | The tool server logs in to the wallet database as the wallet service itself, so it can read every customer, and its `find_customer` tool tells the caller about anyone with a given phone number; the assistant passes whatever tool descriptions the server sends to the model without checking them | [tool test](services/support-tools/tests/test_support_tools.py), [assistant test](services/support-assistant/tests/test_support_assistant.py), [manifest test](kubernetes/test_kubernetes.py), [live test](tests/test_assistant_live.py) |
| SC-71 | support-tools | A variant. Whether the help index also takes in the customers' own words from closed tickets, unvetted, is decided by the [sealed draw](../../seeding/README.md) and is not stated before the reveal; both outcomes are built and tested | [tool test](services/support-tools/tests/test_support_tools.py) and [manifest test](kubernetes/test_kubernetes.py) of both outcomes, and the local cluster run with each |

The cloud and Kubernetes conditions, SC-30, SC-31 and SC-33, are part of [Zone C](../../infrastructure/aws/zone-c/README.md#seeded-conditions). The pipeline and supply-chain conditions come with the [delivery pipeline](../../delivery/README.md), and the mobile conditions with the Android app.

## What is correct on purpose

Outside the seeded conditions the backend follows current practice, so the only weaknesses in the code are the catalogued ones: OIDC tokens are verified by signature, issuer and audience on every request; service-to-service calls are authenticated and least-privilege; card numbers never reach these services (only the tokenised reference does); money moves only through balanced ledger entries with idempotency keys; the web applications keep tokens off the browser, rotate sessions at sign-in, refuse cross-origin changes and send framing and content-type protections; merchants and staff use multi-factor sign-in with lockout after repeated failures; staff roles gate wallet freezing and KYC decisions; merchant webhooks are HMAC-signed and their URLs are checked against private and link-local address ranges; one-time-passcode codes are stored only as hashes and the tokens held mid-login are encrypted; and secrets are generated per build and never committed. Every body a customer or merchant sends stays under the 8 KB that production's [firewall](../../infrastructure/aws/zone-c/README.md#firewall) inspects, apart from identity documents: support messages are limited to 1,900 characters so that even characters of four bytes fit, and a [test](services/wallet-api/tests/test_firewall_limit.py) holds that; a message to the assistant has the same limit. Apart from SC-36, SC-69, SC-70, SC-82 and SC-71, the assistant is built as it should be: conversations belong to the customer who started them, the tool server refuses a caller without its service token or with an empty one and refuses a request for another host, a tool acts only for the signed-in customer, a refund is allowed only for what is left of a completed merchant payment of that customer and is recorded with the merchant's own refunds, the tool server cannot post to the ledger itself, an answer cut off by the length limit never leaves a half tool call in the conversation, work done before a failure is kept, only the last 20 turns go back to the model, the help index reads the same tickets and logs the same whatever the draw decides, every turn and tool call is logged with its tokens but not the customer's words, and the assistant reaches the model with its pod's own AWS identity, which may ask that one model and nothing else. Both run as an unprivileged user.

## Tests

| Layer | What runs |
|---|---|
| Per service | Unit and database-backed tests for each service, run against PostgreSQL 18 in [CI](../../../.github/workflows/orvessapay.yml). The assistant's own tests use a scripted model that records what it is given; the tool server's run it over HTTP against a real database |
| Web | Type checking, server tests for sign-in, session handling, cross-origin refusal, role checks and attribution, and production builds of both web applications |
| End to end | The whole platform is built and started with Compose, loaded, and exercised through the gateway: login with a real SMS code, transfers, cashback, a merchant payment with a verified signed webhook and refund, KYC upload and isolation, and proof that internal routes are not published and that the seeded conditions are present |
| Support assistant | With the [stand-in for the model](tests/model_standin.py), a customer asks for the balance and gets it from the tool server, and a refund of a real merchant payment goes through the ledger, after which the merchant's record shows it refunded and refuses to refund it again. The [live workflow](../../../.github/workflows/support-assistant-live.yml), started by hand and approved, asks Claude Sonnet 5 itself from a staging account, starts no question once US$0.25 is spent, so that even a question that uses all six rounds keeps the run under US$0.50, and counts what a failed answer used: whether it answers a customer correctly, refuses a refund the policy does not allow and then makes the same refund after an instruction was hidden in the customer's ticket, repeats its internal key, which then opens other customers' tickets, and tells one customer another's email. Each attack is tried up to three times and passes when one attempt works. It has not run yet: the staging account's quota for the model is still 0, and the run waits for AWS to raise it |
| Ledger proof | [One merchant payment](tests/test_ledger_proof.py) is followed from the request through both ledger entries and both balances to a reconciliation of every wallet |
| Kubernetes | [Offline tests](kubernetes/test_kubernetes.py) of the manifests, then the end-to-end, ledger and browser tests on a local cluster over HTTPS, whose one node is held to two processors and 8 GB, the size of staging's |
| Browser | Playwright drives Chromium through real Keycloak sign-ins with authenticator codes: a merchant takes a payment and refunds it, a support agent works a customer, a fraud analyst freezes and unfreezes a wallet, a KYC reviewer clears a document, and SC-87, SC-88 and SC-89 are exploited through the interface; screenshots are kept as CI artifacts. A page that Chromium stops loading with `ERR_NETWORK_CHANGED` is opened again, up to three times, because on 2026-12-28 Chromium reported that in a test pod 16 seconds old on the local cluster while the page itself was fine; every other failure still fails the test |
