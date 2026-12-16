import argparse
import base64
import datetime as dt
import hashlib
import hmac
import os
import secrets
import string
import sys
import urllib.parse
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / ".env"
ACCOUNT = "storvessaeuropestl"
BANK_ACCOUNT = "stbankeuropestl"
SAS_VERSION = "2024-11-04"
SAS_YEARS = 5


def sql_password(length: int = 28) -> str:
    alphabet = string.ascii_letters + string.digits + "-_.~"
    while True:
        value = "".join(secrets.choice(alphabet) for _ in range(length))
        if all(any(c in group for c in value) for group in (string.ascii_lowercase, string.ascii_uppercase, string.digits, "-_.~")):
            return value


def account_sas(key: str, now: dt.datetime) -> str:
    start = (now - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    expiry = now.replace(year=now.year + SAS_YEARS, day=min(now.day, 28)).strftime("%Y-%m-%dT%H:%M:%SZ")
    fields = {"sp": "rwdlac", "ss": "b", "srt": "sco", "st": start, "se": expiry, "spr": "https", "sv": SAS_VERSION}
    text = "\n".join([ACCOUNT, fields["sp"], fields["ss"], fields["srt"], start, expiry, "", "https", SAS_VERSION, "", ""])
    signature = base64.b64encode(hmac.new(base64.b64decode(key), text.encode(), hashlib.sha256).digest()).decode()
    return urllib.parse.urlencode(fields | {"sig": signature})


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the per-build secrets for the local settlement stack")
    parser.add_argument("--force", action="store_true", help="replace an existing .env, which also needs fresh volumes")
    parser.add_argument("--scale", choices=["small", "standard"], default="small")
    args = parser.parse_args()
    if TARGET.exists() and not args.force:
        print(f"{TARGET} already exists; keep it, or run with --force after 'docker compose down -v'")
        return 1
    key, bank_key = (base64.b64encode(secrets.token_bytes(64)).decode() for _ in range(2))
    endpoint = f"https://azurite:10000/{ACCOUNT}"
    lines = [
        f"MSSQL_SA_PASSWORD={sql_password()}",
        f"SETTLEMENT_OWNER_PASSWORD={sql_password()}",
        f"SETTLEMENT_APP_PASSWORD={sql_password()}",
        f"OIDC_CLIENT_SECRET={secrets.token_urlsafe(32)}",
        f"KEYCLOAK_ADMIN_PASSWORD={secrets.token_urlsafe(24)}",
        f"AZURITE_ACCOUNTS={ACCOUNT}:{key};{BANK_ACCOUNT}:{bank_key}",
        f"STORAGE_CONNECTION='DefaultEndpointsProtocol=https;AccountName={ACCOUNT};AccountKey={key};BlobEndpoint={endpoint};'",
        f"BANK_STORAGE_CONNECTION='DefaultEndpointsProtocol=https;AccountName={BANK_ACCOUNT};AccountKey={bank_key};BlobEndpoint=https://azurite:10000/{BANK_ACCOUNT};'",
        f"STORAGE_SAS_URL='{endpoint}?{account_sas(key, dt.datetime.now(dt.UTC))}'",
        f"DATA_SEED={secrets.randbelow(2**31 - 1) + 1}",
        f"DATA_SCALE={args.scale}",
    ]
    TARGET.write_text("\n".join(lines) + "\n")
    os.chmod(TARGET, 0o600)
    print(f"wrote {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
