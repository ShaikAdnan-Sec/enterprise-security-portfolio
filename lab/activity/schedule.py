import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import random
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

HERE = Path(__file__).resolve().parent
WORKFORCE = HERE.parent / "population" / "output"
OUTPUT = HERE / "output"
TAGS = {"orvessa": "ORV", "sendera": "SEN", "europe": "EUR"}
REFERENCE_DAY = dt.date(2026, 12, 16)


def load_workforce(folder):
    folder = Path(folder)
    with open(folder / "hr_employees.csv", encoding="utf-8", newline="") as f:
        employees = list(csv.DictReader(f))
    plan = json.loads((folder / "directory_plan.json").read_text(encoding="utf-8"))
    return employees, plan


def parse_date(text):
    return dt.date.fromisoformat(text) if text else None


class Schedule:
    def __init__(self, model, employees, plan):
        self.model = model
        self.employees = sorted(employees, key=lambda e: e["employee_id"])
        self.accounts = {a["employee_id"]: a for a in plan["accounts"]}
        kinds = {g["name"]: g["kind"] for g in plan["groups"]}
        shares_of_group = collections.defaultdict(set)
        self.shares = collections.defaultdict(dict)
        for m in plan["memberships"]:
            if m["member_type"] == "group" and kinds[m["group"]] == "file_share":
                shares_of_group[m["member"]].add(m["group"])
        for m in plan["memberships"]:
            if m["member_type"] == "user":
                for share in shares_of_group.get(m["group"], ()):
                    stale = m["reason"] == "retained after move"
                    self.shares[m["member"]][share] = self.shares[m["member"]].get(share, True) and stale

    def rng(self, *parts):
        text = ":".join(str(p) for p in (self.model["seed"], *parts))
        return random.Random(hashlib.sha256(text.encode()).hexdigest())

    def duty(self, employee):
        departments = self.model["departments"][employee["entity"]]
        return {**departments["default"], **departments.get(employee["department_code"], {})}

    def employed(self, employee, day):
        hired, left, expired = (parse_date(employee[f]) for f in ("hire_date", "termination_date", "contract_end_date"))
        return hired <= day and (left is None or day <= left) and (expired is None or day <= expired)

    def holiday(self, employee, day):
        dates = self.model["public_holidays"][employee["country"]] + self.model["entity_holidays"].get(employee["entity"], [])
        return day.strftime("%m-%d") in dates

    def rota(self, employee, day):
        pattern = self.model["patterns"][self.duty(employee)["pattern"]]
        week = day.isocalendar()[:2]
        days = list(pattern["weekdays"])
        weekly = self.rng("week", week, employee["employee_id"])
        if pattern.get("days_per_week", len(days)) < len(days):
            days = weekly.sample(days, pattern["days_per_week"])
        chosen = weekly.choices(pattern["shifts"], [s.get("weight", 1) for s in pattern["shifts"]])[0]
        if day.weekday() not in days or (self.holiday(employee, day) and not pattern.get("works_holidays")):
            return None
        start = dt.datetime.combine(day, dt.time.fromisoformat(chosen["start"]), tzinfo=ZoneInfo(self.model["timezones"][employee["country"]]))
        return pattern, start, start + dt.timedelta(hours=chosen["hours"])

    def shift(self, employee, day):
        today = self.rota(employee, day)
        before = self.rota(employee, day - dt.timedelta(days=1))
        if today and before and today[1] - before[2] < dt.timedelta(hours=self.model["minimum_rest_hours"]):
            return None
        return today

    def session(self, employee, day):
        if not self.employed(employee, day):
            return None
        shift = self.shift(employee, day)
        rng = self.rng("day", day.isoformat(), employee["employee_id"])
        if shift is None or rng.random() < self.model["absence_rate"]:
            return None
        pattern, start, end = shift
        spread = pattern["spread_minutes"] * 60
        logon = start + dt.timedelta(seconds=rng.randint(-spread, spread))
        overtime = rng.randint(60, 180) if rng.random() < self.model["late_worker_rate"] else rng.randint(0, 20)
        logoff = end + dt.timedelta(minutes=overtime)
        if not self.employed(employee, logoff.date()):
            return None
        account = self.accounts[employee["employee_id"]]
        duty = self.duty(employee)
        return {
            "id": f"{day:%Y%m%d}-{employee['employee_id']}",
            "account": account["account"],
            "upn": account["upn"],
            "entity": employee["entity"],
            "department": employee["department_code"],
            "location": employee["location"],
            "logon": logon.isoformat(),
            "logoff": logoff.isoformat(),
            "files": self.files(rng, account["account"], logon, logoff, day),
            "application": duty.get("application"),
            "role": duty.get("role"),
            "actions": self.actions(rng, duty, logon, logoff),
        }

    def moments(self, rng, count, logon, logoff):
        length = int((logoff - logon).total_seconds())
        lunch = (int(length * 0.45), int(length * 0.45) + 3600)
        working = [range(120, lunch[0]), range(lunch[1], length - 120)]
        offsets = rng.choices(working, [len(w) for w in working], k=count)
        return [logon + dt.timedelta(seconds=s) for s in sorted(rng.choice(w) for w in offsets)]

    def files(self, rng, account, logon, logoff, day):
        held = self.shares.get(account, {})
        current = sorted(s for s, stale in held.items() if not stale)
        old = sorted(s for s, stale in held.items() if stale)
        model = self.model["files"]
        count = rng.randint(*model["per_day"]) if current else 0
        targets = [(rng.choice(current), rng.random() < model["write_share"]) for _ in range(count)]
        if old and rng.random() < self.model["stale_access_rate"]:
            targets.append((rng.choice(old), False))
            rng.shuffle(targets)
        documents = {}
        for share in sorted({share for share, _ in targets}):
            names = list(model["documents"][share.split("-")[2]])
            rng.shuffle(names)
            documents[share] = {True: names[:1], False: names[1:]}
        events = []
        for at, (share, write) in zip(self.moments(rng, len(targets), logon, logoff), targets):
            document = rng.choice(documents[share][write])
            events.append({"at": at.isoformat(), "share": share.removesuffix("-RW"), "path": f"{document} {day:%Y-%m}.csv",
                           "operation": "write" if write else "read"})
        return events

    def actions(self, rng, duty, logon, logoff):
        if "role" not in duty:
            return []
        role = self.model["roles"][duty["role"]]
        names = list(role["actions"])
        count = rng.randint(*role["per_day"])
        chosen = rng.choices(names, [role["actions"][n] for n in names], k=count)
        return [{"at": at.isoformat(), "action": name, "pick": rng.randrange(1_000_000)}
                for at, name in zip(self.moments(rng, count, logon, logoff), chosen)]

    def day(self, day):
        sessions = [s for s in (self.session(e, day) for e in self.employees) if s]
        return sorted(sessions, key=lambda s: (dt.datetime.fromisoformat(s["logon"]), s["id"]))


def digest(sessions):
    h = hashlib.sha256()
    for session in sessions:
        h.update(json.dumps(session, sort_keys=True, separators=(",", ":")).encode() + b"\n")
    return h.hexdigest()


def sample(sessions, channel, people, entity=None, limit=None):
    field = "files" if channel == "files" else "actions"
    pool = collections.defaultdict(list)
    for session in sessions:
        if session[field] and (channel == "files" or session["application"] == channel) and entity in (None, session["entity"]):
            pool[session["role"] if field == "actions" else session["department"]].append(session)
    queues = [sorted(group, key=lambda s: hashlib.sha256(s["id"].encode()).hexdigest()) for _, group in sorted(pool.items())]
    picked = []
    while len(picked) < people and any(queues):
        for queue in queues:
            if queue and len(picked) < people:
                picked.append(queue.pop(0))
    return [{**s, field: s[field][:limit]} for s in sorted(picked, key=lambda s: (dt.datetime.fromisoformat(s["logon"]), s["id"]))]


def write_plan(path, sessions):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for session in sessions:
            f.write(json.dumps(session) + "\n")


def concurrent(sessions, at):
    return sum(dt.datetime.fromisoformat(s["logon"]) <= at < dt.datetime.fromisoformat(s["logoff"]) for s in sessions)


def summary(schedule, day):
    sessions = schedule.day(day)
    files = [f for s in sessions for f in s["files"]]
    actions = [a for s in sessions for a in s["actions"]]
    neighbours = [s for offset in (-1, 0, 1) for s in schedule.day(day + dt.timedelta(days=offset))]
    idle = sum(not s["files"] and not s["actions"] for s in sessions)
    midnight = dt.datetime.combine(day, dt.time(), tzinfo=ZoneInfo("Asia/Kuala_Lumpur"))
    hourly = [concurrent(neighbours, midnight + dt.timedelta(hours=h)) for h in range(24)]
    week = [day - dt.timedelta(days=day.weekday()) + dt.timedelta(days=n) for n in range(7)]
    lines = ["# Activity Summary", "",
             "Generated by `lab/activity/schedule.py` for one reference day. The schedules themselves are produced when they are needed and are not committed.", "",
             "| Field | Value |", "|---|---|",
             f"| Reference day | {day:%A} {day.isoformat()} |",
             f"| Schedule fingerprint (SHA-256) | `{digest(sessions)}` |",
             f"| People working | {len(sessions):,} |",
             f"| Of whom only log on and off | {idle:,}, because their department has no file share and uses neither simulated application |",
             f"| File operations | {len(files):,}, of which {sum(f['operation'] == 'write' for f in files):,} writes |",
             f"| Application actions | {len(actions):,} |", "",
             "## People signed in by hour", "",
             "Malaysia time. The night level is the round-the-clock support, fraud and infrastructure teams.", "",
             "```mermaid", "xychart-beta", f'    title "Signed in on {day.isoformat()}"',
             "    x-axis [" + ", ".join(f'"{h:02d}"' for h in range(24)) + "]",
             f'    y-axis "People" 0 --> {-(-max(hourly) // 500) * 500}',
             "    bar [" + ", ".join(map(str, hourly)) + "]", "```", "",
             "## The week around it", "", "| Day | Group | Sendera | Orvessa Europe |", "|---|---|---|---|"]
    for each in week:
        count = collections.Counter(s["entity"] for s in schedule.day(each))
        lines.append(f"| {each:%A} {each.isoformat()} | {count['orvessa']:,} | {count['sendera']:,} | {count['europe']:,} |")
    lines += ["", "## Application actions", "", "| Application | Action | Count |", "|---|---|---|"]
    counts = collections.Counter((s["application"], a["action"]) for s in sessions for a in s["actions"])
    lines += [f"| {app} | {action.replace('_', ' ')} | {n:,} |" for (app, action), n in sorted(counts.items())]
    return "\n".join(lines) + "\n"


def parse_args(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--workforce", default=WORKFORCE, type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--date", type=dt.date.fromisoformat, required=True)
    plan.add_argument("--out", type=Path)
    plan.add_argument("--channel", choices=["files", "loan-system", "back-office"])
    plan.add_argument("--entity", choices=list(TAGS))
    plan.add_argument("--people", type=int, default=10)
    plan.add_argument("--limit", type=int)
    report = commands.add_parser("summary")
    report.add_argument("--out", type=Path, default=HERE / "SUMMARY.md")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    model = yaml.safe_load((HERE / "model.yaml").read_text(encoding="utf-8"))
    schedule = Schedule(model, *load_workforce(args.workforce))
    if args.command == "summary":
        args.out.write_text(summary(schedule, REFERENCE_DAY), encoding="utf-8", newline="\n")
        return
    sessions = schedule.day(args.date)
    if args.channel:
        sessions = sample(sessions, args.channel, args.people, args.entity, args.limit)
    out = args.out or OUTPUT / f"plan-{args.date.isoformat()}.jsonl"
    write_plan(out, sessions)
    print(f"{len(sessions)} sessions written to {out}")


if __name__ == "__main__":
    main()
