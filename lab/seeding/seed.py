import argparse
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

import yaml

import selection

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RECORD_FIELDS = {"draw", "scheme", "drawn_at", "commit", "run_url", "seed_sha256", "pool_sha256",
                 "selection_code_sha256", "pool", "abandoned_draws"}
REVEAL_FIELDS = {"draw", "revealed_at", "seed", "selected", "report", "report_sha256"}
NAME_PATTERN = re.compile(r"draw-(\d{3})\.json")


class SeedingError(Exception):
    pass


def text_hash(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(value, indent=2) + "\n")


class Seeding:
    def __init__(self, root=ROOT, store=None):
        self.root = Path(root)
        self.records_dir = self.root / "lab" / "seeding" / "records"
        self.reveals_dir = self.root / "lab" / "seeding" / "reveals"
        self.code = self.root / "lab" / "seeding" / "selection.py"
        self.store = store

    def pool(self):
        with open(self.root / "catalog" / "scenarios.yaml", encoding="utf-8") as f:
            return selection.variant_pool(yaml.safe_load(f))

    def load(self, folder, fields):
        found = {}
        for path in sorted(folder.glob("*.json")):
            match = NAME_PATTERN.fullmatch(path.name)
            if not match:
                raise SeedingError(f"{path.name} is not named draw-NNN.json")
            value = json.loads(path.read_text(encoding="utf-8"))
            if set(value) != fields:
                raise SeedingError(f"{path.name} does not have exactly the expected fields")
            if value["draw"] != int(match[1]):
                raise SeedingError(f"{path.name} describes draw {value['draw']}")
            found[value["draw"]] = value
        return found

    def records(self):
        return self.load(self.records_dir, RECORD_FIELDS)

    def reveals(self):
        return self.load(self.reveals_dir, REVEAL_FIELDS)

    def record(self, draw=None):
        records = self.records()
        if not records:
            raise SeedingError("No draw has been recorded yet")
        number = draw if draw is not None else max(records)
        if number not in records:
            raise SeedingError(f"Draw {number} has no record")
        return records[number]

    def draw(self, commit, run_url):
        records = self.records()
        stored = set(self.store.stored_draws())
        lost = sorted(set(records) - stored)
        if lost:
            raise SeedingError(f"Recorded draws {lost} have no stored seed")
        self.check(pool_frozen=False)
        self.check_history()
        declared = {number for record in records.values() for number in record["abandoned_draws"]}
        abandoned = sorted(stored - set(records) - declared)
        number = max(stored | {0}) + 1
        pool = self.pool()
        self.store.wait_until_readable()
        seed = secrets.token_hex(32)
        self.store.put(number, seed)
        if self.store.get(number) != seed:
            raise SeedingError(f"The stored seed for draw {number} does not match the generated one")
        record = {
            "draw": number,
            "scheme": selection.SCHEME,
            "drawn_at": now(),
            "commit": commit,
            "run_url": run_url,
            "seed_sha256": selection.seed_hash(seed),
            "pool_sha256": selection.pool_hash(pool),
            "selection_code_sha256": text_hash(self.code),
            "pool": [condition["id"] for condition in pool],
            "abandoned_draws": abandoned,
        }
        write_json(self.records_dir / f"draw-{number:03d}.json", record)
        return record

    def stored_seed(self, record):
        seed = self.store.get(record["draw"])
        if selection.seed_hash(seed) != record["seed_sha256"]:
            raise SeedingError(f"The stored seed does not match the published hash of draw {record['draw']}")
        return seed

    def select(self, zone, out):
        out = Path(out).resolve()
        if out.is_relative_to(self.root.resolve()):
            raise SeedingError("The selection must be written outside the repository")
        self.check()
        record = self.record()
        chosen = set(selection.select(self.stored_seed(record), record["pool"]))
        enabled = [c["id"] for c in self.pool() if c["id"] in chosen and zone in c["zones"].split()]
        descriptor = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"draw": record["draw"], "zone": zone, "enabled": enabled}, f)

    def reveal(self, draw, report):
        self.check()
        self.check_history()
        record = self.record(draw)
        path = (self.root / report).resolve()
        reports = (self.root / "programs" / "00-initial-assessment" / "reports").resolve()
        if not path.is_file() or not path.is_relative_to(reports):
            raise SeedingError("The seed is revealed only against a finished report in programs/00-initial-assessment/reports/")
        seed = self.stored_seed(record)
        value = {
            "draw": record["draw"],
            "revealed_at": now(),
            "seed": seed,
            "selected": selection.select(seed, record["pool"]),
            "report": path.relative_to(self.root.resolve()).as_posix(),
            "report_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        write_json(self.reveals_dir / f"draw-{record['draw']:03d}.json", value)
        return value

    def git(self, *args):
        result = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True)
        if result.returncode != 0:
            raise SeedingError(f"git {args[0]} failed: {result.stderr.strip()}")
        return result.stdout.strip()

    def check_history(self):
        folders = [path.relative_to(self.root).as_posix() for path in (self.records_dir, self.reveals_dir)]
        if self.git("rev-parse", "--is-shallow-repository") == "true":
            raise SeedingError("The full git history is needed to show that no record was changed")
        changed = self.git("log", "--no-renames", "--diff-filter=MDT", "--format=%h", "HEAD", "--", *folders).split()
        if changed:
            raise SeedingError(f"Published records were changed or deleted in {', '.join(changed)}")
        if self.git("diff", "--no-renames", "--diff-filter=MDT", "--name-only", "HEAD", "--", *folders):
            raise SeedingError("Published records are changed or deleted in the working folder")

    def check(self, pool_frozen=True):
        records = self.records()
        reveals = self.reveals()
        errors = []
        unknown = sorted(set(reveals) - set(records))
        if unknown:
            errors.append(f"reveals {unknown} have no record")
        accounted = set(records) | {n for r in records.values() for n in r["abandoned_draws"]}
        if accounted != set(range(1, max(records, default=0) + 1)):
            errors.append("draw numbers have a gap that no record declares as abandoned")
        for number, record in records.items():
            if record["scheme"] != selection.SCHEME or record["selection_code_sha256"] != text_hash(self.code):
                errors.append(f"draw {number}: selection.py changed after the draw")
            reveal = reveals.get(number)
            if reveal:
                if selection.seed_hash(reveal["seed"]) != record["seed_sha256"]:
                    errors.append(f"draw {number}: the revealed seed does not match the published hash")
                elif selection.select(reveal["seed"], record["pool"]) != reveal["selected"]:
                    errors.append(f"draw {number}: the revealed selection does not follow from the seed")
                report = self.root / reveal["report"]
                if not report.is_file() or hashlib.sha256(report.read_bytes()).hexdigest() != reveal["report_sha256"]:
                    errors.append(f"draw {number}: the report changed after the reveal")
            elif pool_frozen and number == max(records):
                pool = self.pool()
                if selection.pool_hash(pool) != record["pool_sha256"] or [c["id"] for c in pool] != record["pool"]:
                    errors.append(f"draw {number}: the variant pool changed while the draw is sealed")
        if errors:
            raise SeedingError("; ".join(errors))
        return len(records), len(reveals)


def parse_args(argv):
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    draw = commands.add_parser("draw")
    draw.add_argument("--commit", required=True)
    draw.add_argument("--run-url", required=True)
    select = commands.add_parser("select")
    select.add_argument("--zone", required=True, choices=list("ABCD"))
    select.add_argument("--out", required=True)
    reveal = commands.add_parser("reveal")
    reveal.add_argument("--draw", type=int, required=True)
    reveal.add_argument("--report", required=True)
    return parser.parse_args(argv)


def main(argv=None, root=ROOT, store=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    if args.command != "check" and store is None:
        from store import SecretStore
        store = SecretStore()
    seeding = Seeding(root, store)
    try:
        if args.command == "check":
            recorded, revealed = seeding.check()
            seeding.check_history()
            print(f"{recorded} draws recorded, {revealed} revealed, all consistent")
        elif args.command == "draw":
            record = seeding.draw(args.commit, args.run_url)
            print(f"Draw {record['draw']} sealed with seed SHA-256 {record['seed_sha256']}")
        elif args.command == "select":
            seeding.select(args.zone, args.out)
            print(f"Selection for Zone {args.zone} written")
        else:
            value = seeding.reveal(args.draw, args.report)
            print(f"Draw {value['draw']} revealed; the result is in its reveal record")
    except SeedingError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
