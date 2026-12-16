import pytest

from helpers import Person, Session, people


def pytest_configure(config):
    config.addinivalue_line("markers", "bankdown: runs while the bank is stopped")


@pytest.fixture(scope="session")
def staff() -> list[Person]:
    return people()


@pytest.fixture(scope="session")
def pick(staff):
    def choose(role: str, index: int = 0, active: bool = True) -> Person:
        return [p for p in staff if p.role == role and p.active == active][index]

    return choose


@pytest.fixture(scope="session")
def signed_in(pick):
    sessions: dict[tuple[str, int], Session] = {}

    def open_as(role: str, index: int = 0) -> Session:
        if (role, index) not in sessions:
            session = Session()
            page = session.sign_in(pick(role, index))
            assert page.status_code == 200 and "Overview" in page.text, f"{page.status_code} {page.url}"
            sessions[(role, index)] = session
        return sessions[(role, index)]

    yield open_as
    for session in sessions.values():
        session.http.close()
