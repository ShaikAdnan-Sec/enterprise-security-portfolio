import random

import pytest

from helpers import Customer, PasswordChanged, Session, login, read_secret


@pytest.fixture(scope="session")
def credentials():
    return [Customer(r["customer_id"], r["username"], r["password"], "e2e-" + r["customer_id"]) for r in read_secret("customer-credentials.csv")]


@pytest.fixture(scope="session")
def pool(credentials):
    taken = set()
    shuffled = random.sample(credentials[2:-1], len(credentials) - 3)

    def take(currency="MYR", kyc_level="Full"):
        for customer in shuffled:
            if customer.customer_id in taken:
                continue
            if not customer.username.startswith("+600" if currency == "MYR" else "+650"):
                continue
            try:
                session = Session(customer, login(customer))
            except PasswordChanged:
                taken.add(customer.customer_id)
                continue
            profile = session.me()
            if profile["currency"] == currency and profile["kyc_level"] == kyc_level and profile["status"] == "Active":
                taken.add(customer.customer_id)
                return session
        raise AssertionError("no suitable customer left")

    return take


@pytest.fixture(scope="session")
def merchant_keys():
    return read_secret("merchant-api-keys.csv")
