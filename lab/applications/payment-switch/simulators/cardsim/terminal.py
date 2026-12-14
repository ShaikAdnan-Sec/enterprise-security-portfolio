import argparse
import csv
import json
import random
import socket
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import crypto, iso

ENTRY_CHIP_PIN = "051"
ENTRY_CONTACTLESS = "071"


@dataclass
class Card:
    pan: str
    expiry: str
    pin: str
    service_code: str = "201"
    discretionary: str = "00000"
    status: str = "active"
    balance_sen: int = 0

    @property
    def track2(self) -> str:
        return f"{self.pan}={self.expiry}{self.service_code}{self.discretionary}"


@dataclass
class TerminalKeys:
    terminal_id: str
    merchant_id: str
    tpk: bytes
    tak: bytes


class Terminal:
    def __init__(self, host: str, port: int, keys: TerminalKeys, sign: bool = True, timeout: float = 30):
        self.host, self.port, self.keys, self.sign, self.timeout = host, port, keys, sign, timeout
        self.stan = random.randint(1, 899999)
        self.sock: socket.socket | None = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock = None

    def next_stan(self) -> str:
        self.stan = self.stan % 999999 + 1
        return f"{self.stan:06d}"

    def exchange(self, doc: dict) -> dict:
        if self.sign and doc["t"] != "0800":
            doc[iso.mac_field(doc)] = crypto.retail_mac(self.keys.tak, iso.mac_input(doc)).hex().upper()
        if self.sock is None:
            self.sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        self.sock.sendall(iso.frame(iso.pack(doc)))
        return iso.unpack(iso.recv_frame(self.sock))

    def base(self, mti: str) -> dict:
        now = datetime.now()
        return {
            "t": mti,
            "7": iso.transmission_time(),
            "11": self.next_stan(),
            "12": now.strftime("%H%M%S"),
            "13": now.strftime("%m%d"),
            "41": self.keys.terminal_id,
            "42": self.keys.merchant_id,
        }

    def echo(self) -> dict:
        return self.exchange({**self.base("0800"), "70": "301"})

    def purchase(self, card: Card, amount_sen: int, pin: str | None = None,
                 entry_mode: str | None = None, include_pin: bool = True) -> tuple[dict, dict]:
        doc = {
            **self.base("0200"),
            "2": card.pan,
            "3": "000000",
            "4": f"{amount_sen:012d}",
            "14": card.expiry,
            "22": entry_mode or (ENTRY_CHIP_PIN if include_pin else ENTRY_CONTACTLESS),
            "25": "00",
            "35": card.track2,
            "49": "458",
        }
        if include_pin:
            doc["52"] = crypto.encrypt(self.keys.tpk, crypto.pin_block(pin or card.pin, card.pan)).hex().upper()
        request = dict(doc)
        return request, self.exchange(doc)

    def reverse(self, original: dict) -> dict:
        doc = {
            **self.base("0400"),
            "2": original["2"],
            "3": original["3"],
            "4": original["4"],
            "22": original["22"],
            "25": "00",
            "49": original["49"],
            "90": "0200" + original["11"] + original["7"] + "0" * 22,
        }
        return self.exchange(doc)


def load_terminals(path: Path) -> list[TerminalKeys]:
    with path.open(newline="") as f:
        return [
            TerminalKeys(r["terminal_id"], r["merchant_id"], bytes.fromhex(r["tpk"]), bytes.fromhex(r["tak"]))
            for r in csv.DictReader(f)
        ]


def load_cards(path: Path) -> list[Card]:
    with path.open(newline="") as f:
        return [
            Card(r["pan"], r["expiry"], r["pin"], r["service_code"], r["discretionary"], r["status"], int(r["balance_sen"]))
            for r in csv.DictReader(f)
        ]


def wrong_pin(pin: str) -> str:
    return "".join(str((int(d) + 1) % 10) for d in pin)


def traffic(host: str, port: int, terminals: list[TerminalKeys], cards: list[Card], count: int, seed: int) -> dict:
    rng = random.Random(seed)
    today = datetime.now().strftime("%y%m")
    active = [c for c in cards if c.status == "active" and c.expiry >= today]
    other = [c for c in cards if c.status != "active" or c.expiry < today]
    tally: dict[str, int] = {}
    pool: dict[str, Terminal] = {}
    for _ in range(count):
        keys = rng.choice(terminals)
        term = pool.setdefault(keys.terminal_id, Terminal(host, port, keys))
        roll = rng.random()
        card = rng.choice(other) if roll < 0.03 and other else rng.choice(active)
        amount = max(int(rng.lognormvariate(8.6, 1.0)), 100)
        pin = card.pin
        if 0.03 <= roll < 0.07:
            pin = wrong_pin(card.pin)
        if 0.07 <= roll < 0.09:
            amount = card.balance_sen + 100_000
        contactless = 0.09 <= roll < 0.35 and amount <= 25000
        with term:
            request, response = term.purchase(card, amount, pin, include_pin=not contactless)
            code = response.get("39", "??")
            tally[code] = tally.get(code, 0) + 1
            if code == "00" and rng.random() < 0.02:
                key = "reversal_" + term.reverse(request).get("39", "??")
                tally[key] = tally.get(key, 0) + 1
    return tally


def main():
    parser = argparse.ArgumentParser(description="Simulated POS terminal fleet for the Orvessa payment switch")
    parser.add_argument("--host", default="switch")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--secrets", type=Path, default=Path("/secrets"))
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("traffic", help="send a mix of card transactions across the fleet")
    run.add_argument("--count", type=int, default=500)
    run.add_argument("--seed", type=int, default=7)
    sub.add_parser("echo", help="send a network management echo from the first terminal")
    args = parser.parse_args()
    terminals = load_terminals(args.secrets / "terminals.csv")
    if args.command == "echo":
        with Terminal(args.host, args.port, terminals[0]) as term:
            print(json.dumps(term.echo()))
        return 0
    cards = load_cards(args.secrets / "cards.csv")
    tally = traffic(args.host, args.port, terminals, cards, args.count, args.seed)
    print(json.dumps({"transactions": args.count, "responses": dict(sorted(tally.items()))}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
