import argparse
import base64
import os
import secrets
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / ".env"

SECRETS = [
    "POSTGRES_PASSWORD",
    "KEYCLOAK_DB_PASSWORD",
    "IDENTITY_DB_PASSWORD",
    "WALLET_DB_PASSWORD",
    "LEDGER_DB_PASSWORD",
    "PROMOTIONS_DB_PASSWORD",
    "MERCHANT_DB_PASSWORD",
    "KYC_DB_PASSWORD",
    "NOTIFICATIONS_DB_PASSWORD",
    "KC_ADMIN_PASSWORD",
    "IDENTITY_CLIENT_SECRET",
    "TELCO_API_KEY",
    "TELCO_LOOKUP_KEY",
    "NOTIFY_TOKEN_IDENTITY",
    "NOTIFY_TOKEN_WALLET",
    "LEDGER_TOKEN_WALLET",
    "LEDGER_TOKEN_PROMOTIONS",
    "LEDGER_TOKEN_MERCHANT",
    "PROMOTIONS_TOKEN_WALLET",
    "MERCHANT_TOKEN_WALLET",
    "MERCHANT_TOKEN_PORTAL",
    "KYC_TOKEN_COMPLIANCE",
    "MERCHANT_WEB_DB_PASSWORD",
    "BACK_OFFICE_DB_PASSWORD",
    "MERCHANT_DASHBOARD_CLIENT_SECRET",
    "BACK_OFFICE_CLIENT_SECRET",
    "MERCHANT_DASHBOARD_SESSION_SECRET",
    "BACK_OFFICE_SESSION_SECRET",
    "MERCHANT_TOKEN_DASHBOARD",
    "WALLET_TOKEN_OFFICE",
    "LEDGER_TOKEN_OFFICE",
    "KYC_TOKEN_OFFICE",
    "IDENTITY_TOKEN_OFFICE",
    "SUPPORT_DB_PASSWORD",
    "ASSISTANT_DB_PASSWORD",
    "LEDGER_TOKEN_SUPPORT",
    "WALLET_TOKEN_ASSISTANT",
    "SUPPORT_TOKEN_ASSISTANT",
    "MERCHANT_TOKEN_SUPPORT",
]


def values(scale):
    return {name: secrets.token_urlsafe(24) for name in SECRETS} | {
        "TOKEN_ENCRYPTION_KEY": base64.b64encode(secrets.token_bytes(32)).decode(),
        "LOADER_SEED": str(secrets.randbelow(2**31 - 1) + 1),
        "DATA_SCALE": scale,
    }


def main():
    parser = argparse.ArgumentParser(description="Generate the per-build secrets for the local OrvessaPay stack")
    parser.add_argument("--force", action="store_true", help="replace an existing .env, which also needs fresh volumes")
    parser.add_argument("--scale", choices=["small", "standard"], default="small")
    args = parser.parse_args()
    if TARGET.exists() and not args.force:
        print(f"{TARGET} already exists; keep it, or run with --force after 'docker compose down -v'")
        return 1
    TARGET.write_text("".join(f"{name}={value}\n" for name, value in values(args.scale).items()))
    os.chmod(TARGET, 0o600)
    print(f"wrote {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
