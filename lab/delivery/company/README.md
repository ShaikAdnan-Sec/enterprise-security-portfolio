# OrvessaPay

The services and web applications of the OrvessaPay wallet.

| Folder | Contents |
|---|---|
| `services/` | Identity, wallet, KYC and notification services in Python; ledger, promotions and merchant services in Go |
| `web/` | Merchant dashboard and back office |
| `gateway/` | Routes of the public API |
| `ci/` | What the workflows run |

## Changes

Open a pull request. The tests run on every pull request, and a preview image is built for each changed service. The preview workflow uses `pull_request_target`, because the registry login is not available to pull requests from forks and our contractors work from forks.

A merge to `main` deploys the changed services to staging. Production is deployed by the platform team.

## Running a service

Copy `config/staging.env.example` to `.env` and ask the platform team for the values.
