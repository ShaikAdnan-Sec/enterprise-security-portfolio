import os
import random
import socket
import ssl
import struct
import sys
import zlib
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import switch

BUILT = switch.outputs()
PRODUCTION = os.environ[f"TF_VAR_{switch.ACCOUNT}_account_id"]
SECURITY = os.environ["TF_VAR_security_account_id"]


def aws(account, *arguments):
    return switch.aws(list(arguments), env=switch.assume(account, "build"))


def gateway(host, path, method="GET", body=b"", content_type=None, timeout=20):
    context = ssl.create_default_context(cadata=BUILT["authority"])
    headers = f"{method} {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: orvessa-lab-live-check/1\r\nConnection: close\r\n"
    if body:
        headers += f"Content-Type: {content_type}\r\nContent-Length: {len(body)}\r\n"
    with socket.create_connection((BUILT["balancer_address"], 443), timeout=timeout) as plain:
        with context.wrap_socket(plain, server_hostname=host) as secured:
            secured.sendall(headers.encode() + b"\r\n" + body)
            answer = b""
            while chunk := secured.recv(4096):
                answer += chunk
    return int(answer.split(b" ", 2)[1])


def png(seed, side=96):
    pixels = random.Random(seed).randbytes(side * side * 3)
    rows = b"".join(b"\x00" + pixels[row * side * 3:(row + 1) * side * 3] for row in range(side))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


def pdf(lines=180):
    text = "\n".join(f"BT /F1 3.5 Tf 40 {800 - 4 * line} Td (Specimen identity document for testing only, line {line}) Tj ET" for line in range(lines)).encode()
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length %d >>\nstream\n" % len(text) + text + b"\nendstream", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    document, offsets = b"%PDF-1.7\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(document))
        document += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    table = len(document)
    document += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return document + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table)


def multipart(name, content, content_type, boundary="orvessa-lab-live-check"):
    return (f"--{boundary}\r\nContent-Disposition: form-data; name=\"document_type\"\r\n\r\nMyKad\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: {content_type}\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def anonymous(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


def bucket(name, query="?list-type=2&max-keys=5"):
    return anonymous(f"https://{BUILT['documents'][name]}.s3.{switch.REGION}.amazonaws.com/{query}")


def cluster_endpoint():
    address = aws(PRODUCTION, "eks", "describe-cluster", "--name", BUILT["cluster_name"])["cluster"]["endpoint"]
    return address.removeprefix("https://")


def reachable(host, timeout=10):
    try:
        with socket.create_connection((host, 443), timeout=timeout):
            return True
    except OSError:
        return False


