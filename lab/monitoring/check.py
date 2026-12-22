import argparse
import base64
import http.client
import json
import socket
import ssl
import sys
import time
import urllib.parse
from pathlib import Path

HOST = "kibana.orvessa.example"


class Refused(Exception):
    pass


class Named(http.client.HTTPSConnection):
    def __init__(self, address, port, authority):
        super().__init__(HOST, port, timeout=30, context=ssl.create_default_context(cadata=authority))
        self.address = address

    def connect(self):
        self.sock = self._context.wrap_socket(socket.create_connection((self.address, self.port), self.timeout), server_hostname=HOST)


def ask(target, method, path, body=None):
    connection = Named(target["public_address"], target.get("port", 443), target["authority"])
    try:
        credentials = base64.b64encode(f"elastic:{target['elastic_password']}".encode()).decode()
        connection.request(method, path, json.dumps(body) if body is not None else None,
                           {"Authorization": f"Basic {credentials}", "kbn-xsrf": "check", "x-elastic-internal-origin": "Kibana", "Content-Type": "application/json"})
        answer = connection.getresponse()
        return answer.status, answer.read().decode("utf-8", "replace")
    finally:
        connection.close()


def search(target, dataset, body):
    path = f"/api/console/proxy?method=POST&path={urllib.parse.quote(f'logs-{dataset}-*/_search', safe='')}"
    status, text = ask(target, "POST", path, body)
    if status != 200:
        raise Refused(f"Kibana answered {status}: {text[:200]}")
    return json.loads(text).get("hits", {"total": {"value": 0}, "hits": []})


def happened_since(moment):
    return {"bool": {"filter": [{"range": {"@timestamp": {"gte": moment}}}], "must_not": [{"exists": {"field": "error.message"}}]}}


def arrived(target, dataset, deadline, query, wait=10):
    shown = ""
    while True:
        try:
            total = search(target, dataset, {"size": 0, "track_total_hits": True, "query": query})["total"]["value"]
        except (Refused, OSError, http.client.HTTPException, ValueError) as error:
            total = 0
            if str(error) != shown:
                shown = str(error)
                print(f"{dataset}: {shown}", file=sys.stderr, flush=True)
        if total or time.monotonic() > deadline:
            return total
        time.sleep(wait)


def main():
    parser = argparse.ArgumentParser(description="Wait until each kind of log about something that happened after a given moment has reached Elastic Security")
    parser.add_argument("--target", required=True, help="JSON file with the address, authority and password")
    parser.add_argument("--minutes", type=float, default=10, help="How long to wait for all of them together")
    parser.add_argument("--since", required=True, help="Count only what happened at or after this moment, as 2026-01-31T12:00:00Z")
    parser.add_argument("datasets", nargs="+")
    args = parser.parse_args()
    target = json.loads(Path(args.target).read_text(encoding="utf-8"))
    missing, deadline = [], time.monotonic() + args.minutes * 60
    for dataset in args.datasets:
        total = arrived(target, dataset, deadline, happened_since(args.since))
        print(f"{dataset}: {total} records since {args.since}", flush=True)
        if not total:
            missing.append(dataset)
    if missing:
        print("error: nothing arrived for " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
