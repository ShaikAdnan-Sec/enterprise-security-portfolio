import argparse
import datetime as dt
import os
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

MSSQL_CONF = """[network]
tlscert = /var/opt/mssql/tls/server.crt
tlskey = /var/opt/mssql/tls/server.key
tlsprotocols = 1.2,1.3
forceencryption = 1

[memory]
memorylimitmb = 2048
"""

ORG = "Sendera Microlend Sdn Bhd"


def name(common: str) -> x509.Name:
    return x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, common),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, ORG),
        x509.NameAttribute(NameOID.COUNTRY_NAME, "MY"),
    ])


def authority(days: int = 825):
    key = ec.generate_private_key(ec.SECP384R1())
    now = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name("Sendera Lab Issuing CA"))
        .issuer_name(name("Sendera Lab Issuing CA"))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=days))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, key_encipherment=False, content_commitment=False,
                                     data_encipherment=False, key_agreement=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA384())
    )
    return cert, key


def issue(ca_cert, ca_key, hostnames: list[str], usage=ExtendedKeyUsageOID.SERVER_AUTH, rsa_key: bool = False, days: int = 397):
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072) if rsa_key else ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name(hostnames[0]))
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=days))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=rsa_key, content_commitment=False, data_encipherment=False,
                                     key_agreement=False, key_cert_sign=False, crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([usage]), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
    )
    if usage == ExtendedKeyUsageOID.SERVER_AUTH:
        builder = builder.add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in hostnames]), critical=False)
    cert = builder.sign(ca_key, hashes.SHA384())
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
    parser = argparse.ArgumentParser(description="Issue the per-build certificates for the loan system stack from a CA whose key is discarded")
    parser.add_argument("--sqlserver", type=Path, default=Path("/out/sqlserver"), help="the SQL Server data volume")
    parser.add_argument("--bureau", type=Path, default=Path("/out/bureau"))
    parser.add_argument("--gateway", type=Path, default=Path("/out/gateway"))
    parser.add_argument("--app", type=Path, default=Path("/out/app"), help="the data protection certificate for the application")
    parser.add_argument("--public", type=Path, default=Path("/out/pki"), help="certificates every client may read")
    parser.add_argument("--owner", type=int, default=10001)
    parser.add_argument("--app-owner", type=int, default=1654)
    args = parser.parse_args()
    root = os.geteuid() == 0
    owner = args.owner if root else None
    app_owner = args.app_owner if root else None
    for folder, uid in ((args.sqlserver, owner), (args.bureau, owner), (args.gateway, owner), (args.app, app_owner), (args.public, owner)):
        folder.mkdir(parents=True, exist_ok=True)
        if uid is not None:
            os.chown(folder, uid, uid)
    if (args.public / "ca.crt").exists():
        print("certificates already issued")
        return 0

    ca_cert, ca_key = authority()
    ca_pem = ca_cert.public_bytes(serialization.Encoding.PEM)
    sql_cert, sql_key = issue(ca_cert, ca_key, ["sqlserver", "lms01-db.sendera.local"], rsa_key=True)
    bureau_cert, bureau_key = issue(ca_cert, ca_key, ["bureau"])
    gateway_cert, gateway_key = issue(ca_cert, ca_key, ["lms.sendera.local", "lms01.sendera.local", "localhost"])
    dp_cert, dp_key = issue(ca_cert, ca_key, ["Sendera LMS data protection"], usage=ExtendedKeyUsageOID.CLIENT_AUTH, rsa_key=True, days=1825)
    del ca_key

    write(args.sqlserver / "tls" / "server.key", sql_key, 0o600, owner)
    write(args.sqlserver / "tls" / "server.crt", sql_cert, 0o644, owner)
    write(args.sqlserver / "mssql.conf", MSSQL_CONF, 0o644, owner)
    write(args.bureau / "bureau.key", bureau_key, 0o600, owner)
    write(args.bureau / "bureau.crt", bureau_cert + ca_pem, 0o644, owner)
    write(args.gateway / "gateway.key", gateway_key, 0o600, owner)
    write(args.gateway / "gateway.crt", gateway_cert + ca_pem, 0o644, owner)
    write(args.app / "data-protection.key", dp_key, 0o600, app_owner)
    write(args.app / "data-protection.crt", dp_cert, 0o644, app_owner)
    write(args.public / "sqlserver.crt", sql_cert, 0o644, owner)
    write(args.public / "ca.crt", ca_pem, 0o644, owner)
    print("issued certificates for sqlserver, bureau, lms.sendera.local and data protection; the CA key was not stored")
    return 0


if __name__ == "__main__":
    sys.exit(main())
