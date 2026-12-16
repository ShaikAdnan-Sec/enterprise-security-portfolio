import argparse
import collections
import csv
import json
import re
import sys
from pathlib import Path

SIGN_IN = re.compile(r"lms\.auth\.login_succeeded user=([^\s{\"]+)")
LOAN_SYSTEM_EVENTS = {
    "draft_application": ["borrower.created", "loan.created"],
    "record_contact": ["collection.action_added"],
    "download_batch": ["disbursement.file_downloaded"],
    "view_borrowers": [],
    "view_loans": [],
    "view_users": [],
}
BACK_OFFICE_EVENTS = {"search_customer": ["customer_search"], "view_customer": ["customer_viewed"]}
TITLES = {"loan-system": "Sendera loan system", "back-office": "OrvessaPay back office"}
SERVICE_ACCOUNTS = {"svc-lms-job"}
READ_DATA = 0x1
WRITE_DATA = 0x2 | 0x4


def read_lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def loan_system_telemetry(audit, log):
    seen = collections.Counter()
    for match in SIGN_IN.finditer(Path(log).read_text(encoding="utf-8")):
        seen[match[1], "sign_in"] += 1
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
            seen[entry.get("actor") or entry.get("username"), event] += 1
    return seen


def application_expectation(sessions, performed, events, identity, at_sign_in=("sign_in",)):
    skipped = collections.Counter((p["session"], p["action"]) for p in performed if p["outcome"] == "nothing to do")
    expected = collections.Counter()
    for session in sessions:
        account = session[identity]
        for event in at_sign_in:
            expected[account, event] += 1
        expected[account, "sign_out"] += 1
        for action in session["actions"]:
            key = (session["id"], action["action"])
            if skipped[key]:
                skipped[key] -= 1
                continue
            for event in events[action["action"]]:
                expected[account, event] += 1
    return expected


def compare_applications(expected, seen):
    return [f"{account}: {event} scheduled {expected[account, event]} times, recorded {seen[account, event]}"
            for account, event in sorted(set(expected) | set(seen)) if expected[account, event] != seen[account, event]]


def file_touches(events):
    reads, writes = set(), set()
    for event in events:
        if event["id"] == 5145 and not event["account"].endswith("$"):
            key = (event["account"].lower(), event["share"], event["path"].replace("\\", "/"))
            if event["access"] & READ_DATA:
                reads.add(key)
            if event["access"] & WRITE_DATA:
                writes.add(key)
    return reads, writes


def planned_files(sessions, operation):
    return {(s["account"].lower(), f["share"], f["path"]) for s in sessions for f in s["files"] if f["operation"] == operation}


def compare_files(sessions, events):
    people = {s["account"].lower() for s in sessions}
    logons = {(e["account"].lower(), e["logon_type"]) for e in events if e["id"] == 4624}
    shares = {(e["account"].lower(), e["share"]) for e in events if e["id"] == 5140 and not e["account"].endswith("$")}
    reads, writes = file_touches(events)
    planned_reads, planned_writes = planned_files(sessions, "read"), planned_files(sessions, "write")
    planned = planned_reads | planned_writes
    problems = [f"{a}: no interactive logon (4624 type 2)" for a in people if (a, 2) not in logons]
    problems += [f"{a}: no share access (5140) for {s}" for a, s in {(a, s) for a, s, _ in planned} - shares]
    problems += [f"{a}: no read of {s}/{p} (5145)" for a, s, p in planned_reads - reads]
    problems += [f"{a}: no write to {s}/{p} (5145)" for a, s, p in planned_writes - writes]
    problems += [f"{a}: unscheduled write to {s}/{p}" for a, s, p in writes - planned_writes]
    problems += [f"{a}: unscheduled access to {s}/{p}" for a, s, p in (reads | writes) - planned]
    problems += [f"{a}: used a share without being scheduled" for a in {a for a, _ in shares} - people]
    return sorted(problems)


def table(title, rows):
    lines = [f"### {title}", "", "| Measure | Scheduled | Recorded by the system |", "|---|---|---|"]
    return "\n".join(lines + [f"| {name} | {planned:,} | {found:,} |" for name, planned, found in rows]) + "\n"


def total(counter, name):
    return sum(count for (_, event), count in counter.items() if event == name)


def application_report(channel, sessions, performed, expected, seen):
    names = sorted({event for _, event in set(expected) | set(seen)})
    rows = [("People", len(sessions), len({account for account, _ in seen}))]
    rows += [(name.replace("_", " "), total(expected, name), total(seen, name)) for name in names]
    actions = sum(p["action"] not in ("sign_in", "sign_out") for p in performed)
    skipped = sum(p["outcome"] == "nothing to do" for p in performed)
    note = f"\n{actions} scheduled actions were carried out."
    if skipped:
        note += f" {skipped} of them found nothing to act on, such as an empty worklist, and are left out of the table."
    if channel == "loan-system":
        note += " The loan system does not record which pages are viewed, so viewing actions are proven only by the agent's own record."
    return table(TITLES[channel], rows) + note + "\n"


def files_report(sessions, events):
    people = {s["account"].lower() for s in sessions}
    mine = [e for e in events if e["account"].lower() in people]
    reads, writes = file_touches(mine)
    interactive = {e["account"].lower() for e in mine if e["id"] == 4624 and e["logon_type"] == 2}
    planned_reads, planned_writes = planned_files(sessions, "read"), planned_files(sessions, "write")
    rows = [("People with an interactive logon (4624 type 2)", len(people), len(interactive)),
            ("Files read, per person (5145)", len(planned_reads), len(reads & planned_reads)),
            ("Files written, per person (5145)", len(planned_writes), len(writes & planned_writes))]
    planned = {(a, s) for a, s, _ in planned_reads | planned_writes}
    shares = {(e["account"].lower(), e["share"]) for e in mine if e["id"] == 5140}
    rows.insert(1, ("Shares opened, per person (5140)", len(planned), len(shares & planned)))
    count = collections.Counter(e["id"] for e in mine)
    return table("Windows file server", rows) + (
        f"\nRaw events from these people: {count[4624]:,} logons (4624), {count[5140]:,} share accesses (5140) and "
        f"{count[5145]:,} file accesses (5145). Windows records several events for one file operation.\n")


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
        problems = compare_files(sessions, events)
        report = files_report(sessions, events)
    else:
        performed = read_lines(args.performed)
        if args.channel == "loan-system":
            seen = loan_system_telemetry(args.audit, args.log)
            expected = application_expectation(sessions, performed, LOAN_SYSTEM_EVENTS, "account", ("sign_in", "auth.login"))
        else:
            seen = back_office_telemetry(args.log)
            expected = application_expectation(sessions, performed, BACK_OFFICE_EVENTS, "upn")
        problems = compare_applications(expected, seen)
        report = application_report(args.channel, sessions, performed, expected, seen)
    if args.report:
        args.report.write_text(report, encoding="utf-8", newline="\n")
    print(report)
    for problem in problems:
        print(f"mismatch: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
