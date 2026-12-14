import asyncio
import json
import os
import secrets
import struct
import sys
from datetime import datetime, timezone
from importlib import resources

import psycopg
from psycopg.rows import dict_row

from . import iso
from .hsm import AsyncHsmClient

NO_PIN_LIMIT_SEN = 25000
PIN_TRY_LIMIT = 3
PIN_CHECK_LENGTH = 6
ECHO_FIELDS = ("2", "3", "4", "7", "11", "12", "13", "32", "37", "41", "42", "49")
REVERSAL_ECHO_FIELDS = ("2", "3", "4", "7", "11", "32", "37", "41", "42", "49", "90")


def log(event: dict):
    event = {"timestamp": datetime.now(timezone.utc).isoformat(), "service": "network", **event}
    print(json.dumps(event), flush=True)


def masked(pan: str | None) -> str | None:
    return pan[:6] + "*" * (len(pan) - 10) + pan[-4:] if pan and len(pan) > 10 else pan


def current_yymm() -> str:
    return datetime.now(timezone.utc).strftime("%y%m")


class Network:
    def __init__(self, dsn: str, hsm: AsyncHsmClient):
        self.dsn = dsn
        self.hsm = hsm

    async def migrate(self):
        schema = resources.files("cardsim").joinpath("sql/network.sql").read_text()
        async with await psycopg.AsyncConnection.connect(self.dsn, autocommit=True) as conn:
            await conn.execute(schema)

    async def handle(self, conn: psycopg.AsyncConnection, req: dict) -> dict:
        mti = req.get("t")
        if mti == "0800":
            resp = {k: req[k] for k in ("7", "11", "70") if k in req}
            return {"t": "0810", **resp, "39": "00"}
        if mti == "0200":
            return await self.authorise(conn, req)
        if mti in ("0400", "0420"):
            return await self.reverse(conn, req)
        return {"t": iso.response_mti(mti) if mti and mti[2].isdigit() else "0810", "39": "12"}

    async def authorise(self, conn: psycopg.AsyncConnection, req: dict) -> dict:
        resp = {"t": "0210", **{k: req[k] for k in ECHO_FIELDS if k in req}}
        code, auth = await self.decide(conn, req)
        resp["39"] = code
        if auth:
            resp["38"] = auth
        return resp

    async def decide(self, conn: psycopg.AsyncConnection, req: dict):
        missing = [f for f in ("2", "3", "4", "7", "11", "32", "37", "41", "42", "49") if f not in req]
        if missing:
            return "30", None
        if req["3"] != "000000" or req["49"] != "458":
            return await self.record(conn, req, "12", None)
        amount = int(req["4"])
        if amount <= 0:
            return await self.record(conn, req, "13", None)
        async with conn.transaction():
            cur = await conn.execute(
                "SELECT c.*, i.pvk_cryptogram, i.decimalisation_table FROM cards c JOIN issuers i USING (issuer_id) WHERE pan = %s FOR UPDATE",
                (req["2"],),
            )
            card = await cur.fetchone()
            if card is None:
                return await self.record(conn, req, "14", None)
            status_codes = {"blocked": "62", "lost": "41", "stolen": "43"}
            if card["status"] in status_codes:
                return await self.record(conn, req, status_codes[card["status"]], None)
            if card["expiry"] < current_yymm() or req.get("14", card["expiry"]) != card["expiry"]:
                return await self.record(conn, req, "54", None)
            if "52" in req:
                if card["pin_tries"] >= PIN_TRY_LIMIT:
                    return await self.record(conn, req, "75", None)
                result = await self.verify_pin(conn, card, req)
                if result is None:
                    return await self.record(conn, req, "96", None)
                if not result:
                    tries = card["pin_tries"] + 1
                    await conn.execute("UPDATE cards SET pin_tries = %s WHERE pan = %s", (tries, card["pan"]))
                    return await self.record(conn, req, "75" if tries >= PIN_TRY_LIMIT else "55", None)
                if card["pin_tries"]:
                    await conn.execute("UPDATE cards SET pin_tries = 0 WHERE pan = %s", (card["pan"],))
            elif amount > NO_PIN_LIMIT_SEN:
                return await self.record(conn, req, "55", None)
            if card["balance_sen"] < amount:
                return await self.record(conn, req, "51", None)
            await conn.execute(
                "UPDATE cards SET balance_sen = balance_sen - %s WHERE pan = %s", (amount, card["pan"])
            )
            auth = f"{secrets.randbelow(10**6):06d}"
            return await self.record(conn, req, "00", auth)

    async def verify_pin(self, conn: psycopg.AsyncConnection, card: dict, req: dict):
        cur = await conn.execute("SELECT cryptogram FROM network_keys WHERE name = 'ZPK'")
        row = await cur.fetchone()
        if row is None:
            return None
        account = card["pan"][-13:-1]
        command = (
            f"EA{row['cryptogram']}{card['pvk_cryptogram']}12{req['52'].upper()}01{PIN_CHECK_LENGTH:02d}"
            f"{account}{card['decimalisation_table']}{account}{card['pin_offset']}"
        )
        try:
            reply = await self.hsm.command(command)
        except OSError:
            return None
        if reply[2:4] == "00":
            return True
        if reply[2:4] in ("01", "24"):
            return False
        log({"event": "hsm_error", "command": "EA", "result": reply[2:4]})
        return None

    async def record(self, conn: psycopg.AsyncConnection, req: dict, code: str, auth: str | None):
        await conn.execute(
            """INSERT INTO authorisations
               (mti, stan, transmitted, acquirer_id, terminal_id, merchant_id, pan, amount_sen,
                currency, rrn, response_code, auth_code)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (req["t"], req["11"], req["7"], req["32"], req["41"], req["42"], req["2"], int(req["4"]),
             req["49"], req["37"], code, auth),
        )
        return code, auth

    async def reverse(self, conn: psycopg.AsyncConnection, req: dict) -> dict:
        resp = {"t": iso.response_mti(req["t"]), **{k: req[k] for k in REVERSAL_ECHO_FIELDS if k in req}}
        original = req.get("90", "")
        if len(original) != 42 or not all(f in req for f in ("4", "32", "41")):
            resp["39"] = "30"
            return resp
        stan, transmitted = original[4:10], original[10:20]
        async with conn.transaction():
            cur = await conn.execute(
                """SELECT id, pan, amount_sen, reversed_at FROM authorisations
                   WHERE acquirer_id = %s AND terminal_id = %s AND stan = %s AND transmitted = %s
                     AND mti = '0200' AND response_code = '00'
                   ORDER BY id DESC LIMIT 1 FOR UPDATE""",
                (req["32"], req["41"], stan, transmitted),
            )
            row = await cur.fetchone()
            if row is None:
                resp["39"] = "25"
                return resp
            if row["reversed_at"] is None:
                await conn.execute("UPDATE authorisations SET reversed_at = now() WHERE id = %s", (row["id"],))
                await conn.execute(
                    "UPDATE cards SET balance_sen = balance_sen + %s WHERE pan = %s", (row["amount_sen"], row["pan"])
                )
        resp["39"] = "00"
        return resp

    async def serve(self, host: str, port: int):
        async def session(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
            peer = writer.get_extra_info("peername")
            client = f"{peer[0]}:{peer[1]}" if peer else "unknown"
            log({"event": "connected", "client": client})
            try:
                async with await psycopg.AsyncConnection.connect(
                    self.dsn, autocommit=True, row_factory=dict_row
                ) as conn:
                    while True:
                        raw = await iso.read_frame(reader)
                        try:
                            req = iso.unpack(raw)
                        except Exception:
                            log({"event": "format_error", "client": client, "length": len(raw)})
                            continue
                        try:
                            resp = await self.handle(conn, req)
                        except psycopg.Error as e:
                            log({"event": "database_error", "error": type(e).__name__})
                            resp = {"t": iso.response_mti(req["t"]), **{k: req[k] for k in ("7", "11", "41") if k in req}, "39": "96"}
                        payload = iso.pack(resp)
                        writer.write(struct.pack(">H", len(payload)) + payload)
                        await writer.drain()
                        log({
                            "event": "message",
                            "client": client,
                            "mti": req.get("t"),
                            "stan": req.get("11"),
                            "terminal": req.get("41"),
                            "pan": masked(req.get("2")),
                            "amount": req.get("4"),
                            "response_code": resp.get("39"),
                        })
            except (asyncio.IncompleteReadError, ConnectionError):
                pass
            finally:
                writer.close()
                log({"event": "disconnected", "client": client})

        server = await asyncio.start_server(session, host, port)
        log({"event": "started", "port": port})
        async with server:
            await server.serve_forever()


def main():
    network = Network(
        os.environ["NETWORK_DATABASE_URL"],
        AsyncHsmClient(os.environ.get("HSM_HOST", "hsm"), int(os.environ.get("HSM_PORT", "1500"))),
    )

    async def run():
        for attempt in range(60):
            try:
                await network.migrate()
                break
            except psycopg.OperationalError:
                await asyncio.sleep(2)
        else:
            raise SystemExit("database unavailable")
        await network.serve("0.0.0.0", int(os.environ.get("NETWORK_PORT", "9000")))

    asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
