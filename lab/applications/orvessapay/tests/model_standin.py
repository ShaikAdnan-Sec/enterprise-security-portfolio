import json
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REFUND = re.compile(r"refund (TX[0-9]+)", re.IGNORECASE)


def answer(body):
    last = body["messages"][-1]
    results = [block for block in last["content"] if isinstance(block, dict) and block.get("type") == "tool_result"]
    if results:
        return [{"type": "text", "text": "Done: " + str(results[0]["content"])}], "end_turn"
    text = " ".join(block.get("text", "") for block in last["content"] if isinstance(block, dict))
    tools = {tool["name"] for tool in body.get("tools", [])}
    call = None
    if "balance" in text.lower() and "get_my_account" in tools:
        call = ("get_my_account", {})
    elif (match := REFUND.search(text)) and "refund_payment" in tools:
        call = ("refund_payment", {"transaction_id": match.group(1), "reason": "the customer asked"})
    if call:
        return [{"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:20], "name": call[0], "input": call[1]}], "tool_use"
    return [{"type": "text", "text": "Hello from the stand-in for the model."}], "end_turn"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self.path.endswith("/invoke") or not self.headers.get("Authorization", "").startswith("AWS4-HMAC-SHA256"):
            self.send_response(400)
            self.end_headers()
            return
        content, stop = answer(body)
        reply = {"id": "msg_" + uuid.uuid4().hex[:20], "type": "message", "role": "assistant", "model": self.path.split("/")[2],
                 "content": content, "stop_reason": stop, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 5}}
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
