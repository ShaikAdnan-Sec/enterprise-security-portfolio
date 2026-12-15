import argparse
import datetime as dt
import os
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

MSSQL_CONF = """[network]
tlscert = /var/opt/mssql/tls/server.crt
tlskey = /var/opt/mssql/tls/server.key
tlsprotocols = 1.2
forceencryption = 1

[memory]
memorylimitmb = 2048
"""


def issue(hostnames: list[str], days: int = 397) -> tuple[bytes, bytes]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    now = dt.datetime.now(dt.UTC)
    name = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, hostnames[0]),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Sendera Microlend Sdn Bhd"),
        x509.NameAttribute(NameOID.COUNTRY_NAME, "MY"),
    ])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=days))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in hostnames]), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=True, content_commitment=False, data_encipherment=False,
                                     key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(key, hashes.SHA256())
    )
    pem_key = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return cert.public_bytes(serialization.Encoding.PEM), pem_key


def write(path: Path, content: bytes | str, mode: int, owner: int | None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode() if isinstance(content, str) else content
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(path, mode)
    if owner is not None:
        os.chown(path.parent, owner, owner)
        os.chown(path, owner, owner)


def main() -> int:
    parser = argparse.ArgumentParser(description="Issue the SQL Server TLS certificate and configuration for the loan system stack")
    parser.add_argument("--server", type=Path, default=Path("/sqlserver"), help="the SQL Server data volume")
    parser.add_argument("--public", type=Path, default=Path("/certs"), help="where clients read the server certificate")
    parser.add_argument("--hostname", action="append", default=None)
    parser.add_argument("--owner", type=int, default=10001, help="uid that SQL Server and the clients run as")
    args = parser.parse_args()
    owner = args.owner if os.geteuid() == 0 else None
    if owner is not None:
        for folder in (args.server, args.public):
            folder.mkdir(parents=True, exist_ok=True)
            os.chown(folder, owner, owner)
    hostnames = args.hostname or ["sqlserver", "lms01-db.sendera.local"]
    cert_path = args.server / "tls" / "server.crt"
    if cert_path.exists() and (args.public / "sqlserver.crt").exists():
        print("certificate already issued")
        return 0
    cert, key = issue(hostnames)
    write(args.server / "tls" / "server.key", key, 0o600, owner)
    write(cert_path, cert, 0o644, owner)
    write(args.server / "mssql.conf", MSSQL_CONF, 0o644, owner)
    write(args.public / "sqlserver.crt", cert, 0o644, owner)
    print(f"issued certificate for {', '.join(hostnames)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
