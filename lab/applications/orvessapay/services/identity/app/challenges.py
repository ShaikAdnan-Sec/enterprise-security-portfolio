import base64
import hashlib
import hmac
import json
import os
import secrets
import uuid

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

OTP_TTL_SECONDS = 300
MAX_ATTEMPTS = 5


class ChallengeError(Exception):
    pass


class Sealer:
    def __init__(self, key_b64):
        key = base64.b64decode(key_b64)
        if len(key) != 32:
            raise ValueError("TOKEN_ENCRYPTION_KEY must be 32 bytes, base64 encoded")
        self.aead = AESGCM(key)

    def seal(self, value, context):
        nonce = os.urandom(12)
        return nonce + self.aead.encrypt(nonce, json.dumps(value).encode(), context.encode())

    def open(self, blob, context):
        return json.loads(self.aead.decrypt(blob[:12], blob[12:], context.encode()))


def new_code():
    return f"{secrets.randbelow(1_000_000):06d}"


def code_hash(challenge_id, code):
    return hashlib.sha256(f"{challenge_id}:{code}".encode()).hexdigest()


class Challenges:
    def __init__(self, pool, sealer):
        self.pool = pool
        self.sealer = sealer

    def create(self, purpose, user, device_id, ip, tokens=None):
        challenge_id = uuid.uuid4()
        code = new_code()
        sealed = self.sealer.seal(tokens, str(challenge_id)) if tokens is not None else None
        with self.pool.connection() as conn:
            conn.execute(
                """INSERT INTO otp_challenges
                   (challenge_id, purpose, username, customer_id, user_id, code_hash, device_id, ip, sealed_tokens, expires_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now() + make_interval(secs => %s))""",
                (challenge_id, purpose, user["username"], user["customer_id"], user["user_id"],
                 code_hash(challenge_id, code), device_id, ip, sealed, OTP_TTL_SECONDS),
            )
        return str(challenge_id), code

    def verify(self, challenge_id, purpose, code):
        try:
            parsed = uuid.UUID(challenge_id)
        except ValueError:
            raise ChallengeError("invalid or expired code")
        accepted = False
        with self.pool.connection() as conn, conn.transaction():
            row = conn.execute(
                """SELECT username, customer_id, user_id, code_hash, attempts, device_id, sealed_tokens,
                          consumed_at IS NOT NULL, expires_at < now()
                   FROM otp_challenges WHERE challenge_id = %s AND purpose = %s FOR UPDATE""",
                (parsed, purpose),
            ).fetchone()
            if row is not None:
                username, customer_id, user_id, stored, attempts, device_id, sealed, consumed, expired = row
                if not (consumed or expired or attempts >= MAX_ATTEMPTS):
                    if hmac.compare_digest(stored, code_hash(parsed, code)):
                        conn.execute("UPDATE otp_challenges SET consumed_at = now(), sealed_tokens = NULL WHERE challenge_id = %s", (parsed,))
                        accepted = True
                    else:
                        conn.execute("UPDATE otp_challenges SET attempts = attempts + 1 WHERE challenge_id = %s", (parsed,))
        if not accepted:
            raise ChallengeError("invalid or expired code")
        tokens = self.sealer.open(bytes(sealed), str(parsed)) if sealed is not None else None
        return {"username": username, "customer_id": customer_id, "user_id": user_id, "device_id": device_id}, tokens
