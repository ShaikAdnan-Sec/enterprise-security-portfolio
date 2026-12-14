import os
import re
import time
from dataclasses import replace
from pathlib import Path

import pytest

from cardsim import crypto
from cardsim.terminal import Terminal
from conftest import HOST, PORT, tranlog

LOG_DIR = Path(os.environ.get("SWITCH_LOG_DIR", "/switch-logs"))


def logged_terminal_message(terminal_id: str, stan: str, attempts: int = 20) -> dict:
    for _ in range(attempts):
        for path in sorted(LOG_DIR.glob("q2*.log")):
            for block in path.read_text(errors="replace").split("<isomsg")[1:]:
                fields = dict(re.findall(r'<field id="(\d+)" value="([^"]*)"', block))
                if fields.get("11") == stan and fields.get("41") == terminal_id and "64" in fields:
                    return fields
        time.sleep(0.25)
    return {}


def test_sc90_switch_log_files_keep_card_numbers_track_data_and_pin_blocks(terminal, card):
    request, resp = terminal.purchase(card, 2345)
    assert resp["39"] == "00"
    logged = logged_terminal_message(request["41"], request["11"])
    assert logged["2"] == card.pan
    assert logged["35"] == card.track2
    assert logged["52"].upper() == request["52"]


def test_sc91_one_pin_key_for_the_whole_fleet_exposes_every_pin_in_the_logs(fleet, card, switch_db):
    distinct, total = switch_db.execute(
        "SELECT count(DISTINCT tpk_check_value), count(*) FROM terminals"
    ).fetchone()
    assert total > 50 and distinct == 1
    victim, attacker = fleet[5], fleet[-1]
    assert victim.terminal_id != attacker.terminal_id
    with Terminal(HOST, PORT, victim) as term:
        request, resp = term.purchase(card, 3456)
    assert resp["39"] == "00"
    logged = logged_terminal_message(request["41"], request["11"])
    block = crypto.decrypt(attacker.tpk, bytes.fromhex(logged["52"]))
    assert crypto.pin_from_block(block, logged["2"]) == card.pin


def test_sc92_a_message_without_a_mac_is_accepted(fleet, card, switch_db):
    with Terminal(HOST, PORT, fleet[7], sign=False) as term:
        request, resp = term.purchase(card, 4567)
    assert "64" not in request and resp["39"] == "00"
    row = tranlog(switch_db, request["41"], request["11"])
    assert row["response_code"] == "00" and not row["mac_verified"]


def test_sc92_forged_terminal_without_keys_can_take_payments(fleet, card):
    stolen_identity = replace(fleet[9], tak=crypto.random_key())
    with Terminal(HOST, PORT, stolen_identity, sign=False) as term:
        _, resp = term.purchase(card, 1500, include_pin=False)
    assert resp["39"] == "00"


@pytest.mark.standin
def test_sc93_stand_in_approves_any_amount_while_the_network_is_down(terminal, card, switch_db):
    request, resp = terminal.purchase(card, card.balance_sen + 5_000_000)
    assert resp["39"] == "00" and resp["38"].startswith("S")
    row = tranlog(switch_db, request["41"], request["11"])
    assert row["stand_in"] and row["network_response_code"] is None
