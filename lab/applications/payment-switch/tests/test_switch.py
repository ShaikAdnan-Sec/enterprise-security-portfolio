import random
from dataclasses import replace
from datetime import datetime

from cardsim import crypto
from cardsim.terminal import Terminal, wrong_pin
from conftest import HOST, PORT, stranger_keys, tranlog


def test_echo(terminal):
    resp = terminal.echo()
    assert resp["t"] == "0810" and resp["39"] == "00"


def test_chip_and_pin_purchase_is_approved_and_logged_without_the_card_number(terminal, card, switch_db):
    request, resp = terminal.purchase(card, 4590)
    assert resp["t"] == "0210" and resp["39"] == "00"
    assert len(resp["38"]) == 6 and len(resp["37"]) == 12
    assert "2" not in resp and "35" not in resp
    row = tranlog(switch_db, request["41"], request["11"])
    assert row["response_code"] == "00" and row["mac_verified"] and row["pin_present"]
    assert (row["pan_first6"], row["pan_last4"]) == (card.pan[:6], card.pan[-4:])
    assert card.pan not in " ".join(str(v) for v in row.values())


def test_wrong_pin_is_declined(terminal, card):
    _, resp = terminal.purchase(card, 1000, pin=wrong_pin(card.pin))
    assert resp["39"] == "55"


def test_insufficient_funds(terminal, card):
    _, resp = terminal.purchase(card, card.balance_sen + 1_000_000)
    assert resp["39"] == "51"


def test_lost_blocked_and_expired_cards_are_declined(terminal, cards):
    today = datetime.now().strftime("%y%m")
    expected = {"lost": "41", "stolen": "43", "blocked": "62"}
    for status, code in expected.items():
        match = next((c for c in cards if c.status == status), None)
        if match:
            _, resp = terminal.purchase(match, 1000)
            assert resp["39"] == code, status
    expired = next(c for c in cards if c.status == "active" and c.expiry < today)
    _, resp = terminal.purchase(expired, 1000)
    assert resp["39"] == "54"


def test_contactless_needs_a_pin_above_rm250(terminal, card):
    _, small = terminal.purchase(card, 12000, include_pin=False)
    _, large = terminal.purchase(card, 30000, include_pin=False)
    assert small["39"] == "00" and large["39"] == "55"


def test_unknown_inactive_and_mismatched_terminals_are_refused(card, fleet, inactive_terminals):
    other = next(t for t in fleet if t.merchant_id != fleet[0].merchant_id)
    cases = [
        stranger_keys("79999999", fleet[0].merchant_id),
        *inactive_terminals[:1],
        replace(fleet[0], merchant_id=other.merchant_id),
    ]
    for keys in cases:
        with Terminal(HOST, PORT, keys) as term:
            _, resp = term.purchase(card, 1000)
            assert resp["39"] == "03", keys.terminal_id


def test_a_tampered_mac_is_rejected(fleet, card):
    keys = fleet[1]
    forged = replace(keys, tak=crypto.random_key())
    with Terminal(HOST, PORT, forged) as term:
        _, resp = term.purchase(card, 1000)
    assert resp["39"] == "63"


def test_a_pin_block_under_the_wrong_key_is_declined(fleet, card):
    keys = fleet[2]
    wrong_tpk = replace(keys, tpk=crypto.random_key())
    with Terminal(HOST, PORT, wrong_tpk) as term:
        _, resp = term.purchase(card, 1000)
    assert resp["39"] == "55"


def test_card_with_no_route_is_declined(terminal, card):
    body = "999999" + "0" * 9
    stray = replace(card, pan=body + crypto.luhn_digit(body))
    _, resp = terminal.purchase(stray, 1000)
    assert resp["39"] == "14"


def test_reversal_returns_the_funds_and_marks_the_original(terminal, card, switch_db, network_db):
    balance = lambda: network_db.execute("SELECT balance_sen FROM cards WHERE pan = %s", (card.pan,)).fetchone()[0]
    before = balance()
    request, resp = terminal.purchase(card, 7777)
    assert resp["39"] == "00"
    assert balance() == before - 7777
    reversal = terminal.reverse(request)
    assert reversal["t"] == "0410" and reversal["39"] == "00"
    assert balance() == before
    original = tranlog(switch_db, request["41"], request["11"])
    assert original["reversed_at"] is not None


def test_mixed_traffic_only_produces_expected_responses(fleet, cards):
    from cardsim.terminal import traffic
    tally = traffic(HOST, PORT, fleet, cards, 150, random.randint(1, 10_000))
    allowed = {"00", "41", "43", "51", "54", "55", "62", "75", "reversal_00"}
    assert set(tally) <= allowed, tally
    assert tally.get("00", 0) > 100
