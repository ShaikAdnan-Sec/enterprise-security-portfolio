import hashlib
import hmac
import json
import re

SCHEME = "orvessa-variant-selection-1"
SEED_PATTERN = re.compile(r"[0-9a-f]{64}")
POOL_FIELDS = ("id", "zones", "type", "ref", "condition", "safety")


def check_seed(seed):
    if not isinstance(seed, str) or not SEED_PATTERN.fullmatch(seed):
        raise ValueError("The seed must be 64 lowercase hexadecimal characters")
    return seed


def seed_hash(seed):
    return hashlib.sha256(check_seed(seed).encode("ascii")).hexdigest()


def variant_pool(scenarios):
    pool = [{field: s.get(field) for field in POOL_FIELDS} for s in scenarios if s["mode"] == "variant"]
    return sorted(pool, key=lambda s: s["id"])


def pool_hash(pool):
    canonical = json.dumps(pool, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def is_selected(seed, condition_id):
    message = f"{SCHEME}:{condition_id}".encode("ascii")
    digest = hmac.new(bytes.fromhex(check_seed(seed)), message, hashlib.sha256).digest()
    return digest[0] < 128


def select(seed, condition_ids):
    return [condition_id for condition_id in sorted(condition_ids) if is_selected(seed, condition_id)]
