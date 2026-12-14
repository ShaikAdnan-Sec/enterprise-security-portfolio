import asyncio
import os
import secrets
from contextlib import asynccontextmanager

import psycopg
import pytest
from psycopg.rows import dict_row

from cardsim import crypto, hsm
from cardsim.network import Network

URL = os.environ.get("TEST_POSTGRES_URL")
LMK = crypto.with_odd_parity(bytes.fromhex("0123456789ABCDEFFEDCBA9876543210"))
ZPK, PVK = crypto.random_key(), crypto.random_key()
ACCOUNT_PAN = "4761730012345671"

pytestmark = pytest.mark.skipif(URL is None, reason="TEST_POSTGRES_URL not set")


@pytest.fixture(scope="module")
def database():
    name = f"network_test_{secrets.token_hex(4)}"
    with psycopg.connect(URL, autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {name}")
    yield URL.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(URL, autocommit=True) as admin:
        admin.execute(f"DROP DATABASE {name} WITH (FORCE)")


def add_card(conn, pan, pin="482913", status="active", expiry="3012", balance=50000):
    conn.execute(
        """INSERT INTO cards (pan, issuer_id, cardholder_name, expiry, service_code, pin_offset, status, balance_sen)
           VALUES (%s, 'PLG', 'Test Cardholder', %s, '201', %s, %s, %s)
           ON CONFLICT (pan) DO UPDATE SET pin_tries = 0, balance_sen = EXCLUDED.balance_sen""",
        (pan, expiry, crypto.ibm_offset(PVK, crypto.account_number(pan), pin), status, balance),
    )


@asynccontextmanager
async def running(database):
    module = hsm.SecurityModule(LMK)
    hsm_task = asyncio.create_task(hsm.serve(module, "127.0.0.1", 15999))
    await asyncio.sleep(0.2)
    network = Network(database, hsm.AsyncHsmClient("127.0.0.1", 15999))
    await network.migrate()
    with psycopg.connect(database, autocommit=True) as conn:
        conn.execute("TRUNCATE authorisations, cards, issuers, network_keys")
        conn.execute("INSERT INTO network_keys VALUES ('ZPK', %s, %s)", (crypto.wrap(LMK, "ZPK", ZPK), crypto.check_value(ZPK)))
        conn.execute(
            "INSERT INTO issuers (issuer_id, name, scheme, bin_prefix, pvk_cryptogram, pvk_check_value) VALUES ('PLG', 'Bank Pelangi Berhad', 'Visa', '47617300', %s, %s)",
            (crypto.wrap(LMK, "PVK", PVK), crypto.check_value(PVK)),
        )
        add_card(conn, ACCOUNT_PAN)
        add_card(conn, "4761730000000018", status="blocked")
        add_card(conn, "4761730000000026", expiry="2001")
    async with await psycopg.AsyncConnection.connect(database, autocommit=True, row_factory=dict_row) as conn:
        try:
            yield network, conn
        finally:
            hsm_task.cancel()


def request(pan=ACCOUNT_PAN, amount=1000, pin="482913", stan="000001", expiry="3012"):
    doc = {
        "t": "0200", "2": pan, "3": "000000", "4": f"{amount:012d}", "7": "1213101010", "11": stan,
        "12": "101010", "13": "1213", "14": expiry, "22": "051", "32": "458001", "37": "634710000001",
        "41": "70000001", "42": "OFGMY0000100000", "49": "458",
    }
    if pin:
        doc["52"] = crypto.encrypt(ZPK, crypto.pin_block(pin, pan)).hex().upper()
    return doc


def scenario(database, steps):
    async def run():
        async with running(database) as (network, conn):
            return await steps(network, conn)
    return asyncio.run(run())


def test_echo(database):
    async def steps(network, conn):
        return await network.handle(conn, {"t": "0800", "7": "1213101010", "11": "000001", "70": "301"})
    assert scenario(database, steps) == {"t": "0810", "7": "1213101010", "11": "000001", "70": "301", "39": "00"}


def test_approves_debits_and_reverses(database):
    async def steps(network, conn):
        approved = await network.handle(conn, request(amount=12000))
        after = (await (await conn.execute("SELECT balance_sen FROM cards WHERE pan = %s", (ACCOUNT_PAN,))).fetchone())["balance_sen"]
        reversal = {
            "t": "0400", "2": ACCOUNT_PAN, "3": "000000", "4": "000000012000", "7": "1213101011", "11": "000002",
            "32": "458001", "37": "634710000002", "41": "70000001", "42": "OFGMY0000100000", "49": "458",
            "90": "0200" + "000001" + "1213101010" + "458001".rjust(11, "0") + "0" * 11,
        }
        reversed_ = await network.handle(conn, reversal)
        restored = (await (await conn.execute("SELECT balance_sen FROM cards WHERE pan = %s", (ACCOUNT_PAN,))).fetchone())["balance_sen"]
        return approved, after, reversed_, restored
    approved, after, reversed_, restored = scenario(database, steps)
    assert approved["39"] == "00" and len(approved["38"]) == 6 and "52" not in approved
    assert after == 38000
    assert reversed_["t"] == "0410" and reversed_["39"] == "00"
    assert restored == 50000


def test_declines(database):
    async def steps(network, conn):
        return [
            (await network.handle(conn, request(pan="4761730099999990")))["39"],
            (await network.handle(conn, request(pan="4761730000000018")))["39"],
            (await network.handle(conn, request(pan="4761730000000026", expiry="2001")))["39"],
            (await network.handle(conn, request(amount=60000)))["39"],
            (await network.handle(conn, request(amount=30000, pin=None)))["39"],
            (await network.handle(conn, request(pin="111111")))["39"],
            (await network.handle(conn, request(pin="111111")))["39"],
            (await network.handle(conn, request(pin="111111")))["39"],
            (await network.handle(conn, request()))["39"],
        ]
    assert scenario(database, steps) == ["14", "62", "54", "51", "55", "55", "55", "75", "75"]
