import random

import pytest

from helpers import Session, StaffMember, load_staff


def pytest_configure(config):
    config.addinivalue_line("markers", "ratelimit: exhausts the sign-in rate limit for the caller's address, so it runs last on its own")
    config.addinivalue_line("markers", "bureaudown: runs while the credit bureau is stopped")


@pytest.fixture(scope="session")
def staff() -> list[StaffMember]:
    return load_staff()


@pytest.fixture(scope="session")
def pick(staff):
    used: set[str] = set()

    def choose(role: str, branch: str | None = None, active: bool = True, fresh: bool = True) -> StaffMember:
        pool = [s for s in staff if s.role == role and s.active == active and (branch is None or s.branch == branch)
                and not (fresh and s.username in used)]
        assert pool, f"no {'active' if active else 'inactive'} {role} left at {branch or 'any branch'}"
        member = pool[0]
        used.add(member.username)
        return member

    return choose


@pytest.fixture
def rng() -> random.Random:
    return random.Random()


@pytest.fixture
def signed_in():
    sessions: list[Session] = []

    def open_as(member: StaffMember) -> Session:
        s = Session()
        response = s.login(member)
        assert response.status_code == 302, f"sign-in failed for {member.username}"
        sessions.append(s)
        return s

    yield open_as
    for s in sessions:
        s.close()
