import argparse
import collections
import csv
import json
import re
import sys
from pathlib import Path

LOAN_SYSTEM_LOG = re.compile(r"lms\.(auth\.login_succeeded|auth\.login_failed|auth\.account_locked|authz\.denied) user=([^\s{\"]+)")
LOAN_SYSTEM_EVENTS = {
    "draft_application": ["borrower.created", "loan.created"],
    "record_contact": ["collection.action_added"],
    "download_batch": ["disbursement.file_downloaded"],
    "view_borrowers": [],
    "view_loans": [],
    "view_users": [],
}
BACK_OFFICE_EVENTS = {"search_customer": ["customer_search"], "view_customer": ["customer_viewed"]}
MAY_FIND_NOTHING = {"record_contact", "download_batch"}
TITLES = {"loan-system": "Sendera loan system", "back-office": "OrvessaPay back office"}
SERVICE_ACCOUNTS = {"svc-lms-job"}
READ_DATA = 0x1
CHANGE_DATA = 0x2 | 0x4
REMOVE = 0x40 | 0x10000
CHANGE_PERMISSIONS = 0x40000 | 0x80000
INTERACTIVE = {2, 10, 11}
WINDOWS_SESSIONS = re.compile(r"(?:dwm|umfd)-\d+")


def read_lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def loan_system_telemetry(audit, log):
    seen = collections.Counter()
    for event, account in LOAN_SYSTEM_LOG.findall(Path(log).read_text(encoding="utf-8")):
        seen[account, "sign_in" if event == "auth.login_succeeded" else f"refused: {event}"] += 1
    with open(audit, encoding="utf-8", newline="") as f:
        for row in csv.reader(f):
            if len(row) == 2 and row[0] not in SERVICE_ACCOUNTS:
                seen[row[0], "sign_out" if row[1] == "auth.logout" else row[1]] += 1
    return seen


def back_office_telemetry(log):
    seen = collections.Counter()
    for line in Path(log).read_text(encoding="utf-8").splitlines():
        if not line.startswith("{"):
            continue
        entry = json.loads(line)
        event = entry.get("event")
        if event in ("sign_in", "sign_out"):
            seen[entry["username"], event] += 1
        elif event == "staff_action":
            seen[entry["actor"], entry["action"]] += 1
        elif event in ("staff_action_denied", "sign_in_refused"):
            seen[entry.get("actor") or entry.get("username"), f"refused: {event}"] += 1
    return seen


def application_expectation(sessions, performed, events, identity, at_sign_in=("sign_in",)):
    steps = collections.defaultdict(list)
    for step in performed:
        steps[step["session"]].append(step)
    problems = [f"{unknown}: carried out but not scheduled" for unknown in sorted(set(steps) - {s["id"] for s in sessions})]
    expected = collections.Counter()
    for session in sessions:
        account = session[identity]
        done = steps[session["id"]]
        planned = ["sign_in", *(a["action"] for a in session["actions"]), "sign_out"]
        if [s["action"] for s in done] != planned:
            problems.append(f"{account}: the agent did not carry out exactly the scheduled steps")
        excuses = collections.Counter()
        for step in done:
            if step["outcome"] == "nothing to do" and step["action"] in MAY_FIND_NOTHING:
                excuses[step["action"]] += 1
            elif step["outcome"] != "done":
                problems.append(f"{account}: {step['action']} ended as '{step['outcome']}'")
        for event in (*at_sign_in, "sign_out"):
            expected[account, event] += 1
        for action in (a["action"] for a in session["actions"]):
            if excuses[action]:
                excuses[action] -= 1
                continue
            for event in events[action]:
                expected[account, event] += 1
    return expected, problems


def compare_applications(expected, seen):
    return [f"{account}: {event} scheduled {expected[account, event]} times, recorded {seen[account, event]}"
            for account, event in sorted(set(expected) | set(seen)) if expected[account, event] != seen[account, event]]


def planned_files(sessions, operation):
    return {(s["account"].lower(), f["share"], f["path"]) for s in sessions for f in s["files"] if f["operation"] == operation}


class FileActivity:
    def __init__(self, sessions, events):
        self.people = {s["account"].lower() for s in sessions}
        self.planned_reads, self.planned_writes = planned_files(sessions, "read"), planned_files(sessions, "write")
        self.planned_shares = {(a, s) for a, s, _ in self.planned_reads | self.planned_writes}
        self.planned_folders = {(a, s, "") for a, s in self.planned_shares}
        for account, share, path in self.planned_reads | self.planned_writes:
            parts = path.split("/")[:-1]
            self.planned_folders |= {(account, share, "/".join(parts[:n + 1])) for n in range(len(parts))}
        self.logons, self.shares, self.reads, self.writes, self.unscheduled = set(), set(), set(), set(), set()
        self.refused = 0
        for event in events:
            account = event["account"].lower()
            if event["id"] == 4624:
                if event["logon_type"] in INTERACTIVE and not WINDOWS_SESSIONS.fullmatch(account):
                    self.logons.add(account)
                continue
            share = event["share"]
            if share == "IPC$":
                continue
            self.refused += not event["success"]
            if event["id"] == 5145:
                self.file_access(event, (account, share, event["path"].replace("\\", "/")))
                continue
            if event["success"]:
                self.shares.add((account, share))
            if (account, share) not in self.planned_shares:
                self.unscheduled.add(f"{account}: opened share {share}")

    def file_access(self, event, key):
        account, share, path = key
        read, change, remove = (bool(event["access"] & mask) for mask in (READ_DATA, CHANGE_DATA, REMOVE))
        permissions = bool(event["access"] & CHANGE_PERMISSIONS)
        if event["kind"] == "folder" and not (change or remove or permissions) and (account, share, path.strip("/")) in self.planned_folders:
            return
        if permissions:
            self.unscheduled.add(f"{account}: asked to change permissions on {share}/{path}")
        if remove:
            self.unscheduled.add(f"{account}: asked to delete {share}/{path}")
        if change and key not in self.planned_writes:
            self.unscheduled.add(f"{account}: wrote to {share}/{path}")
        if read and key not in self.planned_reads | self.planned_writes:
            self.unscheduled.add(f"{account}: read {share}/{path}")
        if event["success"] and event["kind"] == "file":
            if change:
                self.writes.add(key)
            elif read and key not in self.planned_writes:
                self.reads.add(key)

    def problems(self):
        missing = [f"{a}: no interactive logon (4624)" for a in self.people - self.logons]
        missing += [f"{a}: share {s} was not opened (5140)" for a, s in self.planned_shares - self.shares]
        missing += [f"{a}: no read of {s}/{p} (5145)" for a, s, p in self.planned_reads - self.reads]
        missing += [f"{a}: no write to {s}/{p} (5145)" for a, s, p in self.planned_writes - self.writes]
        strangers = [f"{a}: logged on without being scheduled" for a in self.logons - self.people]
        return sorted(missing + strangers + [f"unscheduled: {text}" for text in self.unscheduled])


def table(title, rows):
    lines = [f"### {title}", "", "| Measure | Scheduled | Recorded by the system |", "|---|---|---|"]
    return "\n".join(lines + [f"| {name} | {planned:,} | {found:,} |" for name, planned, found in rows]) + "\n"


def total(counter, name):
    return sum(count for (_, event), count in counter.items() if event == name)


def application_report(channel, sessions, performed, expected, seen):
    names = sorted({event for _, event in set(expected) | set(seen)})
    rows = [("People", len(sessions), len({account for account, _ in seen}))]
    rows += [(name.replace("_", " "), total(expected, name), total(seen, name)) for name in names]
    outcomes = collections.Counter(p["outcome"] for p in performed if p["action"] not in ("sign_in", "sign_out"))
    empty = outcomes["nothing to do"]
    note = f"\nOf {sum(len(s['actions']) for s in sessions)} scheduled actions, {outcomes['done']} were carried out"
    note += f" and {empty} found an empty worklist, which the table leaves out." if empty else "."
    if channel == "loan-system":
        note += " The loan system does not record which pages are viewed, so viewing actions are proven only by the agent's own record."
    return table(TITLES[channel], rows) + note + "\n"


def files_report(activity, events):
    rows = [("People who logged on interactively (4624)", len(activity.people), len(activity.logons)),
            ("Shares opened, per person (5140)", len(activity.planned_shares), len(activity.shares)),
            ("Documents read, per person (5145)", len(activity.planned_reads), len(activity.reads)),
            ("Documents written, per person (5145)", len(activity.planned_writes), len(activity.writes)),
            ("Anything not scheduled", 0, len(activity.unscheduled) + len(activity.logons - activity.people))]
    count = collections.Counter(e["id"] for e in events if e["account"].lower() in activity.people)
    return table("Windows file server", rows) + (
        f"\nRaw events from these people: {count[4624]:,} logons (4624), {count[5140]:,} share accesses (5140) and "
        f"{count[5145]:,} file access checks (5145). {activity.refused:,} requests were refused. Windows records several events for "
        "one file operation, so a document counts once per person however often it is opened.\n")


def parse_args(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("channel", choices=["loan-system", "back-office", "files"])
    parser.add_argument("--plan", required=True)
    parser.add_argument("--performed")
    parser.add_argument("--audit")
    parser.add_argument("--log")
    parser.add_argument("--events")
    parser.add_argument("--report", type=Path)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    sessions = read_lines(args.plan)
    if not sessions:
        print("error: the plan has no sessions", file=sys.stderr)
        return 1
    if args.channel == "files":
        events = read_lines(args.events)
        activity = FileActivity(sessions, events)
        problems = activity.problems()
        report = files_report(activity, events)
    else:
        performed = read_lines(args.performed)
        if args.channel == "loan-system":
            seen = loan_system_telemetry(args.audit, args.log)
            expected, problems = application_expectation(sessions, performed, LOAN_SYSTEM_EVENTS, "account", ("sign_in", "auth.login"))
        else:
            seen = back_office_telemetry(args.log)
            expected, problems = application_expectation(sessions, performed, BACK_OFFICE_EVENTS, "upn")
        problems += compare_applications(expected, seen)
        report = application_report(args.channel, sessions, performed, expected, seen)
    if args.report:
        args.report.write_text(report, encoding="utf-8", newline="\n")
    print(report)
    for problem in problems:
        print(f"mismatch: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
