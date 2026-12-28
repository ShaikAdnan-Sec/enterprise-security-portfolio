import os
import socket
import ssl
import sys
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


def gateway(host, path, timeout=20):
    context = ssl.create_default_context(cadata=BUILT["authority"])
    with socket.create_connection((BUILT["balancer_address"], 443), timeout=timeout) as plain:
        with context.wrap_socket(plain, server_hostname=host) as secured:
            secured.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: orvessa-lab-live-check/1\r\nConnection: close\r\n\r\n".encode())
            answer = b""
            while chunk := secured.recv(4096):
                answer += chunk
    return int(answer.split(b" ", 2)[1])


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


