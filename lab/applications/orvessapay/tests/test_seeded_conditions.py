import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import httpx

from helpers import API, TELCO, Customer, Session, headers, inbox, login, wait_for_code


def test_sc34_transaction_detail_returns_another_customers_record(pool):
    victim, other = pool(), pool()
    record = victim.top_up("21.00")
    response = other.get(f"/v1/transactions/{record['tx_id']}")
    assert response.status_code == 200
    assert response.json()["credit_wallet"] == victim.me()["wallet_id"]


def test_sc35_repeated_failures_never_lock_the_account(credentials):
    customer = credentials[-1]
    for _ in range(25):
        failed = httpx.post(f"{API}/v1/auth/login", json={"username": customer.username, "password": "wrong-" + uuid.uuid4().hex},
                            headers=headers(), timeout=30)
        assert failed.status_code == 401
    assert login(customer)


def test_sc84_the_public_login_endpoint_is_not_rate_limited():
    def attempt(_):
        return httpx.post(f"{API}/v1/auth/login", json={"username": "+60000000001", "password": uuid.uuid4().hex}, timeout=30).status_code

    with ThreadPoolExecutor(max_workers=20) as executor:
        statuses = set(executor.map(attempt, range(200)))
    assert statuses == {401}


def test_sc66_concurrent_claims_for_one_top_up_are_all_credited(pool):
    outcomes = []
    for _ in range(30):
        session = pool()
        topup = session.top_up("100.00")
        clients = [httpx.Client(base_url=API, headers=headers(session.token, session.customer.device), timeout=30) for _ in range(15)]
        for client in clients:
            assert client.get("/v1/me").status_code == 200
        barrier = threading.Barrier(len(clients))

        def claim(client):
            barrier.wait()
            return client.post("/v1/promotions/TOPUP5/claims", json={"topup_tx_id": topup["tx_id"]}).status_code

        with ThreadPoolExecutor(max_workers=len(clients)) as executor:
            statuses = list(executor.map(claim, clients))
        for client in clients:
            client.close()
        outcomes.append(sorted(statuses))
        if statuses.count(201) > 1:
            return
    raise AssertionError(f"concurrent claims were serialised; SC-66 is no longer present: {outcomes}")


def test_sc67_sim_swap_then_sms_recovery_takes_over_the_wallet(pool):
    victim, mule = pool(), pool()
    victim.top_up("75.00")
    original_sim = victim.customer.sim
    alerts_before = len(inbox(original_sim))
    attacker_sim = "sim-attacker-" + uuid.uuid4().hex[:8]
    attacker_device = "attacker-" + uuid.uuid4().hex[:8]
    swapped = httpx.put(f"{TELCO}/v1/numbers/{victim.customer.username}/sim", json={"sim_id": attacker_sim, "reason": "lost phone"})
    assert swapped.status_code == 200

    started = httpx.post(f"{API}/v1/auth/recovery", json={"username": victim.customer.username}, headers=headers(device=attacker_device))
    assert started.status_code == 202
    code = wait_for_code(attacker_sim, 0)
    new_password = uuid.uuid4().hex
    taken = httpx.post(f"{API}/v1/auth/recovery/verify",
                       json={"challenge_id": started.json()["challenge_id"], "code": code, "new_password": new_password},
                       headers=headers(device=attacker_device))
    assert taken.status_code == 200
    attacker = Session(Customer(victim.customer.customer_id, victim.customer.username, new_password, attacker_device), taken.json()["access_token"])
    amount = min(Decimal(attacker.balance()), Decimal("70.00"))
    drained = attacker.post("/v1/transfers", json={"to_phone": mule.customer.username, "amount": f"{amount:.2f}"})
    assert drained.status_code == 201 and drained.json()["status"] == "SUCCESS"
    assert len(inbox(original_sim)) == alerts_before
