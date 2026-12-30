import argparse
import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDER = HERE / ".lab"
HOSTS = ["siem.orvessa.example", "kibana.orvessa.example"]


def openssl(*arguments):
    subprocess.run([shutil.which("openssl") or "openssl", *arguments], check=True, capture_output=True)


def certificates(folder):
    folder.mkdir(parents=True, exist_ok=True)
    key = ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes"]
    openssl("req", "-x509", *key, "-days", "30", "-subj", "/CN=Orvessa monitoring test authority", "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            "-keyout", str(folder.parent / "ca.key"), "-out", str(folder / "ca.pem"))
    extensions = folder.parent / "extensions"
    extensions.write_text(f"subjectAltName={','.join(f'DNS:{host}' for host in HOSTS)}\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                          "extendedKeyUsage=serverAuth,clientAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n", encoding="utf-8")
    openssl("req", *key, "-subj", f"/CN={HOSTS[0]}", "-keyout", str(folder / "tls.key"), "-out", str(folder.parent / "request"))
    openssl("x509", "-req", "-in", str(folder.parent / "request"), "-CA", str(folder / "ca.pem"), "-CAkey", str(folder.parent / "ca.key"), "-CAcreateserial", "-days", "30",
            "-extfile", str(extensions), "-out", str(folder / "tls.crt"))
    os.chmod(folder / "tls.key", 0o644)


def main():
    parser = argparse.ArgumentParser(description="Create the certificate and passwords of a local monitoring platform")
    parser.add_argument("--heap", default="1g", help="Memory of Elasticsearch")
    parser.add_argument("--port", default="5601", help="Port Kibana answers on")
    args = parser.parse_args()
    certificates(FOLDER / "certificates")
    values = {name: secrets.token_hex(16) for name in ("ELASTIC_PASSWORD", "KIBANA_PASSWORD", "KIBANA_KEY", "SHIPPER_PASSWORD", "ZONE_A_SHIPPER_PASSWORD")}
    (HERE / ".env").write_text("".join(f"{name}={value}\n" for name, value in values.items()) + f"ELASTIC_HEAP={args.heap}\nKIBANA_PORT={args.port}\n", encoding="utf-8")
    authority = (FOLDER / "certificates" / "ca.pem").read_text(encoding="utf-8")
    (FOLDER / "monitoring.json").write_text(json.dumps({"public_address": "127.0.0.1", "port": int(args.port), "elastic_password": values["ELASTIC_PASSWORD"],
                                                        "shipper_password": values["SHIPPER_PASSWORD"], "authority": authority}), encoding="utf-8")
    print("Certificate, passwords and settings written; none of them is in git")


if __name__ == "__main__":
    main()
