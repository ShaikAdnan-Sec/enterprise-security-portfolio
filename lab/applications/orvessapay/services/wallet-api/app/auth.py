import jwt
from fastapi import Header, HTTPException


class TokenVerifier:
    def __init__(self, jwks_url, issuer, audience, jwks_client=None):
        self.jwks = jwks_client or jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=600)
        self.issuer = issuer
        self.audience = audience

    def verify(self, token):
        try:
            key = self.jwks.get_signing_key_from_jwt(token)
            claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=self.audience, issuer=self.issuer,
                                options={"require": ["exp", "iat", "sub"]})
        except jwt.PyJWTError:
            raise HTTPException(status_code=401, detail="invalid or expired token")
        if not claims.get("customer_id"):
            raise HTTPException(status_code=403, detail="token is not bound to a customer")
        return claims


def bearer(authorization: str = Header(default="")):
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="missing bearer token")
    return token
