import argparse
import csv
import datetime as dt
import hashlib
import heapq
import ipaddress
import math
import os
import random
import re
import unicodedata
import uuid

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES_FILE = os.path.join(HERE, "..", "population", "names.yaml")
LOCAL_OFFSET = dt.timedelta(hours=8)
DEBIT = {"MERCHANT_PAYMENT", "P2P_TRANSFER", "BILL_PAYMENT", "WITHDRAWAL", "BNPL_REPAYMENT"}
CREDIT = {"TOPUP", "PROMO_CASHBACK"}
SG_INVALID_CHECK = "KLMNPQRTUVWXY"

CUSTOMER_FIELDS = ["customer_id", "full_name", "given_name", "family_name", "community", "gender", "date_of_birth", "country",
                   "city", "national_id", "phone", "email", "signup_date", "kyc_level", "kyc_document_type",
                   "kyc_verified_date", "kyc_document_key", "wallet_id", "currency", "bnpl_eligible", "status"]
DEVICE_FIELDS = ["device_id", "customer_id", "platform", "os_version", "app_version", "first_seen"]
CARD_FIELDS = ["card_id", "customer_id", "token", "bin", "last4", "expiry", "source"]
VAULT_FIELDS = ["card_id", "pan", "expiry"]
MERCHANT_FIELDS = ["merchant_id", "name", "mcc", "mcc_description", "country", "city", "currency", "onboarded", "terminals", "risk_tier"]
CASE_FIELDS = ["case_id", "pattern", "start_time", "customers", "description"]
TX_FIELDS = ["tx_id", "timestamp", "type", "customer_id", "wallet_id", "counterparty_type", "counterparty_id", "amount",
             "currency", "method", "card_id", "device_id", "ip", "balance_before", "balance_after",
             "counterparty_balance_before", "counterparty_balance_after", "status", "failure_reason",
             "is_fraud", "fraud_pattern", "fraud_case_id"]
AUTH_FIELDS = ["event_id", "timestamp", "username", "customer_id", "event_type", "device_id", "ip",
               "is_fraud", "fraud_pattern", "fraud_case_id"]


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def to_date(s):
    return dt.date.fromisoformat(str(s))


def fold(text):
    norm = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]", "", norm.encode("ascii", "ignore").decode().lower())


def luhn_check_digit(partial):
    total = 0
    for i, ch in enumerate(reversed(partial)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def luhn_valid(number):
    return luhn_check_digit(number[:-1]) == number[-1]


def utc(ts):
    return (ts - LOCAL_OFFSET).strftime("%Y-%m-%dT%H:%M:%SZ")


def money(cents):
    return f"{cents / 100:.2f}"


class CustomerGenerator:
    def __init__(self, model, names, scale="standard", seed=None):
        self.m = model
        self.names = names
        self.scale = model["scales"][scale]
        self.rng = random.Random(seed if seed is not None else model["seed"])
        self.as_of = to_date(model["as_of"])
        self.start = self.as_of - dt.timedelta(days=self.scale["days"])
        self.customers = []
        self.devices = []
        self.cards = []
        self.vault = []
        self.merchants = []
        self.cases = []
        self.tx_seq = 0
        self.auth_seq = 0
        self.heap_seq = 0

    def weighted(self, weights):
        keys = sorted(weights)
        return self.rng.choices(keys, weights=[weights[k] for k in keys], k=1)[0]

    def uid(self):
        return str(uuid.UUID(int=self.rng.getrandbits(128), version=4))

    def ipv4(self, cidr):
        net = ipaddress.ip_network(cidr)
        return str(net.network_address + self.rng.randint(1, net.num_addresses - 2))

    def ipv6(self):
        net = ipaddress.ip_network(self.m["networks"]["ipv6_prefix"])
        return str(net.network_address + self.rng.getrandbits(128 - net.prefixlen))

    def lognormal_cents(self, mu, sigma, minimum=100):
        return max(minimum, int(round(math.exp(self.rng.gauss(mu, sigma)) * 100)))

    def poisson(self, lam):
        if lam <= 0:
            return 0
        limit, k, p = math.exp(-lam), 0, 1.0
        while True:
            p *= self.rng.random()
            if p <= limit:
                return k
            k += 1

    def make_name(self, country):
        mix = self.m["countries"][country]["mix"]
        community = self.weighted(mix)
        gender = self.rng.choice(["F", "M"])
        pool = self.names[community]
        if community in ("malay", "indian"):
            given = self.rng.choice(pool["given_male" if gender == "M" else "given_female"])
            family = self.rng.choice(pool["father"])
            full = f"{given} {pool['connector_male' if gender == 'M' else 'connector_female']} {family}"
        elif community == "chinese":
            family = self.rng.choice(pool["surname"])
            if self.rng.random() < 0.4:
                given = self.rng.choice(pool["english_given"])
                full = f"{given} {family}"
            else:
                given = self.rng.choice(pool["given"])
                full = f"{family} {given}"
        else:
            given = self.rng.choice(pool["given_male" if gender == "M" else "given_female"])
            family = self.rng.choice(pool["surname"])
            full = f"{given} {family}"
        return given, family, full, community, gender

    def national_id(self, country, dob):
        if country == "MY":
            return f"{dob:%y%m%d}-00-{self.rng.randint(0, 9999):04d}"
        prefix = "S" if dob.year < 2000 else "T"
        return f"{prefix}{dob:%y}{self.rng.randint(0, 99999):05d}{self.rng.choice(SG_INVALID_CHECK)}"

    def phone(self, country):
        if country == "MY":
            return f"+600{self.rng.randint(0, 99999999):08d}"
        return f"+650{self.rng.randint(0, 9999999):07d}"

    def build_customers(self):
        cc = self.m["customer"]
        countries = {k: v["share"] for k, v in self.m["countries"].items()}
        launch = to_date(self.m["launch_date"])
        span = (self.as_of - launch).days
        mean = cc["activity_mean_per_day"]
        mu = math.log(mean) - cc["activity_sigma"] ** 2 / 2
        used_handles = set()
        for i in range(self.scale["customers"]):
            country = self.weighted(countries)
            cfg = self.m["countries"][country]
            given, family, full, community, gender = self.make_name(country)
            signup = launch + dt.timedelta(days=min(span - 1, int(span * (1 - self.rng.random() ** 1.3))))
            age = self.rng.randint(cc["age_min"], cc["age_max"])
            dob = self.as_of - dt.timedelta(days=age * 365 + self.rng.randint(0, 364))
            handle = f"{fold(given.split()[0])}.{fold(family)}"
            n = 1
            while f"{handle}{n}" in used_handles:
                n += 1
            used_handles.add(f"{handle}{n}")
            cid = f"C{i + 1:07d}"
            kyc_full = self.rng.random() < cc["kyc_full_share"]
            doc_type = ("MyKad" if country == "MY" else "NRIC") if self.rng.random() < 0.9 else "Passport"
            balance = self.lognormal_cents(cc["starting_balance_mu"], cc["starting_balance_sigma"], 0) if signup < self.start else 0
            self.customers.append({
                "customer_id": cid, "full_name": full, "given_name": given, "family_name": family, "community": community,
                "gender": gender, "date_of_birth": dob.isoformat(), "country": country, "city": self.rng.choice(cfg["cities"]),
                "national_id": self.national_id(country, dob), "phone": self.phone(country),
                "email": f"{handle}{n}@example.{self.rng.choice(['com', 'net', 'org'])}", "signup_date": signup.isoformat(),
                "kyc_level": "Full" if kyc_full else "Basic", "kyc_document_type": doc_type,
                "kyc_verified_date": (signup + dt.timedelta(days=self.rng.randint(0, 3))).isoformat(),
                "kyc_document_key": f"kyc/{cid}/{doc_type.lower()}.pdf", "wallet_id": f"W{i + 1:07d}",
                "currency": cfg["currency"], "bnpl_eligible": kyc_full and self.rng.random() < cc["bnpl_eligible_share"] / cc["kyc_full_share"],
                "status": "Active",
                "_rate": math.exp(self.rng.gauss(mu, cc["activity_sigma"])), "_balance": balance,
                "_ip": self.ipv4(self.m["networks"]["customer_ipv4"]) if self.rng.random() < cc["ipv4_share"] else self.ipv6(),
                "_signup": signup,
            })
        by_country = {}
        for c in self.customers:
            by_country.setdefault(c["country"], []).append(c["customer_id"])
        self.by_country = by_country
        self.index = {c["customer_id"]: c for c in self.customers}
        for c in self.customers:
            pool = by_country[c["country"]]
            k = min(len(pool) - 1, self.rng.randint(cc["contacts_min"], cc["contacts_max"]))
            c["_contacts"] = [x for x in self.rng.sample(pool, k + 1) if x != c["customer_id"]][:k]

    def new_device(self, cid, first_seen):
        platform = self.weighted(self.m["customer"]["platforms"])
        os_version = self.rng.choice(["14", "15", "16"] if platform == "Android" else ["18.6", "26.1", "26.2"])
        dev = {"device_id": self.uid(), "customer_id": cid, "platform": platform, "os_version": os_version,
               "app_version": f"5.{self.rng.randint(0, 9)}.{self.rng.randint(0, 20)}", "first_seen": first_seen}
        self.devices.append(dev)
        return dev["device_id"]

    def make_card(self, cid, source):
        body = self.m["test_card_bin"] + "".join(str(self.rng.randint(0, 9)) for _ in range(9))
        pan = body + luhn_check_digit(body)
        card_id = f"K{len(self.cards) + 1:07d}"
        expiry = f"{self.rng.randint(1, 12):02d}/{self.rng.randint(27, 31)}"
        self.cards.append({"card_id": card_id, "customer_id": cid, "token": f"tok_{self.rng.getrandbits(64):016x}",
                           "bin": self.m["test_card_bin"], "last4": pan[-4:], "expiry": expiry, "source": source})
        self.vault.append({"card_id": card_id, "pan": pan, "expiry": expiry})
        return card_id

    def build_devices_and_cards(self):
        cc = self.m["customer"]
        for c in self.customers:
            n = self.rng.choices([1, 2, 3], weights=[0.7, 0.25, 0.05])[0]
            c["_devices"] = [self.new_device(c["customer_id"], c["signup_date"]) for _ in range(n)]
            c["_cards"] = []
            if self.rng.random() < cc["card_holder_share"]:
                c["_cards"] = [self.make_card(c["customer_id"], "customer") for _ in range(self.rng.choice([1, 1, 2]))]
        self.stolen_cards = [self.make_card("", "external") for _ in range(self.m["fraud"]["card_testing"]["stolen_cards"])]

    def build_merchants(self):
        mc = self.m["merchants"]
        countries = {k: v["share"] for k, v in self.m["countries"].items()}
        weights = {m["code"]: m["weight"] for m in mc["mccs"]}
        by_code = {m["code"]: m for m in mc["mccs"]}
        used = set()
        launch = to_date(self.m["launch_date"])
        for i in range(self.scale["merchants"]):
            country = self.weighted(countries)
            mcc = by_code[self.weighted(weights)]
            name = f"{self.rng.choice(mcc['prefix'])} {self.rng.choice(mc['name_words'])} {self.rng.choice(mc['name_words'])}"
            base, n = name, 1
            while name in used:
                n += 1
                name = f"{base} {n}"
            used.add(name)
            self.merchants.append({
                "merchant_id": f"M{i + 1:06d}", "name": name, "mcc": mcc["code"], "mcc_description": mcc["description"],
                "country": country, "city": self.rng.choice(self.m["countries"][country]["cities"]),
                "currency": self.m["countries"][country]["currency"],
                "onboarded": (launch - dt.timedelta(days=self.rng.randint(0, 3000))).isoformat(),
                "terminals": self.rng.randint(1, 5), "risk_tier": self.rng.choices(["Low", "Medium", "High"], weights=[0.7, 0.25, 0.05])[0],
                "_biller": bool(mcc.get("biller")),
            })
        self.shop = {}
        self.billers = {}
        for m in self.merchants:
            (self.billers if m["_biller"] else self.shop).setdefault(m["country"], []).append(m["merchant_id"])
        for country in self.m["countries"]:
            self.shop.setdefault(country, [m["merchant_id"] for m in self.merchants if m["country"] == country])
            self.billers.setdefault(country, self.shop[country])

    def random_time(self, day):
        hour = self.rng.choices(range(24), weights=self.m["hour_weights"])[0]
        return dt.datetime.combine(day, dt.time(hour)) + dt.timedelta(seconds=self.rng.randint(0, 3599))

    def case(self, pattern, start, customers, description):
        cid = f"FC{len(self.cases) + 1:05d}"
        self.cases.append({"case_id": cid, "pattern": pattern, "start_time": utc(start), "customers": ";".join(customers),
                           "description": description})
        return cid

    def plan_fraud(self):
        fr = self.m["fraud"]
        n = self.scale["customers"]
        days = self.scale["days"]
        scale = n / 10000
        early = [c for c in self.customers if c["_signup"] < self.start]
        recent_cut = self.start - dt.timedelta(days=fr["money_mule"]["recent_signup_days"])
        recent = [c for c in self.customers if recent_cut <= c["_signup"] < self.start]
        mule_pool = recent if len(recent) >= 4 else early
        n_mules = max(4, round(fr["money_mule"]["mules_per_10k"] * scale))
        mules = self.rng.sample(mule_pool, min(len(mule_pool), n_mules))
        self.mules = {c["customer_id"] for c in mules}
        self.mules_by_country = {}
        for c in mules:
            self.mules_by_country.setdefault(c["country"], []).append(c["customer_id"])
        events = []
        taken = set(self.mules)
        active = sorted([c for c in early if c["customer_id"] not in taken], key=lambda c: -c["_rate"])
        victims = self.rng.sample(active[: max(10, len(active) // 2)], max(2, round(fr["account_takeover"]["victims_per_10k"] * scale)))
        for v in victims:
            if not self.mules_by_country.get(v["country"]):
                continue
            taken.add(v["customer_id"])
            day = self.start + dt.timedelta(days=self.rng.randint(3, days - 2))
            t = self.random_time(day)
            events.append((t, "ato", {"victim": v["customer_id"]}))
        abusers = self.rng.sample([c for c in early if c["customer_id"] not in taken],
                                  max(2, round(fr["promo_abuse"]["abusers_per_10k"] * scale)))
        for a in abusers:
            taken.add(a["customer_id"])
            day = self.start + dt.timedelta(days=self.rng.randint(1, days - 1))
            events.append((self.random_time(day), "promo", {"customer": a["customer_id"]}))
        testers = self.rng.sample([c for c in self.customers if c["customer_id"] not in taken
                                   and c["_signup"] <= self.as_of - dt.timedelta(days=2)],
                                  max(1, round(fr["card_testing"]["fraudsters_per_10k"] * scale)))
        for f in testers:
            taken.add(f["customer_id"])
            earliest = max(1, (f["_signup"] - self.start).days + 1)
            day = self.start + dt.timedelta(days=self.rng.randint(min(earliest, days - 1), days - 1))
            events.append((self.random_time(day), "card_testing", {"customer": f["customer_id"]}))
        for _ in range(fr["credential_stuffing"]["campaigns"]):
            day = self.start + dt.timedelta(days=self.rng.randint(2, days - 1))
            start = dt.datetime.combine(day, dt.time(self.rng.randint(0, 4)))
            events.append((start, "stuffing", {}))
        return events

    def push(self, ts, kind, payload):
        self.heap_seq += 1
        heapq.heappush(self.heap, (ts, self.heap_seq, kind, payload))

    def emit_auth(self, sink, ts, customer_id, username, event_type, device, ip, label=None):
        self.auth_seq += 1
        pattern, case_id = label or ("", "")
        sink((f"AE{self.auth_seq:010d}", utc(ts), username, customer_id, event_type, device, ip,
              1 if label else 0, pattern, case_id))

    def emit_tx(self, sink, ts, ev):
        c = self.index[ev["customer"]]
        amount = ev["amount"]
        status, reason = "SUCCESS", ""
        before = self.balance[c["customer_id"]]
        cp_before = cp_after = ""
        if ev.get("force_fail"):
            status, reason = "FAILED", ev["force_fail"]
        elif ev.get("normal") and self.rng.random() < self.m["transactions"]["failure_rate"]:
            status, reason = "FAILED", "ISSUER_DECLINED" if ev["type"] == "TOPUP" else "TIMEOUT"
        elif ev["type"] in DEBIT and before < amount:
            status, reason = "FAILED", "INSUFFICIENT_FUNDS"
        after = before
        if status == "SUCCESS":
            if ev["type"] in DEBIT:
                after = before - amount
            elif ev["type"] in CREDIT:
                after = before + amount
            self.balance[c["customer_id"]] = after
            if ev["type"] == "P2P_TRANSFER":
                dest = ev["counterparty"]
                cp_before = self.balance[dest]
                cp_after = cp_before + amount
                self.balance[dest] = cp_after
        elif ev["type"] == "P2P_TRANSFER":
            cp_before = cp_after = self.balance[ev["counterparty"]]
        self.tx_seq += 1
        label = ev.get("label")
        sink((f"TX{self.tx_seq:010d}", utc(ts), ev["type"], c["customer_id"], c["wallet_id"], ev.get("counterparty_type", ""),
              ev.get("counterparty", ""), money(amount), c["currency"], ev.get("method", ""), ev.get("card", ""),
              ev.get("device", ""), ev.get("ip", ""), money(before), money(after),
              money(cp_before) if cp_before != "" else "", money(cp_after) if cp_after != "" else "",
              status, reason, 1 if label else 0, label[0] if label else "", label[1] if label else ""))
        return status

    def normal_session(self, c, day):
        n = self.poisson(c["_rate"])
        if not n:
            return
        types = self.m["transactions"]["types"]
        t = self.random_time(day)
        device = self.rng.choice(c["_devices"])
        self.push(t, "auth", {"customer": c["customer_id"], "type": "LOGIN_SUCCESS", "device": device, "ip": c["_ip"],
                              "typo": self.rng.random() < self.m["customer"]["login_typo_rate"]})
        weights = {k: v["weight"] for k, v in types.items() if k != "BNPL_REPAYMENT" or c["bnpl_eligible"]}
        for _ in range(n):
            t += dt.timedelta(seconds=self.rng.randint(20, 900))
            kind = self.weighted(weights)
            spec = types[kind]
            ev = {"customer": c["customer_id"], "type": kind, "amount": self.lognormal_cents(spec["mu"], spec["sigma"]),
                  "device": device, "ip": c["_ip"], "normal": True}
            if kind == "MERCHANT_PAYMENT":
                ev.update(counterparty_type="MERCHANT", counterparty=self.rng.choice(self.shop[c["country"]]), method="WALLET")
            elif kind == "BILL_PAYMENT":
                ev.update(counterparty_type="MERCHANT", counterparty=self.rng.choice(self.billers[c["country"]]), method="WALLET")
            elif kind == "P2P_TRANSFER":
                pool = c["_contacts"] if self.rng.random() < 0.9 and c["_contacts"] else self.by_country[c["country"]]
                dest = self.rng.choice(pool)
                if dest == c["customer_id"]:
                    continue
                ev.update(counterparty_type="CUSTOMER", counterparty=dest, method="WALLET")
            elif kind == "TOPUP":
                method = self.weighted(self.m["countries"][c["country"]]["topup_methods"])
                if method == "CARD" and not c["_cards"]:
                    method = "FPX" if c["country"] == "MY" else "PAYNOW"
                ev.update(counterparty_type="FUNDING", counterparty=method, method=method,
                          card=self.rng.choice(c["_cards"]) if method == "CARD" else "")
            elif kind == "WITHDRAWAL":
                ev.update(counterparty_type="BANK", counterparty="BANK_ACCOUNT", method="BANK_TRANSFER")
            else:
                ev.update(counterparty_type="LENDING", counterparty="BNPL", method="WALLET")
            self.push(t, "tx", ev)

    def top_up_before(self, ts, p, tx_sink):
        c = self.index[p["customer"]]
        spec = self.m["transactions"]["types"]["TOPUP"]
        needed = p["amount"] - self.balance[c["customer_id"]]
        amount = max(needed + self.rng.randint(0, 2000), self.lognormal_cents(spec["mu"], spec["sigma"]))
        amount = int(math.ceil(amount / 1000.0) * 1000)
        method = self.weighted(self.m["countries"][c["country"]]["topup_methods"])
        if method == "CARD" and not c["_cards"]:
            method = "FPX" if c["country"] == "MY" else "PAYNOW"
        when = max(ts - dt.timedelta(seconds=self.rng.randint(15, 60)), dt.datetime.combine(self.start, dt.time()))
        self.handle(when, "tx", {
            "customer": c["customer_id"], "type": "TOPUP", "amount": amount, "counterparty_type": "FUNDING",
            "counterparty": method, "method": method, "card": self.rng.choice(c["_cards"]) if method == "CARD" else "",
            "device": p.get("device", ""), "ip": p.get("ip", ""), "normal": True}, tx_sink, None)

    def handle(self, ts, kind, p, tx_sink, auth_sink):
        fr = self.m["fraud"]
        if kind == "auth":
            c = self.index[p["customer"]]
            username = c["phone"]
            if p.get("typo"):
                self.emit_auth(auth_sink, ts - dt.timedelta(seconds=20), c["customer_id"], username, "LOGIN_FAILED", p["device"], p["ip"])
            self.emit_auth(auth_sink, ts, c["customer_id"], username, p["type"], p["device"], p["ip"], p.get("label"))
        elif kind == "tx":
            if p.get("normal") and p["type"] in DEBIT and self.balance[p["customer"]] < p["amount"] \
                    and self.rng.random() < self.m["transactions"]["auto_topup_share"]:
                self.top_up_before(ts, p, tx_sink)
            status = self.emit_tx(tx_sink, ts, p)
            c = self.index[p["customer"]]
            promo = self.m["transactions"]["promo"]
            month = (c["customer_id"], ts.strftime("%Y%m"))
            if status == "SUCCESS" and p["type"] == "TOPUP" and not p.get("no_promo") \
                    and p["amount"] >= promo["min_topup"] * 100 and month not in self.promo_claimed:
                self.promo_claimed.add(month)
                credit = min(int(p["amount"] * promo["cashback_rate"]), promo["cashback_cap"] * 100)
                self.push(ts + dt.timedelta(seconds=2), "tx", {"customer": c["customer_id"], "type": "PROMO_CASHBACK",
                                                               "amount": credit, "counterparty_type": "SYSTEM",
                                                               "counterparty": "PROMO", "method": "SYSTEM"})
            if status == "SUCCESS" and p.get("then_mule"):
                self.push(ts + dt.timedelta(minutes=self.rng.randint(30, 180)), "mule", {"mule": p["counterparty"], "case": p["label"][1]})
        elif kind == "mule":
            mule = self.index[p["mule"]]
            cfg = fr["money_mule"]
            amount = int(self.balance[mule["customer_id"]] * self.rng.uniform(cfg["forward_min"], cfg["forward_max"]))
            if amount < 100:
                return
            device = mule["_devices"][0]
            label = ("money_mule", p["case"])
            others = [m for m in self.mules_by_country[mule["country"]] if m != mule["customer_id"]]
            if self.rng.random() < cfg["withdraw_share"] or not others:
                ev = {"customer": mule["customer_id"], "type": "WITHDRAWAL", "amount": amount, "counterparty_type": "BANK",
                      "counterparty": "BANK_ACCOUNT", "method": "BANK_TRANSFER", "device": device, "ip": mule["_ip"], "label": label}
            else:
                ev = {"customer": mule["customer_id"], "type": "P2P_TRANSFER", "amount": amount, "counterparty_type": "CUSTOMER",
                      "counterparty": self.rng.choice(others), "method": "WALLET", "device": device, "ip": mule["_ip"],
                      "label": label}
            self.emit_tx(tx_sink, ts, ev)
        elif kind == "ato":
            v = self.index[p["victim"]]
            cfg = fr["account_takeover"]
            mules = self.rng.sample(self.mules_by_country[v["country"]], min(2, len(self.mules_by_country[v["country"]])))
            case_id = self.case("account_takeover", ts, [v["customer_id"]] + mules,
                                "Account recovered by SMS one-time passcode from a new device, balance moved to mule accounts")
            device = self.new_device(v["customer_id"], ts.date().isoformat())
            ip = self.ipv4(self.m["networks"]["ato_ipv4"])
            label = ("account_takeover", case_id)
            for i, et in enumerate(["OTP_RESET", "NEW_DEVICE_REGISTERED", "LOGIN_SUCCESS"]):
                self.emit_auth(auth_sink, ts + dt.timedelta(seconds=40 * i), v["customer_id"], v["phone"], et, device, ip, label)
            total = int(self.balance[v["customer_id"]] * self.rng.uniform(cfg["drain_min"], cfg["drain_max"]))
            k = self.rng.randint(cfg["transfers_min"], cfg["transfers_max"])
            part = max(100, total // k)
            t = ts + dt.timedelta(minutes=3)
            for _ in range(k):
                t += dt.timedelta(minutes=self.rng.randint(2, 25))
                self.push(t, "tx", {"customer": v["customer_id"], "type": "P2P_TRANSFER", "amount": part,
                                    "counterparty_type": "CUSTOMER", "counterparty": self.rng.choice(mules), "method": "WALLET",
                                    "device": device, "ip": ip, "label": label, "then_mule": True})
        elif kind == "promo":
            c = self.index[p["customer"]]
            cfg = fr["promo_abuse"]
            case_id = self.case("promo_abuse", ts, [c["customer_id"]], "Cashback claimed repeatedly by concurrent requests")
            device = self.rng.choice(c["_devices"])
            amount = self.rng.randint(5000, 20000)
            self.emit_tx(tx_sink, ts, {"customer": c["customer_id"], "type": "TOPUP", "amount": amount, "counterparty_type": "FUNDING",
                                       "counterparty": "FPX" if c["country"] == "MY" else "PAYNOW",
                                       "method": "FPX" if c["country"] == "MY" else "PAYNOW", "device": device, "ip": c["_ip"],
                                       "no_promo": True})
            promo = self.m["transactions"]["promo"]
            credit = min(int(amount * promo["cashback_rate"]), promo["cashback_cap"] * 100)
            month = (c["customer_id"], ts.strftime("%Y%m"))
            for i in range(self.rng.randint(cfg["credits_min"], cfg["credits_max"])):
                legit = i == 0 and month not in self.promo_claimed
                if legit:
                    self.promo_claimed.add(month)
                self.emit_tx(tx_sink, ts + dt.timedelta(seconds=1), {
                    "customer": c["customer_id"], "type": "PROMO_CASHBACK", "amount": credit, "counterparty_type": "SYSTEM",
                    "counterparty": "PROMO", "method": "SYSTEM", "device": device, "ip": c["_ip"],
                    "label": None if legit else ("promo_abuse", case_id)})
        elif kind == "card_testing":
            c = self.index[p["customer"]]
            cfg = fr["card_testing"]
            case_id = self.case("card_testing", ts, [c["customer_id"]], "Many small card top-ups with different stolen cards from one device")
            device = self.new_device(c["customer_id"], ts.date().isoformat())
            ip = self.ipv4(self.m["networks"]["ato_ipv4"])
            label = ("card_testing", case_id)
            self.emit_auth(auth_sink, ts, c["customer_id"], c["phone"], "NEW_DEVICE_REGISTERED", device, ip, label)
            self.emit_auth(auth_sink, ts + dt.timedelta(seconds=5), c["customer_id"], c["phone"], "LOGIN_SUCCESS", device, ip, label)
            cards = self.rng.sample(self.stolen_cards, min(len(self.stolen_cards), self.rng.randint(cfg["attempts_min"], cfg["attempts_max"])))
            t = ts
            for card in cards:
                t += dt.timedelta(seconds=self.rng.randint(3, 20))
                ok = self.rng.random() < cfg["success_rate"]
                self.emit_tx(tx_sink, t, {"customer": c["customer_id"], "type": "TOPUP", "amount": self.rng.randint(100, 500),
                                          "counterparty_type": "FUNDING", "counterparty": "CARD", "method": "CARD", "card": card,
                                          "device": device, "ip": ip, "label": label, "no_promo": True,
                                          "force_fail": None if ok else "ISSUER_DECLINED"})
        elif kind == "stuffing":
            cfg = fr["credential_stuffing"]
            targets = max(10, round(cfg["targets_per_10k"] * self.scale["customers"] / 10000))
            ips = [self.ipv4(self.m["networks"]["stuffing_ipv4"]) for _ in range(cfg["attacker_ips"])]
            real = [c for c in self.rng.sample(self.customers, targets) if c["_signup"] <= ts.date()]
            case_id = self.case("credential_stuffing", ts, [], f"Automated login attempts against {targets} usernames from {len(ips)} addresses")
            label = ("credential_stuffing", case_id)
            duration = self.rng.randint(2, 4) * 3600
            for c in real:
                t = ts + dt.timedelta(seconds=self.rng.randint(0, duration))
                ok = self.rng.random() < cfg["success_rate"] * targets / max(1, len(real))
                self.emit_auth(auth_sink, t, c["customer_id"], c["phone"], "LOGIN_SUCCESS" if ok else "LOGIN_FAILED",
                               self.uid(), self.rng.choice(ips), label)
            for _ in range(int(targets * cfg["unknown_user_share"])):
                t = ts + dt.timedelta(seconds=self.rng.randint(0, duration))
                country = self.rng.choice(sorted(self.m["countries"]))
                self.emit_auth(auth_sink, t, "", self.phone(country), "LOGIN_FAILED", self.uid(), self.rng.choice(ips), label)

    def build(self):
        self.build_customers()
        self.build_devices_and_cards()
        self.build_merchants()

    def simulate(self, tx_sink, auth_sink):
        self.heap = []
        self.balance = {c["customer_id"]: c["_balance"] for c in self.customers}
        self.promo_claimed = set()
        fraud = self.plan_fraud()
        end = dt.datetime.combine(self.as_of, dt.time())
        for d in range(self.scale["days"]):
            day = self.start + dt.timedelta(days=d)
            day_end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time())
            for c in self.customers:
                if c["_signup"] <= day:
                    self.normal_session(c, day)
            for ts, kind, payload in fraud:
                if ts.date() == day:
                    self.push(ts, kind, payload)
            while self.heap and self.heap[0][0] < day_end:
                ts, _, kind, payload = heapq.heappop(self.heap)
                self.handle(ts, kind, payload, tx_sink, auth_sink)
        while self.heap and self.heap[0][0] < end:
            ts, _, kind, payload = heapq.heappop(self.heap)
            self.handle(ts, kind, payload, tx_sink, auth_sink)


class CountingWriter:
    def __init__(self, path, fields):
        self.f = open(path, "w", newline="", encoding="utf-8")
        self.w = csv.writer(self.f)
        self.w.writerow(fields)
        self.rows = 0
        self.stats = {}

    def __call__(self, row):
        self.w.writerow(row)
        self.rows += 1

    def close(self):
        self.f.close()


def write_table(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


class Stats:
    def __init__(self):
        self.tx_type = {}
        self.tx_status = {}
        self.fraud_tx = {}
        self.fraud_auth = {}
        self.cases = {}
        self.auth_type = {}
        self.value = {}
        self.tx = 0
        self.auth = 0

    def tx_row(self, row):
        self.tx += 1
        self.tx_type[row[2]] = self.tx_type.get(row[2], 0) + 1
        self.tx_status[row[17]] = self.tx_status.get(row[17], 0) + 1
        if row[17] == "SUCCESS":
            self.value[row[8]] = self.value.get(row[8], 0) + round(float(row[7]) * 100)
        if row[19]:
            self.fraud_tx[row[20]] = self.fraud_tx.get(row[20], 0) + 1
            self.cases.setdefault(row[20], set()).add(row[21])

    def auth_row(self, row):
        self.auth += 1
        self.auth_type[row[4]] = self.auth_type.get(row[4], 0) + 1
        if row[7]:
            self.fraud_auth[row[8]] = self.fraud_auth.get(row[8], 0) + 1
            self.cases.setdefault(row[8], set()).add(row[9])


def run(scale, out_dir, seed=None):
    os.makedirs(out_dir, exist_ok=True)
    gen = CustomerGenerator(load_yaml(os.path.join(HERE, "model.yaml")), load_yaml(NAMES_FILE), scale, seed)
    gen.build()
    stats = Stats()
    tx = CountingWriter(os.path.join(out_dir, "transactions.csv"), TX_FIELDS)
    auth = CountingWriter(os.path.join(out_dir, "auth_events.csv"), AUTH_FIELDS)

    def tx_sink(row):
        tx(row)
        stats.tx_row(row)

    def auth_sink(row):
        auth(row)
        stats.auth_row(row)

    gen.simulate(tx_sink, auth_sink)
    tx.close()
    auth.close()
    write_table(os.path.join(out_dir, "customers.csv"), CUSTOMER_FIELDS, gen.customers)
    write_table(os.path.join(out_dir, "devices.csv"), DEVICE_FIELDS, gen.devices)
    write_table(os.path.join(out_dir, "cards.csv"), CARD_FIELDS, gen.cards)
    write_table(os.path.join(out_dir, "card_vault.csv"), VAULT_FIELDS, gen.vault)
    write_table(os.path.join(out_dir, "merchants.csv"), MERCHANT_FIELDS, gen.merchants)
    write_table(os.path.join(out_dir, "fraud_cases.csv"), CASE_FIELDS, gen.cases)
    return gen, stats


def fingerprint(out_dir):
    h = hashlib.sha256()
    for name in sorted(os.listdir(out_dir)):
        if name.endswith(".csv"):
            with open(os.path.join(out_dir, name), "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
    return h.hexdigest()


def summary(gen, stats, scale, digest):
    L = ["# Customer and Transaction Summary", "",
         "Generated by `lab/customers/generate.py` from `model.yaml`. The data files are produced at build time and are not committed. "
         "Every identifier is synthetic and invalid by construction; see the [README](README.md#safe-by-construction).", "",
         "| Field | Value |", "|---|---|",
         f"| Seed | {gen.m['seed']} |", f"| Scale | {scale} |",
         f"| Window | {gen.start.isoformat()} to {(gen.as_of - dt.timedelta(days=1)).isoformat()} ({gen.scale['days']} days) |",
         f"| Output fingerprint (SHA-256) | `{digest}` |", "",
         "## Reference data", "", "| Object | Count |", "|---|---|",
         f"| Customers | {len(gen.customers)} |",
         f"| Customers by country | " + ", ".join(f"{k} {len(v)}" for k, v in sorted(gen.by_country.items())) + " |",
         f"| Devices | {len(gen.devices)} |",
         f"| Cards (customer) | {sum(1 for c in gen.cards if c['source'] == 'customer')} |",
         f"| Cards (external, used in card testing) | {sum(1 for c in gen.cards if c['source'] == 'external')} |",
         f"| Merchants | {len(gen.merchants)} |", "",
         "## Transactions", "", f"{stats.tx} transactions.", "", "| Type | Count |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in sorted(stats.tx_type.items())]
    L += ["", "| Status | Count |", "|---|---|"] + [f"| {k} | {v} |" for k, v in sorted(stats.tx_status.items())]
    L += ["", "| Currency | Successful value |", "|---|---|"] + [f"| {k} | {v / 100:,.2f} |" for k, v in sorted(stats.value.items())]
    L += ["", "## Authentication events", "", f"{stats.auth} events.", "", "| Event | Count |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in sorted(stats.auth_type.items())]
    cases = {k: len(v) for k, v in stats.cases.items()}
    L += ["", "## Labelled fraud", "",
          "Money mule activity is labelled with the account takeover case that funded it, so its case count overlaps with account takeover.", "",
          "| Pattern | Cases | Fraud transactions | Fraud authentication events |", "|---|---|---|---|"]
    for p in sorted(set(cases) | set(stats.fraud_tx) | set(stats.fraud_auth)):
        L.append(f"| {p} | {cases.get(p, 0)} | {stats.fraud_tx.get(p, 0)} | {stats.fraud_auth.get(p, 0)} |")
    L.append("")
    return "\n".join(L)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", default="standard", choices=["small", "standard"])
    parser.add_argument("--out", default=os.path.join(HERE, "output"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--summary", default=os.path.join(HERE, "SUMMARY.md"))
    args = parser.parse_args()
    gen, stats = run(args.scale, args.out, args.seed)
    digest = fingerprint(args.out)
    with open(args.summary, "w", encoding="utf-8") as f:
        f.write(summary(gen, stats, args.scale, digest))
    print(f"{len(gen.customers)} customers, {stats.tx} transactions, {stats.auth} auth events, fingerprint {digest[:16]}")


if __name__ == "__main__":
    main()
