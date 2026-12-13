import time
from types import SimpleNamespace

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa


ISSUER = "http://keycloak:8080/realms/orvessapay"
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJwks:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=PRIVATE_KEY.public_key())


def token(customer_id, audience="orvessapay-api", issuer=ISSUER, expires_in=300):
    now = int(time.time())
    return jwt.encode({"sub": f"kc-{customer_id}", "customer_id": customer_id, "aud": audience, "iss": issuer,
                       "iat": now, "exp": now + expires_in}, PRIVATE_KEY, algorithm="RS256")
