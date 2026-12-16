import argparse
import csv
import datetime as dt
import json
import os
import random
import secrets
import string
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from .calendar import business_days_before

ROLES = {"SET": "Settlement.Prepare", "EFN": "Settlement.Approve", "ECP": "Settlement.Compliance", "EIT": "Settlement.Administer"}
STAFF_NAMESPACE = uuid.UUID("6f1b6a52-0d0c-4b0e-9a5e-0e5d1f0c7a11")
CLOSED_ACCOUNT_MERCHANT = "EU00137"
SCALES = {"small": 900, "standard": 9000}

COUNTRIES = {"NL": 46, "DE": 28, "FR": 24, "IT": 18, "ES": 16, "BE": 10, "AT": 7, "PT": 6, "IE": 5, "LU": 2}
LEGAL = {"NL": "B.V.", "DE": "GmbH", "FR": "SARL", "IT": "S.r.l.", "ES": "S.L.", "BE": "BV", "AT": "GmbH", "PT": "Lda", "IE": "Ltd", "LU": "S.à r.l."}
WORDS = {
    "NL": (["Gouden", "Blauwe", "Oude", "Witte", "Groene", "Drie"], ["Molen", "Tulp", "Haven", "Gracht", "Lepel", "Fiets"]),
    "DE": (["Alte", "Neue", "Goldene", "Kleine", "Grüne"], ["Mühle", "Brücke", "Krone", "Linde", "Laterne"]),
    "FR": (["Petit", "Grand", "Vieux", "Bel"], ["Marché", "Jardin", "Comptoir", "Atelier", "Phare"]),
    "IT": (["Antica", "Nuova", "Bella", "Piccola"], ["Bottega", "Trattoria", "Cantina", "Galleria", "Piazza"]),
    "ES": (["Nueva", "Vieja", "Gran", "Alta"], ["Taberna", "Plaza", "Huerta", "Librería", "Marina"]),
    "BE": (["Oude", "Nieuwe", "Gouden"], ["Markt", "Kroon", "Brug", "Toren"]),
    "AT": (["Alte", "Goldene", "Wiener"], ["Post", "Gams", "Stube", "Krone"]),
    "PT": (["Nova", "Velha", "Boa"], ["Tasca", "Ribeira", "Praça", "Adega"]),
    "IE": (["Old", "Green", "Silver"], ["Harbour", "Lantern", "Mill", "Quay"]),
    "LU": (["Alt", "Neit"], ["Haus", "Café"]),
}
TRADES = ["Hotel", "Café", "Museum Shop", "Bike Tours", "Design", "Books", "Ceramics", "Chocolate", "Outdoor", "Watches", "Leather", "Wine"]
MERCHANT_FIELDS = ["code", "name", "country", "iban", "fee_bps", "fee_per_sale", "onboarded"]


@dataclass(frozen=True)
class Merchant:
    code: str
    name: str
    country: str
    iban: str
    fee_bps: int
    fee_per_sale: str
    onboarded: str
    weight: float


def digits(rng: random.Random, count: int) -> str:
    return "".join(rng.choice(string.digits) for _ in range(count))


def check_digits(country: str, bban: str) -> str:
    number = "".join(str(int(c, 36)) for c in f"{bban}{country}00")
    return f"{98 - int(number) % 97:02d}"


def make_iban(rng: random.Random, country: str, closed: bool = False) -> str:
    shapes = {"NL": ("XXLB", 10), "IE": ("XXLB999999", 8), "DE": ("99999999", 10), "FR": ("9999999999", 13), "IT": ("X9999999999", 12), "ES": ("99999999", 12),
              "BE": ("999", 9), "AT": ("99999", 11), "PT": ("99999999", 13), "LU": ("999", 13)}
    prefix, length = shapes[country]
    while True:
        account = digits(rng, length)
        if closed:
            account = account[:-3] + "404"
        if account.endswith("404") == closed:
            return f"{country}{check_digits(country, prefix + account)}{prefix}{account}"


def merchants(rng: random.Random, first_day: dt.date) -> list[Merchant]:
    result = []
    names: set[str] = set()
    countries = [c for c, n in COUNTRIES.items() for _ in range(n)]
    rng.shuffle(countries)
    for number, country in enumerate(countries, 1):
        code = f"EU{number:05d}"
        while True:
            first, second = (rng.choice(words) for words in WORDS[country])
            name = f"{first} {second} {rng.choice(TRADES)} {LEGAL[country]}"
            if name not in names:
                names.add(name)
                break
        onboarded = first_day - dt.timedelta(days=rng.randint(20, 1500))
        result.append(Merchant(code, name, country, make_iban(rng, country, code == CLOSED_ACCOUNT_MERCHANT), rng.choice([95, 110, 125, 140, 165, 190]),
                               rng.choice(["0.10", "0.15", "0.20", "0.25"]), onboarded.isoformat(), rng.lognormvariate(0, 1.1)))
    return result


def capture_file(rng: random.Random, day: dt.date, book: list[Merchant], lines: int) -> str:
    rows = []
    weights = [m.weight for m in book]
    for sequence in range(1, max(1, round(rng.gauss(lines, lines * 0.12))) + 1):
        merchant = rng.choices(book, weights)[0]
        currency = rng.choices(["MYR", "SGD"], [62, 38])[0]
        kind = rng.choices(["SALE", "REFUND", "CHARGEBACK"], [968, 30, 2])[0]
        amount = min(90_000.0, max(4.0, rng.lognormvariate(5.2 if currency == "MYR" else 4.0, 0.9)))
        rows.append((f"OPX{day:%y%m%d}-{sequence:07d}", merchant.code, kind, currency, round(amount * 100)))
    body = [f"D,{ref},{code},{kind},{currency},{cents // 100}.{cents % 100:02d}" for ref, code, kind, currency, cents in rows]
    total = sum(r[4] for r in rows)
    return "\n".join([f"H,ORVESSAPAY,{day.isoformat()}", *body, f"T,{len(rows)},{total // 100}.{total % 100:02d}"]) + "\n"


def rate_rows(rng: random.Random, days: list[dt.date], settled: int) -> list[dict]:
    myr, sgd = 0.2105, 0.6690
    rows = []
    for index, day in enumerate(days):
        myr *= 1 + rng.gauss(0, 0.003)
        sgd *= 1 + rng.gauss(0, 0.002)
        rows.append({"business_date": day.isoformat(), "myr": f"{myr:.6f}", "sgd": f"{sgd:.6f}", "settled": "yes" if index < settled else "no"})
    return rows


def staff(workforce: Path, first_day: dt.date) -> list[dict]:
    plan = json.loads((workforce / "directory_plan.json").read_text(encoding="utf-8"))
    accounts = {u["employee_id"]: u for u in plan["accounts"] if u["employee_id"].startswith("OEU")}
    rows = []
    with open(workforce / "hr_employees.csv", newline="", encoding="utf-8") as f:
        for person in csv.DictReader(f):
            if person["entity"] != "europe":
                continue
            rows.append({
                "id": str(uuid.uuid5(STAFF_NAMESPACE, person["employee_id"])),
                "username": accounts[person["employee_id"]]["upn"].lower(),
                "name": person["display_name"], "given_name": person["given_name"], "family_name": person["family_name"],
                "role": ROLES.get(person["department_code"], ""),
                "active": "true" if person["status"] == "Active" else "false",
                "history": "true" if person["status"] == "Active" and person["hire_date"] < first_day.isoformat() else "false",
            })
    return rows


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def realm(people: list[dict], passwords: dict[str, str], client_secret: str, origin: str) -> dict:
    return {
        "realm": "orvessa-europe", "displayName": "Orvessa Europe B.V.", "enabled": True, "sslRequired": "all", "registrationAllowed": False,
        "resetPasswordAllowed": False, "bruteForceProtected": True, "failureFactor": 5, "maxFailureWaitSeconds": 900, "waitIncrementSeconds": 900,
        "ssoSessionIdleTimeout": 1800, "ssoSessionMaxLifespan": 28800, "eventsEnabled": True, "adminEventsEnabled": True,
        "passwordPolicy": "length(12) and notUsername",
        "roles": {"client": {"settlement": [{"name": r} for r in ROLES.values()]}},
        "clients": [{
            "clientId": "settlement", "name": "Settlement service", "enabled": True, "protocol": "openid-connect", "publicClient": False, "secret": client_secret,
            "standardFlowEnabled": True, "directAccessGrantsEnabled": False, "serviceAccountsEnabled": False, "fullScopeAllowed": True,
            "redirectUris": [f"{origin}/signin-oidc"], "webOrigins": [],
            "attributes": {"pkce.code.challenge.method": "S256", "post.logout.redirect.uris": f"{origin}/signout-callback-oidc"},
            "defaultClientScopes": ["basic", "profile"], "optionalClientScopes": [],
            "protocolMappers": [{
                "name": "application roles", "protocol": "openid-connect", "protocolMapper": "oidc-usermodel-client-role-mapper",
                "config": {"usermodel.clientRoleMapping.clientId": "settlement", "claim.name": "roles", "multivalued": "true", "jsonType.label": "String",
                           "id.token.claim": "true", "access.token.claim": "false", "userinfo.token.claim": "false"},
            }],
        }],
        "users": [{
            "id": p["id"], "username": p["username"], "email": p["username"], "emailVerified": True, "enabled": p["active"] == "true",
            "firstName": p["given_name"], "lastName": p["family_name"],
            "credentials": [{"type": "password", "value": passwords[p["username"]], "temporary": False}],
            "clientRoles": {"settlement": [p["role"]]} if p["role"] else {},
        } for p in people],
    }


def generate(workforce: Path, out: Path, seed: int, scale: str, today: dt.date, history: int = 25, open_days: int = 5) -> list[dict]:
    rng = random.Random(seed)
    days = business_days_before(today, history + open_days)
    book = merchants(rng, days[0])
    people = staff(workforce, days[0])
    write_csv(out / "onboarding" / "merchants.csv", [m.__dict__ for m in book], MERCHANT_FIELDS)
    write_csv(out / "onboarding" / "rates.csv", rate_rows(rng, days[:-1], history), ["business_date", "myr", "sgd", "settled"])
    write_csv(out / "onboarding" / "staff.csv", people, ["id", "username", "role", "active", "history"])
    (out / "captures").mkdir(parents=True, exist_ok=True)
    for day in days:
        (out / "captures" / f"{day.isoformat()}.csv").write_text(capture_file(rng, day, book, SCALES[scale]), encoding="utf-8", newline="\n")
    return people


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate European merchants, OrvessaPay capture files, exchange rates and the staff list")
    parser.add_argument("--workforce", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=int(os.environ.get("DATA_SEED") or 1))
    parser.add_argument("--scale", choices=sorted(SCALES), default=os.environ.get("DATA_SCALE") or "small")
    parser.add_argument("--realm", type=Path, help="also write the local sign-in realm here")
    parser.add_argument("--credentials", type=Path, help="write each person's generated password here")
    parser.add_argument("--origin", default="https://localhost:8443")
    args = parser.parse_args()
    if args.realm and args.realm.exists():
        print("data already generated")
        return 0
    people = generate(args.workforce, args.out, args.seed, args.scale, dt.datetime.now(dt.UTC).date())
    if args.realm:
        passwords = {p["username"]: secrets.token_urlsafe(15) for p in people}
        write_csv(args.credentials, [p | {"password": passwords[p["username"]]} for p in people], ["username", "password", "name", "role", "active"])
        args.realm.parent.mkdir(parents=True, exist_ok=True)
        args.realm.write_text(json.dumps(realm(people, passwords, os.environ["OIDC_CLIENT_SECRET"], args.origin), indent=1), encoding="utf-8")
    print(f"generated {sum(COUNTRIES.values())} merchants and {len(people)} staff")
    return 0


if __name__ == "__main__":
    sys.exit(main())
