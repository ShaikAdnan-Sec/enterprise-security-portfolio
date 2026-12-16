import datetime as dt
import os
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

OUT = Path(os.environ.get("PKI_OUT", "/out"))
SQL_UID = 10001
APP_UID = 1654
KEYCLOAK_UID = 1000
AZURITE_UID = 10002
GATEWAY_UID = 10003

MSSQL_CONF = """[network]
tlscert = /var/opt/mssql/tls/server.crt
tlskey = /var/opt/mssql/tls/server.key
tlsprotocols = 1.2,1.3
forceencryption = 1

[memory]
memorylimitmb = 2048
"""


def subject(common: str) -> x509.Name:
    return x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, common),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Orvessa Europe B.V."),
        x509.NameAttribute(NameOID.COUNTRY_NAME, "NL"),
    ])


def usage(**enabled) -> x509.KeyUsage:
    names = ["digital_signature", "content_commitment", "key_encipherment", "data_encipherment", "key_agreement", "key_cert_sign", "crl_sign", "encipher_only", "decipher_only"]
    return x509.KeyUsage(**{n: enabled.get(n, False) for n in names})


def build(common: str, public_key, issuer, issuer_key, days: int):
    now = dt.datetime.now(dt.UTC)
    return (x509.CertificateBuilder().subject_name(subject(common)).issuer_name(issuer).public_key(public_key)
            .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(minutes=5)).not_valid_after(now + dt.timedelta(days=days))
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(public_key), critical=False))


def authority():
    key = ec.generate_private_key(ec.SECP384R1())
    name = subject("Orvessa Europe Lab CA")
    cert = (build("Orvessa Europe Lab CA", key.public_key(), name, key, 825)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(usage(key_cert_sign=True, crl_sign=True), critical=True).sign(key, hashes.SHA384()))
    return cert, key


def issue(ca, ca_key, hosts: list[str], rsa_key: bool = False, days: int = 397):
    key = rsa.generate_private_key(65537, 3072) if rsa_key else ec.generate_private_key(ec.SECP256R1())
    cert = (build(hosts[0], key.public_key(), ca.subject, ca_key, days)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(usage(digital_signature=True, key_encipherment=rsa_key), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in hosts]), critical=False).sign(ca_key, hashes.SHA384()))
    return pem(cert), private(key)


def pem(cert) -> bytes:
    return cert.public_bytes(serialization.Encoding.PEM)


def private(key) -> bytes:
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def public(key) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


def write(path: str, content: bytes | str, owner: int, mode: int = 0o600) -> None:
    target = OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content.encode() if isinstance(content, str) else content)
    target.chmod(mode)
    if hasattr(os, "chown"):
        os.chown(target.parent, owner, owner)
        os.chown(target, owner, owner)


def main() -> int:
    if (OUT / "pki" / "ca.crt").exists():
        print("certificates already issued")
        return 0
    ca, ca_key = authority()
    root = pem(ca)
    for folder, owner in {"sqlserver": SQL_UID, "azurite": AZURITE_UID, "pki": APP_UID}.items():
        (OUT / folder).mkdir(parents=True, exist_ok=True)
        if hasattr(os, "chown"):
            os.chown(OUT / folder, owner, owner)

    cert, key = issue(ca, ca_key, ["sqlserver"], rsa_key=True)
    write("sqlserver/tls/server.crt", cert, SQL_UID, 0o644)
    write("sqlserver/tls/server.key", key, SQL_UID)
    write("sqlserver/mssql.conf", MSSQL_CONF, SQL_UID, 0o644)
    write("pki/sqlserver.crt", cert, APP_UID, 0o644)
    for service, owner, hosts in (("keycloak", KEYCLOAK_UID, ["keycloak"]), ("gateway", GATEWAY_UID, ["localhost", "settlement"]), ("azurite-tls", AZURITE_UID, ["azurite"])):
        cert, key = issue(ca, ca_key, hosts)
        write(f"{service}/server.crt", cert + root, owner, 0o644)
        write(f"{service}/server.key", key, owner)
    cert, key = issue(ca, ca_key, ["settlement data protection"], rsa_key=True, days=1825)
    write("app/data-protection.crt", cert, APP_UID, 0o644)
    write("app/data-protection.key", key, APP_UID)
    for folder, name in (("app", "settlement-signing"), ("bank", "bank-signing")):
        key = rsa.generate_private_key(65537, 3072)
        write(f"{folder}/{name}.key", private(key), APP_UID)
        write(f"pki/{name}.pub", public(key), APP_UID, 0o644)
    del ca_key
    write("pki/ca.crt", root, APP_UID, 0o644)
    print("issued service certificates and signing keys; the CA key was not stored")
    return 0


if __name__ == "__main__":
    sys.exit(main())
