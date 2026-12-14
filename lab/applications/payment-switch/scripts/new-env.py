import argparse
import os
import secrets
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / ".env"


def odd_parity_key(length: int = 16) -> str:
    key = bytearray(secrets.token_bytes(length))
    for i, b in enumerate(key):
        b &= 0xFE
        key[i] = b | (bin(b).count("1") % 2 == 0)
    return key.hex().upper()


def main():
    parser = argparse.ArgumentParser(description="Generate the per-build secrets for the local payment switch stack")
    parser.add_argument("--force", action="store_true", help="replace an existing .env, which also needs fresh volumes")
    parser.add_argument("--scale", choices=["small", "standard"], default="small")
    args = parser.parse_args()
    if TARGET.exists() and not args.force:
        print(f"{TARGET} already exists; keep it, or run with --force after 'docker compose down -v'")
        return 1
    lines = [
        f"POSTGRES_PASSWORD={secrets.token_urlsafe(24)}",
        f"SWITCH_DB_PASSWORD={secrets.token_urlsafe(24)}",
        f"NETWORK_DB_PASSWORD={secrets.token_urlsafe(24)}",
        f"HSM_LMK={odd_parity_key()}",
        f"PAN_TOKEN_KEY={secrets.token_hex(32)}",
        f"LOADER_SEED={secrets.randbelow(2**31 - 1) + 1}",
        f"DATA_SCALE={args.scale}",
    ]
    TARGET.write_text("\n".join(lines) + "\n")
    os.chmod(TARGET, 0o600)
    print(f"wrote {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
