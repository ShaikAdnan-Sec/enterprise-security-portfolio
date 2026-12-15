import argparse
import os
import secrets
import string
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / ".env"


def sql_password(length: int = 28) -> str:
    alphabet = string.ascii_letters + string.digits + "-_.~"
    while True:
        value = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.islower() for c in value) and any(c.isupper() for c in value) and any(c.isdigit() for c in value) and any(c in "-_.~" for c in value):
            return value


def main():
    parser = argparse.ArgumentParser(description="Generate the per-build secrets for the local Sendera loan system stack")
    parser.add_argument("--force", action="store_true", help="replace an existing .env, which also needs fresh volumes")
    parser.add_argument("--scale", choices=["small", "standard"], default="small")
    args = parser.parse_args()
    if TARGET.exists() and not args.force:
        print(f"{TARGET} already exists; keep it, or run with --force after 'docker compose down -v'")
        return 1
    lines = [
        f"MSSQL_SA_PASSWORD={sql_password()}",
        f"LMS_OWNER_PASSWORD={sql_password()}",
        f"LMS_APP_PASSWORD={sql_password()}",
        f"BUREAU_API_KEY={secrets.token_urlsafe(32)}",
        f"BUREAU_SEED={secrets.token_hex(16)}",
        f"LMS_LOG_KEY={secrets.token_urlsafe(32)}",
        f"LOADER_SEED={secrets.randbelow(2**31 - 1) + 1}",
        f"DATA_SCALE={args.scale}",
    ]
    TARGET.write_text("\n".join(lines) + "\n")
    os.chmod(TARGET, 0o600)
    print(f"wrote {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
