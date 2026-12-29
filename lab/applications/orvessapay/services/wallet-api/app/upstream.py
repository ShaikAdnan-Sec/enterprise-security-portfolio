import httpx
from fastapi import HTTPException


class Upstream:
    def __init__(self, name, url, token, client=None, headers=None):
        self.name = name
        self.url = url.rstrip("/")
        self.headers = headers or {"Authorization": f"Bearer {token}"}
        self.http = client or httpx.Client(timeout=10)

    def request(self, method, path, **kwargs):
        try:
            response = self.http.request(method, f"{self.url}{path}", headers=self.headers, **kwargs)
        except httpx.HTTPError:
            raise HTTPException(status_code=503, detail=f"{self.name} unavailable")
        if response.status_code >= 500:
            raise HTTPException(status_code=503, detail=f"{self.name} unavailable")
        return response

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)
