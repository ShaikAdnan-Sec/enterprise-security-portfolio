import hashlib
import hmac
import json
import os
import re
import ssl
import sys
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MYKAD = re.compile(r"^\d{6}-\d{2}-\d{4}$")
GRADES = [(780, "A1"), (740, "A2"), (700, "B1"), (660, "B2"), (620, "C1"), (580, "C2"), (540, "D1"), (0, "D2")]


def grade(score: int) -> str:
    return next(g for floor, g in GRADES if score >= floor)


def report(seed: bytes, mykad: str) -> dict:
    digest = hmac.new(seed, mykad.encode(), hashlib.sha256).digest()
    roll = int.from_bytes(digest[:4], "big") / 2**32
    score = int(520 + roll ** 0.7 * 320)
    facilities = digest[4] % 4
    arrears = 0 if score >= 640 else digest[5] % 4
    commitments = facilities * (150 + digest[6] * 3)
    return {
        "report_id": "CRA-" + digest[8:14].hex().upper(),
        "score": score,
        "grade": grade(score),
        "open_facilities": facilities,
        "monthly_commitments": round(float(commitments), 2),
        "worst_arrears_months": arrears,
        "enquiries_12m": digest[7] % 5,
        "special_attention": score < 560 and digest[9] % 3 == 0,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "bureau"
    sys_version = ""
    timeout = 15

    def setup(self):
        self.request.settimeout(self.timeout)
        self.request.do_handshake()
        super().setup()

    def log_message(self, format, *args):
        return

    def _send(self, status: HTTPStatus, body: dict) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _log(self, status: int, **fields) -> None:
        print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "service": "bureau",
                          "client": self.client_address[0], "path": self.path, "status": status, **fields}), flush=True)

    def do_GET(self):
        if self.path == "/healthz":
            self._send(HTTPStatus.OK, {"status": "ok"})
            return
        self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self):
        if self.path != "/v1/reports":
            self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        auth = self.headers.get("Authorization", "")
        if not hmac.compare_digest(auth.encode(), f"Bearer {self.server.api_key}".encode()):
            self._log(401, reason="bad_credentials")
            self._send(HTTPStatus.UNAUTHORIZED, {"error": "invalid credentials"})
            return
        if self.headers.get("Content-Length") is None:
            self._send(HTTPStatus.LENGTH_REQUIRED, {"error": "content length required"})
            return
        length = int(self.headers["Content-Length"])
        if length <= 0 or length > 4096:
            self._send(HTTPStatus.BAD_REQUEST, {"error": "invalid body"})
            return
        try:
            body = json.loads(self.rfile.read(length))
        except json.JSONDecodeError:
            self._send(HTTPStatus.BAD_REQUEST, {"error": "invalid json"})
            return
        mykad = str(body.get("mykad", ""))
        consent = str(body.get("consent_reference", ""))
        if not MYKAD.match(mykad) or not consent:
            self._send(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "mykad and consent_reference are required"})
            return
        result = report(self.server.seed, mykad)
        self._log(200, report_id=result["report_id"], consent=consent)
        self._send(HTTPStatus.OK, result)


def main() -> int:
    api_key = os.environ["BUREAU_API_KEY"]
    seed = os.environ["BUREAU_SEED"].encode()
    server = ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8443"))), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(os.environ.get("BUREAU_CERT", "/tls/bureau.crt"), os.environ.get("BUREAU_KEY", "/tls/bureau.key"))
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    server.daemon_threads = True
    server.api_key = api_key
    server.seed = seed
    print(json.dumps({"service": "bureau", "event": "listening", "port": server.server_address[1]}), flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
