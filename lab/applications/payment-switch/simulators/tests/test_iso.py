from cardsim import crypto, iso
from cardsim.terminal import Card, Terminal, TerminalKeys


def test_round_trip():
    doc = {"t": "0800", "7": "1213101010", "11": "000001", "70": "301"}
    assert {k: v for k, v in iso.unpack(iso.pack(doc)).items() if k not in ("p", "1")} == doc


def test_mac_field_follows_the_bitmap():
    assert iso.mac_field({"t": "0200", "2": "4111111111111111"}) == "64"
    assert iso.mac_field({"t": "0400", "90": "0" * 42}) == "128"


def test_mac_input_excludes_the_mac_itself():
    doc = {"t": "0200", "3": "000000", "4": "000000001000", "11": "000123"}
    signed = dict(doc, **{"64": "ABCDEF0123456789"})
    assert iso.mac_input(doc) == iso.mac_input(signed)
    assert iso.pack(dict(doc, **{"64": "0" * 16})).startswith(iso.mac_input(doc))


def test_terminal_builds_a_signed_chip_and_pin_purchase(monkeypatch):
    keys = TerminalKeys("70000001", "OFGMY0000100000", crypto.random_key(), crypto.random_key())
    term = Terminal("unused", 0, keys)
    sent = {}

    def fake_exchange(doc):
        doc[iso.mac_field(doc)] = crypto.retail_mac(keys.tak, iso.mac_input(doc)).hex().upper()
        sent.update(doc)
        return {"t": "0210", "39": "00"}

    monkeypatch.setattr(term, "exchange", fake_exchange)
    card = Card("4761730012345671", "2912", "482913")
    request, response = term.purchase(card, 12345)
    assert response["39"] == "00"
    assert sent["22"] == "051" and sent["35"] == "4761730012345671=291220100000"
    assert crypto.pin_from_block(crypto.decrypt(keys.tpk, bytes.fromhex(sent["52"])), card.pan) == "482913"
    assert sent["64"] == crypto.retail_mac(keys.tak, iso.mac_input(sent)).hex().upper()
