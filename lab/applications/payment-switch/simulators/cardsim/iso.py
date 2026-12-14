import asyncio
import socket
import struct
from datetime import datetime, timezone

import iso8583
from iso8583.specs import default_ascii

SPEC = default_ascii

RESPONSE_TEXT = {
    "00": "Approved",
    "03": "Invalid merchant",
    "05": "Do not honour",
    "12": "Invalid transaction",
    "13": "Invalid amount",
    "14": "Invalid card number",
    "25": "Unable to locate original transaction",
    "30": "Format error",
    "41": "Lost card",
    "43": "Stolen card",
    "51": "Insufficient funds",
    "54": "Expired card",
    "55": "Incorrect PIN",
    "62": "Restricted card",
    "75": "PIN tries exceeded",
    "91": "Issuer or switch inoperative",
    "96": "System malfunction",
}


def pack(doc: dict) -> bytes:
    data, _ = iso8583.encode(dict(doc), SPEC)
    return bytes(data)


def unpack(data: bytes) -> dict:
    doc, _ = iso8583.decode(bytearray(data), SPEC)
    return doc


def frame(payload: bytes) -> bytes:
    return struct.pack(">H", len(payload)) + payload


def recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("connection closed")
        buf += chunk
    return buf


def recv_frame(sock: socket.socket) -> bytes:
    (length,) = struct.unpack(">H", recv_exact(sock, 2))
    return recv_exact(sock, length)


async def read_frame(reader: asyncio.StreamReader) -> bytes:
    (length,) = struct.unpack(">H", await reader.readexactly(2))
    return await reader.readexactly(length)


def mac_field(doc: dict) -> str:
    return "128" if any(k.isdigit() and int(k) > 64 for k in doc) else "64"


def mac_input(doc: dict) -> bytes:
    unsigned = {k: v for k, v in doc.items() if k not in ("p", "1", "64", "128")}
    unsigned[mac_field(unsigned)] = "0" * 16
    return pack(unsigned)[:-16]


def transmission_time(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%m%d%H%M%S")


def response_mti(mti: str) -> str:
    return mti[:2] + str(int(mti[2]) + 1) + mti[3]


def text(code: str) -> str:
    return RESPONSE_TEXT.get(code, "Unknown response")
