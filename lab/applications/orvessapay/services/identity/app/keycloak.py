import time

import httpx
import jwt


class InvalidCredentials(Exception):
    pass


class PasswordRejected(Exception):
    pass


class KeycloakError(RuntimeError):
    pass


class Keycloak:
    def __init__(self, base_url, realm, client_id, client_secret, client=None):
        self.base = base_url.rstrip("/")
        self.realm = realm
        self.client_id = client_id
        self.client_secret = client_secret
        self.http = client or httpx.Client(timeout=10)
        self._admin_token = None
        self._admin_expiry = 0

    @property
    def token_url(self):
        return f"{self.base}/realms/{self.realm}/protocol/openid-connect/token"

    def _call(self, method, url, **options):
        try:
            return self.http.request(method, url, **options)
        except httpx.HTTPError as problem:
            raise KeycloakError(f"no answer: {type(problem).__name__}") from problem

    def _token(self, data):
        response = self._call("POST", self.token_url, data={"client_id": self.client_id, "client_secret": self.client_secret, **data})
        if response.status_code in (400, 401) and response.json().get("error") in ("invalid_grant", "unauthorized_client"):
            raise InvalidCredentials()
        if response.status_code != 200:
            raise KeycloakError(f"token endpoint returned {response.status_code}")
        return response.json()

    def password_grant(self, username, password):
        return self._token({"grant_type": "password", "username": username, "password": password, "scope": "openid"})

    def refresh(self, refresh_token):
        return self._token({"grant_type": "refresh_token", "refresh_token": refresh_token})

    def logout(self, refresh_token):
        self._call(
            "POST", f"{self.base}/realms/{self.realm}/protocol/openid-connect/logout",
            data={"client_id": self.client_id, "client_secret": self.client_secret, "refresh_token": refresh_token},
        )

    def admin_headers(self):
        if self._admin_token is None or time.time() > self._admin_expiry - 30:
            token = self._token({"grant_type": "client_credentials", "scope": "kc-admin-api"})
            self._admin_token = token["access_token"]
            self._admin_expiry = time.time() + token.get("expires_in", 60)
        return {"Authorization": f"Bearer {self._admin_token}"}

    def find_user(self, username):
        response = self._call(
            "GET", f"{self.base}/admin/realms/{self.realm}/users",
            params={"username": username, "exact": "true", "briefRepresentation": "false"},
            headers=self.admin_headers(),
        )
        if response.status_code != 200:
            raise KeycloakError(f"user search returned {response.status_code}")
        users = response.json()
        if not users or not users[0].get("enabled", True):
            return None
        user = users[0]
        customer_id = (user.get("attributes") or {}).get("customer_id", [None])[0]
        return {"user_id": user["id"], "username": user["username"], "customer_id": customer_id}

    def reset_password(self, user_id, password):
        response = self._call(
            "PUT", f"{self.base}/admin/realms/{self.realm}/users/{user_id}/reset-password",
            json={"type": "password", "value": password, "temporary": False},
            headers=self.admin_headers(),
        )
        if response.status_code == 400:
            raise PasswordRejected(response.json().get("error_description") or response.json().get("error", "rejected"))
        if response.status_code != 204:
            raise KeycloakError(f"password reset returned {response.status_code}")


def claims(access_token):
    return jwt.decode(access_token, options={"verify_signature": False})
