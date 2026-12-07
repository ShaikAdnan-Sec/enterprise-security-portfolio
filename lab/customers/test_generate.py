import csv
import datetime as dt
import ipaddress
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import generate


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    out = tmp_path_factory.mktemp("small")
    gen, stats = generate.run("small", str(out))
    tables = {name[:-4]: read(os.path.join(out, name)) for name in os.listdir(out) if name.endswith(".csv")}
    return gen, stats, tables, str(out)


def test_deterministic(data, tmp_path):
    _, _, _, out = data
    generate.run("small", str(tmp_path))
    assert generate.fingerprint(out) == generate.fingerprint(str(tmp_path))


def test_identifiers_are_invalid_by_construction(data):
    _, _, t, _ = data
    for c in t["customers"]:
        if c["country"] == "MY":
            assert re.fullmatch(r"\d{6}-00-\d{4}", c["national_id"])
            assert c["phone"].startswith("+600")
        else:
            assert re.fullmatch(r"[ST]\d{7}[" + generate.SG_INVALID_CHECK + "]", c["national_id"])
            assert c["phone"].startswith("+650")
        assert re.search(r"@example\.(com|net|org)$", c["email"])


def test_card_numbers_are_test_numbers(data):
    gen, _, t, _ = data
    for v in t["card_vault"]:
        assert v["pan"].startswith(gen.m["test_card_bin"])
        assert len(v["pan"]) == 16 and generate.luhn_valid(v["pan"])
    tokens = {c["card_id"]: c for c in t["cards"]}
    for v in t["card_vault"]:
        assert tokens[v["card_id"]]["last4"] == v["pan"][-4:]
    assert all("pan" not in c for c in t["cards"])


def test_ip_addresses_are_documentation_ranges(data):
    gen, _, t, _ = data
    nets = [ipaddress.ip_network(gen.m["networks"][k]) for k in ("customer_ipv4", "ato_ipv4", "stuffing_ipv4", "ipv6_prefix")]
    for row in t["transactions"] + t["auth_events"]:
        if row["ip"]:
            addr = ipaddress.ip_address(row["ip"])
            assert any(addr in n for n in nets), row["ip"]


def test_timestamps_inside_window(data):
    gen, _, t, _ = data
    lo = dt.datetime.combine(gen.start, dt.time()) - generate.LOCAL_OFFSET
    hi = dt.datetime.combine(gen.as_of, dt.time()) - generate.LOCAL_OFFSET
    for row in t["transactions"] + t["auth_events"]:
        ts = dt.datetime.strptime(row["timestamp"], "%Y-%m-%dT%H:%M:%SZ")
        assert lo <= ts < hi


def test_references_resolve(data):
    _, _, t, _ = data
    customers = {c["customer_id"]: c for c in t["customers"]}
    merchants = {m["merchant_id"]: m for m in t["merchants"]}
    cards = {c["card_id"]: c for c in t["cards"]}
    devices = {d["device_id"]: d for d in t["devices"]}
    for tx in t["transactions"]:
        c = customers[tx["customer_id"]]
        assert tx["currency"] == c["currency"]
        if tx["counterparty_type"] == "MERCHANT":
            assert merchants[tx["counterparty_id"]]["country"] == c["country"]
        if tx["counterparty_type"] == "CUSTOMER":
            assert customers[tx["counterparty_id"]]["country"] == c["country"]
            assert tx["counterparty_id"] != tx["customer_id"]
        if tx["card_id"]:
            card = cards[tx["card_id"]]
            assert card["customer_id"] == tx["customer_id"] or (card["source"] == "external" and tx["fraud_pattern"] == "card_testing")
        if tx["device_id"]:
            assert devices[tx["device_id"]]["customer_id"] == tx["customer_id"]
    for ev in t["auth_events"]:
        if ev["fraud_pattern"] != "credential_stuffing":
            assert devices[ev["device_id"]]["customer_id"] == ev["customer_id"]


def test_balances_replay_exactly(data):
    gen, _, t, _ = data
    cents = lambda s: round(float(s) * 100)
    balance = {c["customer_id"]: None for c in t["customers"]}
    for tx in t["transactions"]:
        cid = tx["customer_id"]
        if balance[cid] is not None:
            assert cents(tx["balance_before"]) == balance[cid], tx["tx_id"]
        balance[cid] = cents(tx["balance_after"])
        assert balance[cid] >= 0
        if tx["status"] == "FAILED":
            assert tx["balance_before"] == tx["balance_after"]
        elif tx["type"] in generate.DEBIT:
            assert cents(tx["balance_before"]) - cents(tx["amount"]) == cents(tx["balance_after"])
        else:
            assert cents(tx["balance_before"]) + cents(tx["amount"]) == cents(tx["balance_after"])
        if tx["type"] == "P2P_TRANSFER" and tx["status"] == "SUCCESS":
            dest = tx["counterparty_id"]
            if balance[dest] is not None:
                assert cents(tx["counterparty_balance_before"]) == balance[dest], tx["tx_id"]
            balance[dest] = cents(tx["counterparty_balance_after"])


def test_failure_rate_is_realistic(data):
    _, _, t, _ = data
    failed = sum(1 for tx in t["transactions"] if tx["status"] == "FAILED")
    assert failed / len(t["transactions"]) < 0.08


def test_every_fraud_pattern_is_present(data):
    _, _, t, _ = data
    patterns = {r["fraud_pattern"] for r in t["transactions"] + t["auth_events"] if r["is_fraud"] == "1"}
    assert patterns == {"account_takeover", "money_mule", "promo_abuse", "card_testing", "credential_stuffing"}
    case_ids = {c["case_id"] for c in t["fraud_cases"]}
    for r in t["transactions"] + t["auth_events"]:
        if r["is_fraud"] == "1":
            assert r["fraud_case_id"] in case_ids


def test_account_takeover_sequence(data):
    _, _, t, _ = data
    for case in [c for c in t["fraud_cases"] if c["pattern"] == "account_takeover"]:
        victim, *mules = case["customers"].split(";")
        auth = [e for e in t["auth_events"] if e["fraud_case_id"] == case["case_id"]]
        assert [e["event_type"] for e in auth] == ["OTP_RESET", "NEW_DEVICE_REGISTERED", "LOGIN_SUCCESS"]
        transfers = [x for x in t["transactions"] if x["fraud_case_id"] == case["case_id"] and x["fraud_pattern"] == "account_takeover"]
        assert transfers
        assert all(x["customer_id"] == victim and x["counterparty_id"] in mules for x in transfers)
        assert min(x["timestamp"] for x in transfers) > auth[-1]["timestamp"]
        follow = [x for x in t["transactions"] if x["fraud_case_id"] == case["case_id"] and x["fraud_pattern"] == "money_mule"]
        assert all(x["customer_id"] in mules for x in follow)


def test_promo_rules(data):
    _, _, t, _ = data
    seen = {}
    for x in t["transactions"]:
        if x["type"] == "PROMO_CASHBACK" and x["is_fraud"] == "0" and x["status"] == "SUCCESS":
            local = dt.datetime.strptime(x["timestamp"], "%Y-%m-%dT%H:%M:%SZ") + generate.LOCAL_OFFSET
            key = (x["customer_id"], local.strftime("%Y%m"))
            seen[key] = seen.get(key, 0) + 1
    assert all(v == 1 for v in seen.values())
    abuse = [x for x in t["transactions"] if x["fraud_pattern"] == "promo_abuse"]
    assert abuse and all(x["type"] == "PROMO_CASHBACK" for x in abuse)
