import os
import random
from datetime import datetime
from pathlib import Path

import psycopg
import pytest

from cardsim import crypto
from cardsim.terminal import Terminal, TerminalKeys, load_cards, load_terminals

SECRETS = Path(os.environ.get("SECRETS_DIR", "/secrets"))
HOST = os.environ.get("SWITCH_HOST", "switch")
PORT = int(os.environ.get("SWITCH_PORT", "8000"))


def pytest_configure(config):
    config.addinivalue_line("markers", "standin: runs while the card network is stopped")


@pytest.fixture(scope="session")
def fleet() -> list[TerminalKeys]:
    return load_terminals(SECRETS / "terminals.csv")


@pytest.fixture(scope="session")
def inactive_terminals() -> list[TerminalKeys]:
    return load_terminals(SECRETS / "inactive-terminals.csv")


@pytest.fixture(scope="session")
def cards():
    return load_cards(SECRETS / "cards.csv")


@pytest.fixture(scope="session")
def usable_cards(cards):
    today = datetime.now().strftime("%y%m")
    pool = [c for c in cards if c.status == "active" and c.expiry > today and c.balance_sen > 500_000]
    random.Random(4).shuffle(pool)
    return iter(pool)


@pytest.fixture
def card(usable_cards):
    return next(usable_cards)


@pytest.fixture
def terminal(fleet):
    with Terminal(HOST, PORT, random.choice(fleet)) as term:
        yield term


@pytest.fixture(scope="session")
def switch_db():
    with psycopg.connect(os.environ["SWITCH_DATABASE_URL"], autocommit=True) as conn:
        yield conn


@pytest.fixture(scope="session")
def network_db():
    with psycopg.connect(os.environ["NETWORK_DATABASE_URL"], autocommit=True) as conn:
        yield conn


def tranlog(conn, terminal_id: str, stan: str) -> dict:
    cur = conn.execute(
        "SELECT * FROM tranlog WHERE terminal_id = %s AND stan = %s ORDER BY id DESC LIMIT 1", (terminal_id, stan)
    )
    row = cur.fetchone()
    return dict(zip([c.name for c in cur.description], row)) if row else {}


def stranger_keys(terminal_id: str, merchant_id: str) -> TerminalKeys:
    return TerminalKeys(terminal_id, merchant_id, crypto.random_key(), crypto.random_key())
