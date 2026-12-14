import asyncio
import json
import os
import struct
import sys
import time
from datetime import datetime, timezone

from . import crypto
from .iso import read_frame

HEADER_LENGTH = 4
FIRMWARE = "OPS-SIM-1.4"


class HsmError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class Reader:
    def __init__(self, body: str):
        self.body = body
        self.pos = 0

    def take(self, n: int) -> str:
        if self.pos + n > len(self.body):
            raise HsmError("15")
        part = self.body[self.pos : self.pos + n]
        self.pos += n
        return part

    def key(self) -> str:
        return self.take(33)

    def hex(self, n: int) -> bytes:
        part = self.take(n)
        try:
            return bytes.fromhex(part)
        except ValueError:
            raise HsmError("15") from None

    def done(self):
        if self.pos != len(self.body):
            raise HsmError("15")


class SecurityModule:
    def __init__(self, lmk: bytes):
        if len(lmk) != 16 or not crypto.has_odd_parity(lmk):
            raise ValueError("LMK must be a 16-byte key with odd parity")
        self.lmk = lmk

    def _key(self, key_type: str, cryptogram: str, error: str) -> bytes:
        try:
            return crypto.unwrap(self.lmk, key_type, cryptogram)
        except (crypto.KeyParityError, ValueError):
            raise HsmError(error) from None

    def execute(self, command: str) -> str:
        code, body = command[:2], command[2:]
        handler = getattr(self, f"cmd_{code}", None)
        if len(code) != 2 or handler is None:
            return "ZZ68"
        reply = code[0] + chr(ord(code[1]) + 1)
        try:
            return reply + handler(Reader(body))
        except HsmError as e:
            return reply + e.code

    def cmd_NC(self, r: Reader) -> str:
        r.done()
        return "00" + crypto.check_value(self.lmk) + "0000000000" + FIRMWARE

    def cmd_CA(self, r: Reader) -> str:
        tpk = self._key("TPK", r.key(), "10")
        zpk = self._key("ZPK", r.key(), "11")
        max_len = r.take(2)
        block = r.hex(16)
        src_fmt, dst_fmt = r.take(2), r.take(2)
        account = r.take(12)
        r.done()
        if src_fmt != "01" or dst_fmt != "01":
            raise HsmError("23")
        pan = "000" + account + "0"
        try:
            pin = crypto.decrypt(tpk, block)
            clear = crypto.pin_from_block(pin, pan)
        except crypto.PinBlockError:
            raise HsmError("20") from None
        if len(clear) > int(max_len):
            raise HsmError("24")
        out = crypto.encrypt(zpk, crypto.pin_block(clear, pan))
        return f"00{len(clear):02d}{out.hex().upper()}{dst_fmt}"

    def cmd_EA(self, r: Reader) -> str:
        zpk = self._key("ZPK", r.key(), "10")
        pvk = self._key("PVK", r.key(), "11")
        max_len = int(r.take(2))
        block = r.hex(16)
        fmt = r.take(2)
        check_len = int(r.take(2))
        account = r.take(12)
        table = r.take(16)
        validation = r.take(12)
        offset = r.take(12)
        r.done()
        if fmt != "01":
            raise HsmError("23")
        if not table.isdigit() or not validation.isdigit():
            raise HsmError("15")
        try:
            clear = crypto.pin_from_block(crypto.decrypt(zpk, block), "000" + account + "0")
        except crypto.PinBlockError:
            raise HsmError("20") from None
        if len(clear) > max_len or len(clear) != check_len:
            raise HsmError("24")
        return "00" if crypto.ibm_verify(pvk, validation, clear, offset, table) else "01"

    def _mac_args(self, r: Reader):
        tak = self._key("TAK", r.key(), "10")
        length = int(r.take(4), 16)
        data = r.hex(length * 2)
        return tak, data

    def cmd_M6(self, r: Reader) -> str:
        tak, data = self._mac_args(r)
        r.done()
        return "00" + crypto.retail_mac(tak, data).hex().upper()

    def cmd_M8(self, r: Reader) -> str:
        tak, data = self._mac_args(r)
        mac = r.take(16)
        r.done()
        return "00" if crypto.retail_mac(tak, data).hex().upper() == mac.upper() else "01"


def log(event: dict):
    event = {"timestamp": datetime.now(timezone.utc).isoformat(), "service": "hsm", **event}
    print(json.dumps(event), flush=True)


async def serve(module: SecurityModule, host: str, port: int):
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        peer = writer.get_extra_info("peername")
        client = f"{peer[0]}:{peer[1]}" if peer else "unknown"
        try:
            while True:
                request = (await read_frame(reader)).decode("ascii")
                header, command = request[:HEADER_LENGTH], request[HEADER_LENGTH:]
                started = time.perf_counter()
                response = module.execute(command)
                payload = (header + response).encode("ascii")
                writer.write(struct.pack(">H", len(payload)) + payload)
                await writer.drain()
                log({
                    "event": "command",
                    "client": client,
                    "command": command[:2],
                    "result": response[2:4],
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                })
        except (asyncio.IncompleteReadError, ConnectionError, UnicodeDecodeError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(handle, host, port)
    log({"event": "started", "port": port, "lmk_check_value": crypto.check_value(module.lmk)})
    async with server:
        await server.serve_forever()


class AsyncHsmClient:
    def __init__(self, host: str, port: int):
        self.host, self.port = host, port
        self.reader = self.writer = None
        self.lock = asyncio.Lock()
        self.counter = 0

    async def command(self, command: str) -> str:
        async with self.lock:
            for attempt in (1, 2):
                try:
                    if self.writer is None:
                        self.reader, self.writer = await asyncio.open_connection(self.host, self.port)
                    self.counter = (self.counter + 1) % 10000
                    payload = (f"{self.counter:04d}" + command).encode("ascii")
                    self.writer.write(struct.pack(">H", len(payload)) + payload)
                    await self.writer.drain()
                    return (await read_frame(self.reader)).decode("ascii")[HEADER_LENGTH:]
                except (ConnectionError, asyncio.IncompleteReadError, OSError):
                    self.writer = None
                    if attempt == 2:
                        raise


def main():
    lmk = bytes.fromhex(os.environ["HSM_LMK"])
    port = int(os.environ.get("HSM_PORT", "1500"))
    asyncio.run(serve(SecurityModule(lmk), "0.0.0.0", port))


if __name__ == "__main__":
    sys.exit(main())
