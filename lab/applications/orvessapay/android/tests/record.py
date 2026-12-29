import json
import os


def request(flow):
    with open(os.environ["PROXY_RECORD"], "a", encoding="utf-8") as record:
        record.write(json.dumps({"host": flow.request.pretty_host, "path": flow.request.path,
                                 "authorization": flow.request.headers.get("authorization", "")}) + "\n")
