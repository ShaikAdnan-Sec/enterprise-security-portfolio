import argparse
import csv
import os
import random
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import psycopg
import yaml

from . import crypto

SCALES = {
    "small": {"merchants": 120, "cards": 1500},
    "standard": {"merchants": 1200, "cards": 20000},
}

ISSUERS = [
    ("PLG", "Bank Pelangi Berhad", "Visa", "47617300"),
    ("PLG-MC", "Bank Pelangi Berhad", "Mastercard", "54133300"),
    ("TMB", "Teluk Mutiara Bank Berhad", "Visa", "47617301"),
    ("BJR", "Banjaran Bank Berhad", "Mastercard", "54133301"),
]

TERMINAL_MODELS = ["PAX A920 Pro", "PAX A77", "Ingenico AXIUM DX8000", "Verifone V660p"]
PIN_LENGTH = 6


class Generator:
    def __init__(self, seed: int, scale: str, data_dir: Path):
        self.rng = random.Random(seed)
        self.scale = SCALES[scale]
        self.names = yaml.safe_load((data_dir / "names.yaml").read_text())
        model = yaml.safe_load((data_dir / "customers-model.yaml").read_text())
        self.mccs = [m for m in model["merchants"]["mccs"] if not m.get("biller")]
        self.words = model["merchants"]["name_words"]
        self.cities = model["countries"]["MY"]["cities"]
        self.mix = model["countries"]["MY"]["mix"]
        self.today = date.today()

    def person(self) -> str:
        communities, weights = zip(*self.mix.items())
        community = self.rng.choices(communities, weights)[0]
        pool = self.names[community]
        male = self.rng.random() < 0.5
        if community in ("malay", "indian"):
            given = self.rng.choice(pool["given_male" if male else "given_female"])
            connector = pool["connector_male" if male else "connector_female"]
            return f"{given} {connector} {self.rng.choice(pool['father'])}"
        if community == "chinese":
            return f"{self.rng.choice(pool['surname'])} {self.rng.choice(pool['given'])}"
        return f"{self.rng.choice(pool['given_male' if male else 'given_female'])} {self.rng.choice(pool['surname'])}"

    def merchants(self) -> list[dict]:
        out, used = [], set()
        weights = [m["weight"] for m in self.mccs]
        for i in range(self.scale["merchants"]):
            mcc = self.rng.choices(self.mccs, weights)[0]
            while True:
                name = f"{self.rng.choice(mcc['prefix'])} {self.rng.choice(self.words)} {self.rng.choice(self.words)}"
                if name not in used:
                    used.add(name)
                    break
            out.append({
                "merchant_id": f"OFGMY{100000 + i:010d}",
                "name": name,
                "mcc": mcc["code"],
                "city": self.rng.choice(self.cities),
                "status": "suspended" if self.rng.random() < 0.02 else "active",
                "onboarded_on": self.today - timedelta(days=self.rng.randint(30, 2900)),
            })
        return out

    def terminals(self, merchants: list[dict]) -> list[dict]:
        out = []
        for m in merchants:
            for _ in range(self.rng.choices([1, 2, 3, 4], [0.5, 0.3, 0.15, 0.05])[0]):
                out.append({
                    "terminal_id": f"{70000001 + len(out):08d}",
                    "merchant_id": m["merchant_id"],
                    "model": self.rng.choice(TERMINAL_MODELS),
                    "status": "inactive" if self.rng.random() < 0.03 else "active",
                    "installed_on": m["onboarded_on"] + timedelta(days=self.rng.randint(0, 30)),
                })
        return out

    def card_number(self, prefix: str, used: set) -> str:
        while True:
            body = prefix + "".join(str(self.rng.randint(0, 9)) for _ in range(15 - len(prefix)))
            pan = body + crypto.luhn_digit(body)
            if pan not in used:
                used.add(pan)
                return pan

    def expiry(self) -> str:
        months = self.rng.randint(-12, -1) if self.rng.random() < 0.03 else self.rng.randint(1, 60)
        y, m = divmod(self.today.year * 12 + self.today.month - 1 + months, 12)
        return f"{y % 100:02d}{m + 1:02d}"

    def cards(self, issuer_keys: dict[str, bytes]) -> list[dict]:
        out, used = [], set()
        for _ in range(self.scale["cards"]):
            issuer = self.rng.choices(ISSUERS, [0.35, 0.15, 0.3, 0.2])[0]
            pan = self.card_number(issuer[3], used)
            pin = "".join(str(self.rng.randint(0, 9)) for _ in range(PIN_LENGTH))
            status = self.rng.choices(["active", "blocked", "lost", "stolen"], [0.97, 0.015, 0.01, 0.005])[0]
            out.append({
                "pan": pan,
                "issuer_id": issuer[0],
                "cardholder_name": self.person(),
                "expiry": self.expiry(),
                "service_code": "201",
                "discretionary": f"{self.rng.randint(0, 99999):05d}",
                "pin": pin,
                "pin_offset": crypto.ibm_offset(issuer_keys[issuer[0]], crypto.account_number(pan), pin),
                "status": status,
                "balance_sen": max(0, int(self.rng.lognormvariate(12.0, 1.1))),
            })
        return out


def connect(dsn: str, attempts: int = 60) -> psycopg.Connection:
    for _ in range(attempts):
        try:
            return psycopg.connect(dsn)
        except psycopg.OperationalError:
            time.sleep(2)
    raise SystemExit(f"database unavailable: {dsn.split('@')[-1]}")


def write_csv(path: Path, rows: list[dict], fields: list[str]):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    os.chmod(path, 0o600)


def load(args) -> dict:
    lmk = bytes.fromhex(os.environ["HSM_LMK"])
    gen = Generator(args.seed, args.scale, args.data)
    zpk = crypto.random_key()
    fleet_tpk = crypto.random_key()
    issuer_keys = {i[0]: crypto.random_key() for i in ISSUERS}

    merchants = gen.merchants()
    terminals = gen.terminals(merchants)
    for t in terminals:
        t["tpk_clear"] = fleet_tpk
        t["tak_clear"] = crypto.random_key()
        t["tpk"] = crypto.wrap(lmk, "TPK", t["tpk_clear"])
        t["tak"] = crypto.wrap(lmk, "TAK", t["tak_clear"])
        t["tpk_check_value"] = crypto.check_value(t["tpk_clear"])
        t["tak_check_value"] = crypto.check_value(t["tak_clear"])
    cards = gen.cards(issuer_keys)

    with connect(args.switch_db) as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE tranlog, terminals, merchants, bins, zone_keys")
        cur.execute(
            "INSERT INTO zone_keys (name, cryptogram, check_value) VALUES ('ZPK', %s, %s)",
            (crypto.wrap(lmk, "ZPK", zpk), crypto.check_value(zpk)),
        )
        cur.executemany(
            "INSERT INTO bins (prefix, scheme, issuer, destination) VALUES (%s, %s, %s, 'network')",
            [(i[3], i[2], i[1]) for i in ISSUERS],
        )
        cur.executemany(
            """INSERT INTO merchants (merchant_id, name, mcc, city, status, onboarded_on)
               VALUES (%(merchant_id)s, %(name)s, %(mcc)s, %(city)s, %(status)s, %(onboarded_on)s)""",
            merchants,
        )
        cur.executemany(
            """INSERT INTO terminals (terminal_id, merchant_id, model, status, tpk, tak,
                                      tpk_check_value, tak_check_value, installed_on)
               VALUES (%(terminal_id)s, %(merchant_id)s, %(model)s, %(status)s, %(tpk)s, %(tak)s,
                       %(tpk_check_value)s, %(tak_check_value)s, %(installed_on)s)""",
            terminals,
        )

    with connect(args.network_db) as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE authorisations, cards, issuers, network_keys")
        cur.execute(
            "INSERT INTO network_keys (name, cryptogram, check_value) VALUES ('ZPK', %s, %s)",
            (crypto.wrap(lmk, "ZPK", zpk), crypto.check_value(zpk)),
        )
        cur.executemany(
            """INSERT INTO issuers (issuer_id, name, scheme, bin_prefix, pvk_cryptogram, pvk_check_value)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            [(i[0], i[1], i[2], i[3], crypto.wrap(lmk, "PVK", issuer_keys[i[0]]),
              crypto.check_value(issuer_keys[i[0]])) for i in ISSUERS],
        )
        cur.executemany(
            """INSERT INTO cards (pan, issuer_id, cardholder_name, expiry, service_code, pin_offset,
                                  status, balance_sen)
               VALUES (%(pan)s, %(issuer_id)s, %(cardholder_name)s, %(expiry)s, %(service_code)s,
                       %(pin_offset)s, %(status)s, %(balance_sen)s)""",
            cards,
        )

    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(
        args.out / "terminals.csv",
        [{**t, "tpk": t["tpk_clear"].hex().upper(), "tak": t["tak_clear"].hex().upper()}
         for t in terminals if t["status"] == "active"
         and next(m for m in merchants if m["merchant_id"] == t["merchant_id"])["status"] == "active"],
        ["terminal_id", "merchant_id", "tpk", "tak"],
    )
    write_csv(
        args.out / "cards.csv",
        cards,
        ["pan", "expiry", "pin", "service_code", "discretionary", "status", "balance_sen", "cardholder_name"],
    )
    write_csv(
        args.out / "inactive-terminals.csv",
        [{**t, "tpk": t["tpk_clear"].hex().upper(), "tak": t["tak_clear"].hex().upper()}
         for t in terminals if t["status"] != "active"],
        ["terminal_id", "merchant_id", "tpk", "tak"],
    )
    return {"merchants": len(merchants), "terminals": len(terminals), "cards": len(cards)}


def main():
    parser = argparse.ArgumentParser(description="Load synthetic merchants, terminals, cards and keys")
    parser.add_argument("--seed", type=int, default=int(os.environ.get("LOADER_SEED", "7")))
    parser.add_argument("--scale", choices=SCALES, default=os.environ.get("DATA_SCALE", "small"))
    parser.add_argument("--data", type=Path, default=Path("/app/data"))
    parser.add_argument("--out", type=Path, default=Path("/secrets"))
    parser.add_argument("--switch-db", default=os.environ.get("SWITCH_DATABASE_URL"))
    parser.add_argument("--network-db", default=os.environ.get("NETWORK_DATABASE_URL"))
    args = parser.parse_args()
    print(load(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
