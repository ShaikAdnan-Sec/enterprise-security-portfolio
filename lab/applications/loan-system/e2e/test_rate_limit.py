import pytest

from helpers import Session


@pytest.mark.ratelimit
def test_sign_in_attempts_are_rate_limited_per_address():
    s = Session()
    token = s.token("/Login")
    statuses = [s.http.post("/Login", data={"Username": f"probe{i}", "Password": "x" * 12, "__RequestVerificationToken": token}).status_code
                for i in range(140)]
    assert 429 in statuses
    assert s.get("/Login").status_code == 200
