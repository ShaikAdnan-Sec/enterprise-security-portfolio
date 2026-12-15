import calendar
import csv
import datetime as dt
import hashlib
import json
import random
import sys
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

CENT = Decimal("0.01")
LATE_RATE = Decimal("8")
MAX_DSR = Decimal("60")
FAST_TRACK_SCORE = 600

BRANCHES = [
    ("KCH-HQ", "Sendera Kuching Head Office", "Kuching", "Kuching"),
    ("SBW-BR", "Sendera Sibu Branch", "Sibu", "Sibu"),
    ("MYY-BR", "Sendera Miri Branch", "Miri", "Miri"),
    ("BTU-BR", "Sendera Bintulu Branch", "Bintulu", "Bintulu"),
    ("SAM-BR", "Sendera Sri Aman Branch", "Sri Aman", "Sri Aman"),
]
BRANCH_WEIGHTS = {"KCH-HQ": 0.34, "SBW-BR": 0.21, "MYY-BR": 0.19, "BTU-BR": 0.15, "SAM-BR": 0.11}
TOWNS = {
    "KCH-HQ": ["Kuching", "Kota Samarahan", "Bau", "Lundu", "Serian", "Siburan"],
    "SBW-BR": ["Sibu", "Sarikei", "Kanowit", "Kapit", "Selangau", "Bintangor"],
    "MYY-BR": ["Miri", "Marudi", "Limbang", "Lawas", "Bekenu", "Niah"],
    "BTU-BR": ["Bintulu", "Tatau", "Sebauh", "Samalaju"],
    "SAM-BR": ["Sri Aman", "Betong", "Lubok Antu", "Saratok", "Engkilili", "Pusa"],
}
STREETS = ["Jalan Padungan", "Jalan Pending", "Lorong Kenyalang", "Jalan Datuk Abang Abdul Rahim", "Kampung Sungai Maong", "Jalan Kampung Nyabor",
           "Jalan Lanang", "Lorong Merpati", "Jalan Bulan Sabit", "Jalan Tun Hussein Onn", "Kampung Jepak", "Jalan Masjid", "Rumah Panjang",
           "Jalan Sekolah", "Kampung Hulu", "Jalan Pasar", "Taman Sri Wangi", "Jalan Pantai"]
BANKS = {
    "Maybank": 12, "CIMB Bank": 14, "Public Bank": 10, "RHB Bank": 14, "Hong Leong Bank": 11, "AmBank": 13,
    "Bank Islam": 14, "Bank Rakyat": 12, "BSN": 16, "Agrobank": 16,
}
BANK_WEIGHTS = {"Maybank": 0.24, "CIMB Bank": 0.12, "Public Bank": 0.1, "RHB Bank": 0.08, "Hong Leong Bank": 0.06, "AmBank": 0.05,
                "Bank Islam": 0.05, "Bank Rakyat": 0.12, "BSN": 0.12, "Agrobank": 0.06}
BUSINESSES = {
    "Pepper farming": ("MAG", ["Ladang Lada", "Kebun Lada"], 1800, 4200),
    "Oil palm smallholding": ("MAG", ["Kebun Sawit", "Ladang Sawit"], 2200, 5200),
    "Rubber tapping": ("MAG", ["Kebun Getah"], 1200, 2600),
    "Fruit orchard": ("MAG", ["Dusun Buah", "Kebun Durian"], 1500, 3800),
    "Freshwater fish farming": ("MAG", ["Kolam Ikan", "Ternakan Tilapia"], 2000, 4800),
    "Sago processing": ("MBU", ["Kilang Sagu"], 2500, 6000),
    "Food stall": ("MBU", ["Gerai Makan", "Kolo Mee", "Warung"], 2500, 6500),
    "Catering": ("MBU", ["Katering"], 3000, 8000),
    "Sundry shop": ("MBU", ["Kedai Runcit", "Mini Market"], 3000, 9000),
    "Tailoring": ("MBU", ["Jahitan"], 1800, 4500),
    "Handicraft and weaving": ("MBU", ["Kraf Tangan", "Tenunan Pua"], 1200, 3500),
    "Motorcycle workshop": ("MBS", ["Bengkel Motor"], 3500, 9000),
    "Homestay": ("MBU", ["Homestay"], 2000, 6000),
    "Boat transport": ("MBS", ["Bot Penambang", "Pengangkutan Sungai"], 3000, 8000),
    "Hair salon": ("MBU", ["Salun"], 2200, 5500),
    "Mobile phone repair": ("MBU", ["Kedai Telefon"], 2500, 6500),
    "Bakery": ("MBU", ["Bakeri", "Kek dan Roti"], 2500, 7000),
    "Poultry rearing": ("MAG", ["Ternakan Ayam"], 1800, 4500),
}
PRODUCTS = {
    "MBU": {"rate": Decimal("16.0"), "min": 1000, "max": 20000, "terms": [6, 9, 12, 18, 24, 36], "secured": False, "fast": 5000},
    "MAG": {"rate": Decimal("14.0"), "min": 1000, "max": 15000, "terms": [6, 9, 12, 18, 24], "secured": False, "fast": 5000},
    "MBS": {"rate": Decimal("10.5"), "min": 5000, "max": 50000, "terms": [12, 24, 36, 48, 60], "secured": True, "fast": None},
}
PURPOSES = {
    "MAG": ["Fertiliser and pepper vine posts for the coming season", "Replanting seedlings and weedkiller", "Fingerlings and fish feed for two ponds",
            "Chicken feed and a new coop", "Durian saplings and fencing"],
    "MBU": ["Stock for the festive season", "New gas stove and freezer for the stall", "Sewing machines and fabric", "Renovating the shop front",
            "Working capital for school uniform orders", "Rattan and beads for craft orders", "Oven and mixer for the bakery"],
    "MBS": ["Second-hand outboard engine", "Motorcycle for deliveries", "Workshop compressor and tools", "Used pickup for transporting produce"],
}
COLLATERAL = ["Yamaha 115cc motorcycle", "Suzuki 40hp outboard engine", "Toyota Hilux 2018", "Air compressor and hydraulic lift",
              "Honda EX5 motorcycle", "Isuzu D-Max 2017"]
PB_CODES = ["13"] * 6 + ["28", "29"] * 2 + ["01", "10", "12", "14"]


def r2(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def add_months(d: dt.date, n: int) -> dt.date:
    month = d.month - 1 + n
    year = d.year + month // 12
    month = month % 12 + 1
    return dt.date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def total_interest(amount: Decimal, rate: Decimal, term: int) -> Decimal:
    return r2(amount * rate / 100 * term / 12)


def schedule(amount: Decimal, rate: Decimal, term: int, disbursed: dt.date) -> list[dict]:
    interest = total_interest(amount, rate, term)
    p_each = r2(amount / term)
    i_each = r2(interest / term)
    rows = []
    for n in range(1, term + 1):
        principal = p_each if n < term else amount - p_each * (term - 1)
        month_interest = i_each if n < term else interest - i_each * (term - 1)
        rows.append({"number": n, "due_date": add_months(disbursed, n), "period_start": disbursed if n == 1 else add_months(disbursed, n - 1) + dt.timedelta(days=1),
                     "principal_due": principal, "interest_due": month_interest,
                     "principal_paid": Decimal(0), "interest_paid": Decimal(0), "late_charge_paid": Decimal(0),
                     "late_charge_accrued": Decimal(0), "late_accrued_to": None, "paid_on": None})
    return rows


def effective_rate(amount: Decimal, payments: list[Decimal]) -> Decimal:
    def npv(m: float) -> float:
        return sum(float(p) / (1 + m) ** (i + 1) for i, p in enumerate(payments)) - float(amount)

    low, high = 0.0, 1.0
    if npv(low) <= 0:
        return Decimal(0)
    for _ in range(200):
        mid = (low + high) / 2
        if npv(mid) > 0:
            low = mid
        else:
            high = mid
    return r2(Decimal(repr(low * 12 * 100)))


def outstanding(inst: dict) -> Decimal:
    return inst["principal_due"] + inst["interest_due"] - inst["principal_paid"] - inst["interest_paid"]


def accrual_start(inst: dict) -> dt.date:
    to = inst["late_accrued_to"]
    return to if to is not None and to > inst["due_date"] else inst["due_date"]


def pending_late(inst: dict, as_of: dt.date) -> Decimal:
    start = accrual_start(inst)
    if outstanding(inst) <= 0 or as_of <= start:
        return Decimal(0)
    return r2(outstanding(inst) * LATE_RATE / 100 * (as_of - start).days / 365)


def late_charge(inst: dict, as_of: dt.date) -> Decimal:
    return max(Decimal(0), inst["late_charge_accrued"] + pending_late(inst, as_of) - inst["late_charge_paid"])


def accrue(inst: dict, as_of: dt.date) -> None:
    pending = pending_late(inst, as_of)
    if outstanding(inst) <= 0 or as_of <= accrual_start(inst):
        return
    inst["late_charge_accrued"] += pending
    inst["late_accrued_to"] = as_of


def unearned(inst: dict, as_of: dt.date) -> bool:
    return inst["due_date"] > as_of and inst["period_start"] > as_of


def allocate(instalments: list[dict], amount: Decimal, received: dt.date) -> dict:
    unpaid = [i for i in instalments if outstanding(i) > 0]
    quote = settlement_quote(instalments, received)
    rebate = Decimal(0)
    if amount >= quote:
        for i in [i for i in unpaid if unearned(i, received)]:
            rebate += i["interest_due"] - i["interest_paid"]
            i["interest_due"] = i["interest_paid"]
    remaining = amount
    totals = {"late_charge": Decimal(0), "interest": Decimal(0), "principal": Decimal(0)}
    for i in unpaid:
        if remaining <= 0:
            break
        accrue(i, received)
        late = min(remaining, late_charge(i, received))
        remaining -= late
        interest = min(remaining, i["interest_due"] - i["interest_paid"])
        remaining -= interest
        principal = min(remaining, i["principal_due"] - i["principal_paid"])
        remaining -= principal
        i["late_charge_paid"] += late
        i["interest_paid"] += interest
        i["principal_paid"] += principal
        if outstanding(i) <= 0:
            i["paid_on"] = received
        totals["late_charge"] += late
        totals["interest"] += interest
        totals["principal"] += principal
    return {**totals, "rebate": rebate, "unapplied": remaining, "settled": all(outstanding(i) <= 0 for i in instalments)}


def settlement_quote(instalments: list[dict], as_of: dt.date) -> Decimal:
    unpaid = [i for i in instalments if outstanding(i) > 0]
    return sum((i["principal_due"] - i["principal_paid"] for i in unpaid), Decimal(0)) \
        + sum((i["interest_due"] - i["interest_paid"] for i in unpaid if not unearned(i, as_of)), Decimal(0)) \
        + sum((late_charge(i, as_of) for i in unpaid), Decimal(0))


def days_past_due(instalments: list[dict], as_of: dt.date) -> int:
    overdue = [i["due_date"] for i in instalments if outstanding(i) > 0 and i["due_date"] < as_of]
    return (as_of - min(overdue)).days if overdue else 0


def mykad(rng: random.Random, dob: dt.date, gender: str, taken: set[str]) -> str:
    while True:
        serial = rng.randrange(0, 1000)
        last = rng.choice([1, 3, 5, 7, 9] if gender == "M" else [0, 2, 4, 6, 8])
        value = f"{dob:%y%m%d}-{rng.choice(PB_CODES)}-{serial:03d}{last}"
        if value not in taken:
            taken.add(value)
            return value


def mobile(rng: random.Random) -> str:
    prefix = rng.choice(["011", "012", "013", "014", "016", "017", "019"])
    digits = 8 if prefix == "011" else 7
    return f"{prefix}-{rng.randrange(10 ** (digits - 1), 10 ** digits)}"


def account_number(rng: random.Random, bank: str) -> str:
    length = BANKS[bank]
    return str(rng.randrange(1, 10)) + "".join(str(rng.randrange(10)) for _ in range(length - 1))


def weighted(rng: random.Random, weights: dict):
    keys = list(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys], k=1)[0]


@dataclass
class Staff:
    id: int
    username: str
    display_name: str
    employee_id: str
    title: str
    role: str
    branch: str
    active: bool


ROLE_BY_DEPARTMENT = {"LNO": "LoanOfficer", "CRA": "CreditAssessor", "COL": "Collections", "FIN": "Finance", "CSV": "CustomerService", "ITD": "Administrator"}


def load_staff(workforce: Path) -> list[Staff]:
    with open(workforce / "hr_employees.csv", newline="", encoding="utf-8") as f:
        hr = {r["employee_id"]: r for r in csv.DictReader(f) if r["entity"] == "sendera"}
    plan = json.loads((workforce / "directory_plan.json").read_text(encoding="utf-8"))
    staff = []
    for account in sorted((a for a in plan["accounts"] if a["entity"] == "sendera"), key=lambda a: a["employee_id"]):
        person = hr[account["employee_id"]]
        role = ROLE_BY_DEPARTMENT.get(person["department_code"])
        if role is None:
            continue
        if role == "CreditAssessor" and person["title"].startswith("Head of"):
            role = "CreditManager"
        staff.append(Staff(len(staff) + 1, account["account"], person["display_name"], person["employee_id"], person["title"], role,
                           person["location"], person["status"] == "Active"))
    return staff


@dataclass
class Book:
    branches: list = field(default_factory=list)
    users: list = field(default_factory=list)
    borrowers: list = field(default_factory=list)
    bureau: list = field(default_factory=list)
    loans: list = field(default_factory=list)
    instalments: list = field(default_factory=list)
    repayments: list = field(default_factory=list)
    batches: list = field(default_factory=list)
    actions: list = field(default_factory=list)
    fraud_labels: list = field(default_factory=list)


class Builder:
    SCALES = {"small": 1400, "standard": 9000}

    def __init__(self, staff: list[Staff], person_factory, seed: int, scale: str, today: dt.date):
        self.rng = random.Random(seed)
        self.staff = staff
        self.person = person_factory
        self.today = today
        self.target = self.SCALES[scale]
        self.book = Book(branches=[{"code": c, "name": n, "town": t, "division": d} for c, n, t, d in BRANCHES])
        self.taken_mykad: set[str] = set()
        self.by_role: dict[tuple[str, str | None], list[Staff]] = {}
        for s in staff:
            self.by_role.setdefault((s.role, s.branch), []).append(s)
            self.by_role.setdefault((s.role, None), []).append(s)
        self.loan_seq = 0
        self.recent = False
        self.batches_by_date: dict[dt.date, dict] = {}

    def pick(self, role: str, branch: str | None = None, active_only: bool = False) -> Staff:
        pool = self.by_role.get((role, branch)) or self.by_role[(role, None)]
        if active_only or self.recent:
            pool = [s for s in pool if s.active] or pool
        return self.rng.choice(pool)

    def build(self) -> Book:
        heads = [s for s in self.staff if s.role == "CreditManager"]
        if not heads:
            raise SystemExit("the workforce has no head of credit assessment")
        while len(self.book.borrowers) < self.target:
            branch = weighted(self.rng, BRANCH_WEIGHTS)
            borrower = self.new_borrower(branch, self.rng.random() < 0.08)
            for _ in range(self.rng.choices([1, 2, 3], weights=[0.62, 0.28, 0.1])[0]):
                if not self.history_loan(borrower):
                    break
        self.pipeline()
        self.fraud_ring()
        return self.book

    def new_borrower(self, branch: str, recent: bool, fields: dict | None = None) -> dict:
        p = self.person(branch)
        age = self.rng.randint(22, 62)
        dob = dt.date(self.today.year - age, self.rng.randint(1, 12), self.rng.randint(1, 28))
        business = self.rng.choice(list(BUSINESSES))
        product, words, low, high = BUSINESSES[business]
        income = Decimal(self.rng.randrange(low, high, 50))
        bank = weighted(self.rng, BANK_WEIGHTS)
        created_by = self.pick("LoanOfficer", branch)
        onboarded = self.today - dt.timedelta(days=self.rng.randint(5, 60) if recent else self.rng.randint(400, 1300))
        town = self.rng.choice(TOWNS[branch])
        registered = self.rng.random() < 0.45
        b = {
            "id": len(self.book.borrowers) + 1,
            "reference": f"SB-{len(self.book.borrowers) + 1:06d}",
            "full_name": p["display_name"],
            "mykad": mykad(self.rng, dob, p["gender"], self.taken_mykad),
            "date_of_birth": dob, "gender": p["gender"], "phone": mobile(self.rng), "email": None,
            "address_line": f"No. {self.rng.randint(1, 240)}, {self.rng.choice(STREETS)}", "town": town, "branch_code": branch,
            "business_name": f"{self.rng.choice(words)} {p['given_name'].split()[0]}", "business_type": business,
            "ssm_number": f"20{self.rng.randint(15, 25)}0{self.rng.randint(1, 3)}{self.rng.randrange(10**6, 10**7)}" if registered else None,
            "monthly_income": income, "monthly_expenses": r2(income * Decimal(self.rng.uniform(0.35, 0.62))),
            "bank_name": bank, "bank_account": account_number(self.rng, bank), "bank_account_holder": p["display_name"],
            "bank_changed_at": None, "bank_changed_by": None,
            "created_by": created_by.id, "created_at": dt.datetime.combine(onboarded, dt.time(9, 0)) + dt.timedelta(minutes=self.rng.randint(0, 480)),
            "_product": product, "_behaviour": self.rng.choices(["good", "late", "chronic", "default", "early"], weights=[76, 12, 5, 4, 3])[0],
            "_next": onboarded,
        }
        if fields:
            b.update(fields)
        b["updated_at"] = b["created_at"]
        self.book.borrowers.append(b)
        return b

    def bureau_report(self, borrower: dict, pulled: dt.datetime, by: Staff, behaviour: str) -> dict:
        ranges = {"good": (640, 830), "early": (660, 830), "late": (590, 720), "chronic": (560, 660), "default": (530, 650), "fraud": (610, 690)}
        low, high = ranges[behaviour]
        score = self.rng.randint(low, high)
        facilities = self.rng.choice([0, 0, 1, 1, 2, 3])
        report = {
            "id": len(self.book.bureau) + 1, "borrower_id": borrower["id"],
            "report_id": "CRA-" + hashlib.sha256(f"{borrower['mykad']}{pulled}".encode()).hexdigest()[:12].upper(),
            "pulled_at": pulled, "pulled_by": by.id, "score": score,
            "grade": next(g for floor, g in [(780, "A1"), (740, "A2"), (700, "B1"), (660, "B2"), (620, "C1"), (580, "C2"), (540, "D1"), (0, "D2")] if score >= floor),
            "open_facilities": facilities, "monthly_commitments": Decimal(facilities * self.rng.randrange(80, 320, 10)),
            "worst_arrears_months": 0 if score > 640 else self.rng.randint(0, 3), "enquiries_12m": self.rng.randint(0, 4),
            "special_attention": score < 560 and self.rng.random() < 0.3, "consent_reference": "",
        }
        self.book.bureau.append(report)
        return report

    def new_loan(self, borrower: dict, created: dt.datetime, amount: Decimal | None = None, product: str | None = None,
                 term: int | None = None) -> dict:
        code = product or (borrower["_product"] if self.rng.random() < 0.8 else self.rng.choice(["MBU", "MAG", "MBS"]))
        spec = PRODUCTS[code]
        if amount is None:
            if code == "MBS":
                amount = Decimal(self.rng.randrange(5000, 30001, 500))
            elif self.rng.random() < 0.55:
                amount = Decimal(self.rng.randrange(1000, 5001, 500))
            else:
                amount = Decimal(self.rng.randrange(5500, spec["max"] + 1, 500))
        capacity = max(Decimal(250), (borrower["monthly_income"] - borrower["monthly_expenses"]) * Decimal("0.4"))
        term = term or self.rng.choice([t for t in spec["terms"] if amount * (1 + spec["rate"] / 100 * t / 12) / t <= capacity] or spec["terms"][-1:])
        self.loan_seq += 1
        q = schedule(amount, spec["rate"], term, created.date())
        interest = total_interest(amount, spec["rate"], term)
        route = "FastTrack" if spec["fast"] and amount <= spec["fast"] else ("Standard" if amount <= 20000 else "CreditManager")
        creator = self.pick("LoanOfficer", borrower["branch_code"])
        loan = {
            "id": self.loan_seq, "reference": f"LN-{created.year}-{self.loan_seq:06d}", "borrower_id": borrower["id"], "product_code": code,
            "branch_code": borrower["branch_code"], "amount": amount, "term_months": term, "annual_flat_rate": spec["rate"],
            "total_interest": interest, "monthly_instalment": q[0]["principal_due"] + q[0]["interest_due"],
            "effective_rate": effective_rate(amount, [i["principal_due"] + i["interest_due"] for i in q]),
            "purpose": self.rng.choice(PURPOSES[code]), "collateral": self.rng.choice(COLLATERAL) if spec["secured"] else None,
            "route": route, "status": "Draft", "debt_service_ratio": None, "bureau_report_id": None, "created_by": creator.id, "created_at": created,
            "submitted_at": None, "assessed_by": None, "assessed_at": None, "recommendation": None, "assessment_note": None,
            "approved_by": None, "approved_at": None, "decision_note": None, "disbursement_batch_id": None, "disbursed_on": None,
            "paid_to_bank": None, "paid_to_account": None, "settled_on": None, "written_off_on": None, "written_off_by": None,
        }
        self.book.loans.append(loan)
        return loan

    def submit(self, loan: dict, borrower: dict, behaviour: str, when: dt.datetime) -> None:
        creator = next(s for s in self.staff if s.id == loan["created_by"])
        report = self.bureau_report(borrower, when, creator, behaviour)
        report["consent_reference"] = f"CONSENT-{loan['reference']}"
        disposable = borrower["monthly_income"] - borrower["monthly_expenses"]
        dsr = Decimal("999.99") if disposable <= 0 else min(Decimal("999.99"), r2((loan["monthly_instalment"] + report["monthly_commitments"]) * 100 / disposable))
        loan.update(status="Submitted", submitted_at=when, bureau_report_id=report["id"], debt_service_ratio=dsr)

    def passes_policy(self, loan: dict) -> bool:
        report = self.book.bureau[loan["bureau_report_id"] - 1]
        if loan["debt_service_ratio"] > MAX_DSR:
            return False
        return loan["route"] != "FastTrack" or report["score"] >= FAST_TRACK_SCORE

    def decide(self, loan: dict, when: dt.datetime, approve: bool = True, self_approve: bool | None = None) -> None:
        approve = approve and self.passes_policy(loan)
        if loan["route"] == "FastTrack":
            if self_approve is None:
                self_approve = self.rng.random() < 0.6
            approver = next(s for s in self.staff if s.id == loan["created_by"]) if self_approve else self.pick("LoanOfficer", loan["branch_code"])
        else:
            assessor = self.pick("CreditAssessor")
            loan.update(status="Assessed", assessed_by=assessor.id, assessed_at=when - dt.timedelta(hours=self.rng.randint(2, 30)),
                        recommendation="Approve" if approve else "Decline",
                        assessment_note=self.rng.choice(["Stable sales seen in bank statements; references confirmed by the branch",
                                                         "Seasonal income; repayments sized to the harvest cycle", "Existing customer with a clean record",
                                                         "Business visited by the officer; stock and premises verified"]) if approve else
                        self.rng.choice(["Debt service ratio too high for the declared income", "Bureau shows recent arrears with another lender",
                                         "Business not yet trading long enough"]))
            if loan["route"] == "CreditManager":
                approver = self.pick("CreditManager")
            else:
                approver = self.rng.choice([s for s in self.staff if s.role in ("CreditAssessor", "CreditManager") and s.id != assessor.id])
        reason = "Declined on credit assessment" if loan["route"] != "FastTrack" else "Declined at the branch: bureau score or affordability below policy"
        loan.update(status="Approved" if approve else "Rejected", approved_by=approver.id, approved_at=when, decision_note=None if approve else reason)

    def disburse(self, loan: dict, borrower: dict, on: dt.date) -> list[dict]:
        batch = self.batches_by_date.get(on)
        if batch is None:
            batch = {"id": len(self.book.batches) + 1, "reference": f"DB{on:%Y%m%d}-{len(self.book.batches) + 1:04d}", "value_date": on,
                     "loans": [], "created_by": self.pick("Finance", active_only=True).id,
                     "created_at": dt.datetime.combine(on, dt.time(10, 30))}
            self.batches_by_date[on] = batch
            self.book.batches.append(batch)
        batch["loans"].append((loan, borrower["bank_account_holder"], borrower["bank_name"], borrower["bank_account"]))
        rows = schedule(loan["amount"], loan["annual_flat_rate"], loan["term_months"], on)
        loan.update(status="Active", disbursement_batch_id=batch["id"], disbursed_on=on, paid_to_bank=borrower["bank_name"],
                    paid_to_account=borrower["bank_account"], total_interest=total_interest(loan["amount"], loan["annual_flat_rate"], loan["term_months"]),
                    monthly_instalment=rows[0]["principal_due"] + rows[0]["interest_due"],
                    effective_rate=effective_rate(loan["amount"], [r["principal_due"] + r["interest_due"] for r in rows]))
        for r in rows:
            r["loan_id"] = loan["id"]
        self.book.instalments.extend(rows)
        return rows

    def pay(self, loan: dict, rows: list[dict], amount: Decimal, on: dt.date) -> dict:
        result = allocate(rows, amount, on)
        poster = self.pick("Finance", active_only=True)
        channel = self.rng.choices(["DuitNow", "Cash", "FPX", "IBG", "Cheque"], weights=[48, 30, 12, 8, 2])[0]
        self.book.repayments.append({
            "id": len(self.book.repayments) + 1, "loan_id": loan["id"], "received_on": on, "amount": amount, "channel": channel,
            "reference": None if channel == "Cash" else f"{channel[:3].upper()}{len(self.book.repayments) + 1:010d}",
            "late_charge": result["late_charge"], "interest": result["interest"], "principal": result["principal"], "rebate": result["rebate"],
            "unapplied": result["unapplied"], "posted_by": poster.id,
            "posted_at": dt.datetime.combine(on, dt.time(16, 0)) + dt.timedelta(minutes=self.rng.randint(0, 90)),
        })
        if result["settled"]:
            loan.update(status="Settled", settled_on=on)
        return result

    def history_loan(self, borrower: dict) -> bool:
        start = borrower["_next"] + dt.timedelta(days=self.rng.randint(3, 40))
        oldest = self.today - dt.timedelta(days=36 * 30)
        if start < oldest:
            start = oldest + dt.timedelta(days=self.rng.randint(0, 120))
        if start > self.today - dt.timedelta(days=35):
            return False
        created = dt.datetime.combine(start, dt.time(9, 0)) + dt.timedelta(minutes=self.rng.randint(0, 420))
        behaviour = borrower["_behaviour"]
        loan = self.new_loan(borrower, created)
        self.submit(loan, borrower, behaviour, created + dt.timedelta(hours=self.rng.randint(1, 30)))
        decided = loan["submitted_at"] + dt.timedelta(hours=self.rng.randint(2, 96))
        if self.rng.random() < 0.04 or not self.passes_policy(loan):
            self.decide(loan, decided, approve=False)
            borrower["_next"] = decided.date() + dt.timedelta(days=120)
            return True
        self.decide(loan, decided)
        disbursed = decided.date() + dt.timedelta(days=self.rng.randint(1, 4))
        if disbursed >= self.today:
            return False
        rows = self.disburse(loan, borrower, disbursed)
        self.repay(loan, rows, behaviour)
        borrower["_next"] = loan["settled_on"] or self.today
        return loan["status"] == "Settled" and self.rng.random() < 0.7

    def repay(self, loan: dict, rows: list[dict], behaviour: str) -> None:
        stop_after = self.rng.randint(1, max(1, len(rows) - 2)) if behaviour == "default" else None
        settle_at = self.rng.randint(2, max(2, len(rows) - 1)) if behaviour == "early" else None
        for inst in rows:
            if inst["due_date"] >= self.today or loan["status"] != "Active":
                break
            if stop_after is not None and inst["number"] > stop_after:
                break
            if settle_at is not None and inst["number"] == settle_at:
                on = inst["due_date"] - dt.timedelta(days=self.rng.randint(1, 10))
                if on < self.today:
                    self.pay(loan, rows, settlement_quote(rows, on), on)
                break
            if behaviour == "good":
                delay = self.rng.choice([-5, -3, -1, 0, 0, 0, 1, 2, 4]) if self.rng.random() < 0.93 else self.rng.randint(5, 25)
            elif behaviour == "late":
                delay = self.rng.randint(4, 40)
            elif behaviour == "chronic":
                if self.rng.random() < 0.3:
                    continue
                delay = self.rng.randint(10, 75)
            else:
                delay = self.rng.randint(-2, 12)
            on = inst["due_date"] + dt.timedelta(days=delay)
            if on >= self.today:
                break
            due = outstanding(inst) + late_charge(inst, on)
            amount = due if behaviour != "chronic" or self.rng.random() < 0.5 else r2(due * Decimal(self.rng.uniform(0.4, 0.9)))
            if amount > 0:
                self.pay(loan, rows, amount, on)
        if loan["status"] == "Active":
            dpd = days_past_due(rows, self.today)
            if dpd > 0:
                self.collection_history(loan, rows, dpd)
            if dpd > 200 and self.rng.random() < 0.7:
                loan.update(status="WrittenOff", written_off_on=self.today - dt.timedelta(days=self.rng.randint(1, max(1, dpd - 185))),
                            written_off_by=self.pick("CreditManager").id)

    def collection_history(self, loan: dict, rows: list[dict], dpd: int) -> None:
        collector = (self.pick("Collections", loan["branch_code"], active_only=True) if ("Collections", loan["branch_code"]) in self.by_role
                     else self.pick("LoanOfficer", loan["branch_code"], active_only=True))
        oldest = min(i["due_date"] for i in rows if outstanding(i) > 0 and i["due_date"] < self.today)
        day = oldest + dt.timedelta(days=self.rng.randint(2, 7))
        notes = {"Call": ["No answer", "Borrower says sales slow this month", "Spoke to spouse; will pass message", "Number not reachable"],
                 "SMS": ["Reminder sent"], "Visit": ["Visited the stall; borrower away at the longhouse", "Met borrower; harvest delayed by floods"],
                 "Letter": ["First reminder letter posted", "Final notice posted"]}
        while day < self.today and len([a for a in self.book.actions if a["loan_id"] == loan["id"]]) < 8:
            kind = self.rng.choices(["Call", "SMS", "Visit", "Letter", "PromiseToPay"], weights=[40, 25, 12, 8, 15])[0]
            action = {"id": len(self.book.actions) + 1, "loan_id": loan["id"], "action_type": kind, "promise_date": None, "promise_amount": None,
                      "created_by": collector.id, "created_at": dt.datetime.combine(day, dt.time(11, 0)) + dt.timedelta(minutes=self.rng.randint(0, 300))}
            if kind == "PromiseToPay":
                action.update(outcome="Borrower promised to pay", promise_date=day + dt.timedelta(days=self.rng.randint(3, 21)),
                              promise_amount=loan["monthly_instalment"])
            else:
                action["outcome"] = self.rng.choice(notes[kind])
            self.book.actions.append(action)
            day += dt.timedelta(days=self.rng.randint(6, 25))

    def pipeline(self) -> None:
        self.recent = True
        plan = [("Draft", 6), ("SubmittedFast", 9), ("SubmittedStandard", 8), ("Assessed", 6), ("Approved", 10)]
        for state, count in plan:
            for _ in range(count):
                branch = weighted(self.rng, BRANCH_WEIGHTS)
                borrower = self.new_borrower(branch, True)
                created = dt.datetime.combine(self.today - dt.timedelta(days=self.rng.randint(0, 6)), dt.time(9, 0)) + dt.timedelta(minutes=self.rng.randint(0, 400))
                fast = state == "SubmittedFast" or (state == "Approved" and self.rng.random() < 0.5)
                amount = Decimal(self.rng.randrange(1500, 5001, 500)) if fast else Decimal(self.rng.randrange(6000, 18001, 500))
                loan = self.new_loan(borrower, created, amount=amount, product="MBU" if fast or self.rng.random() < 0.5 else "MAG")
                if state == "Draft":
                    continue
                self.submit(loan, borrower, "good", created + dt.timedelta(hours=1))
                if state in ("SubmittedFast", "SubmittedStandard"):
                    continue
                if state == "Assessed":
                    assessor = self.pick("CreditAssessor")
                    loan.update(status="Assessed", assessed_by=assessor.id, assessed_at=loan["submitted_at"] + dt.timedelta(hours=3),
                                recommendation="Approve", assessment_note="Income verified against three months of bank statements")
                    continue
                self.decide(loan, loan["submitted_at"] + dt.timedelta(hours=4))
                if loan["status"] == "Rejected":
                    loan.update(status="Submitted", approved_by=None, approved_at=None, decision_note=None, assessed_by=None,
                                assessed_at=None, recommendation=None, assessment_note=None)

    def fraud_ring(self) -> None:
        candidates = [s for s in self.staff if s.role == "LoanOfficer" and s.branch == "BTU-BR" and s.active]
        officer = self.rng.choice(candidates or [s for s in self.staff if s.role == "LoanOfficer" and s.active])
        mules = []
        for _ in range(2):
            bank = self.rng.choice(["Maybank", "BSN", "Bank Rakyat"])
            mules.append((bank, account_number(self.rng, bank), self.person(officer.branch)["display_name"]))
        base_phone = self.rng.randrange(1000000, 9999990)
        start = self.today - dt.timedelta(days=self.rng.randint(200, 230))
        for n in range(7):
            bank, account, holder = mules[n % 2]
            fields = {"phone": f"014-{base_phone + n}", "business_type": "Sundry shop", "monthly_income": Decimal(self.rng.randrange(4200, 5200, 100)),
                      "bank_name": bank, "bank_account": account, "bank_account_holder": holder, "created_by": officer.id,
                      "_behaviour": "fraud", "town": TOWNS[officer.branch][0]}
            borrower = self.new_borrower(officer.branch, False, fields)
            borrower["monthly_expenses"] = r2(borrower["monthly_income"] * Decimal("0.4"))
            borrower["business_name"] = f"Kedai Runcit {borrower['full_name'].split()[0]}"
            created = dt.datetime.combine(start + dt.timedelta(days=n * 9), dt.time(15, 30)) + dt.timedelta(minutes=self.rng.randint(0, 90))
            borrower["created_at"] = borrower["updated_at"] = created - dt.timedelta(minutes=40)
            loan = self.new_loan(borrower, created, amount=Decimal(self.rng.choice([4500, 4800, 5000])), product="MBU", term=12)
            loan["created_by"] = officer.id
            self.submit(loan, borrower, "fraud", created + dt.timedelta(minutes=12))
            self.decide(loan, created + dt.timedelta(minutes=25), self_approve=True)
            rows = self.disburse(loan, borrower, created.date() + dt.timedelta(days=1))
            first = rows[0]
            self.pay(loan, rows, outstanding(first), first["due_date"])
            self.collection_history(loan, rows, days_past_due(rows, self.today))
            self.book.fraud_labels.append({"loan_reference": loan["reference"], "borrower_reference": borrower["reference"],
                                           "officer": officer.username, "payout_account": f"{bank} {account}", "pattern": "fictitious borrower, self-approved fast-track, first payment default"})


def disbursement_file(batch: dict) -> tuple[str, str]:
    total = sum((loan["amount"] for loan, *_ in batch["loans"]), Decimal(0))
    lines = [f"H,SENDERA MICROLEND SDN BHD,{batch['reference']},{batch['value_date']:%Y%m%d},{len(batch['loans'])},{total:.2f}"]
    for loan, holder, bank, account in batch["loans"]:
        mode = "DUITNOW" if loan["amount"] <= 10000 else "IBG"
        lines.append(f"D,{holder.replace(',', ' ')},{bank},{account},{loan['amount']:.2f},{loan['reference']},{mode},Loan disbursement {loan['reference']}")
    lines.append(f"T,{len(batch['loans'])},{total:.2f}")
    return f"SENDERA_BULKPAY_{batch['reference']}.csv", "\r\n".join(lines) + "\r\n"


def person_factory(population_dir: Path, seed: int):
    sys.path.insert(0, str(population_dir))
    import generate

    gen = generate.Generator(generate.load_yaml("org-model.yaml"), generate.load_yaml("names.yaml"), seed)
    return gen.make_person
