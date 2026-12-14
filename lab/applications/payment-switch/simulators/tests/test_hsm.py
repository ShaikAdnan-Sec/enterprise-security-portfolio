from cardsim import crypto
from cardsim.hsm import SecurityModule

LMK = crypto.with_odd_parity(bytes.fromhex("0123456789ABCDEFFEDCBA9876543210"))
PAN = "4761730012345671"


def keys():
    tpk, zpk, tak, pvk = (crypto.random_key() for _ in range(4))
    wrapped = {
        "TPK": crypto.wrap(LMK, "TPK", tpk),
        "ZPK": crypto.wrap(LMK, "ZPK", zpk),
        "TAK": crypto.wrap(LMK, "TAK", tak),
        "PVK": crypto.wrap(LMK, "PVK", pvk),
    }
    return {"TPK": tpk, "ZPK": zpk, "TAK": tak, "PVK": pvk}, wrapped


def test_diagnostics_reports_the_lmk_check_value():
    reply = SecurityModule(LMK).execute("NC")
    assert reply.startswith("ND00" + crypto.check_value(LMK))


def test_translates_a_pin_block_from_the_terminal_key_to_the_zone_key():
    clear, wrapped = keys()
    under_tpk = crypto.encrypt(clear["TPK"], crypto.pin_block("482913", PAN)).hex().upper()
    account = crypto.account_number(PAN)
    reply = SecurityModule(LMK).execute(f"CA{wrapped['TPK']}{wrapped['ZPK']}12{under_tpk}0101{account}")
    assert reply[:4] == "CB00" and reply[4:6] == "06"
    under_zpk = bytes.fromhex(reply[6:22])
    assert crypto.pin_from_block(crypto.decrypt(clear["ZPK"], under_zpk), PAN) == "482913"


def test_rejects_a_mac_key_presented_as_a_pin_key():
    clear, wrapped = keys()
    under_tpk = crypto.encrypt(clear["TPK"], crypto.pin_block("482913", PAN)).hex().upper()
    reply = SecurityModule(LMK).execute(f"CA{wrapped['TAK']}{wrapped['ZPK']}12{under_tpk}0101{crypto.account_number(PAN)}")
    assert reply == "CB10"


def test_verifies_a_pin_with_the_ibm_offset_method():
    clear, wrapped = keys()
    account = crypto.account_number(PAN)
    offset = crypto.ibm_offset(clear["PVK"], account, "482913")
    hsm = SecurityModule(LMK)
    for pin, expected in (("482913", "EB00"), ("482914", "EB01")):
        block = crypto.encrypt(clear["ZPK"], crypto.pin_block(pin, PAN)).hex().upper()
        command = f"EA{wrapped['ZPK']}{wrapped['PVK']}12{block}0106{account}{crypto.DECIMALISATION_TABLE}{account}{offset}"
        assert hsm.execute(command) == expected


def test_generates_and_verifies_a_mac():
    clear, wrapped = keys()
    data = b"0200 example message body"
    hsm = SecurityModule(LMK)
    generated = hsm.execute(f"M6{wrapped['TAK']}{len(data):04X}{data.hex()}")
    assert generated[:4] == "M700"
    mac = generated[4:]
    assert mac == crypto.retail_mac(clear["TAK"], data).hex().upper()
    assert hsm.execute(f"M8{wrapped['TAK']}{len(data):04X}{data.hex()}{mac}") == "M900"
    assert hsm.execute(f"M8{wrapped['TAK']}{len(data):04X}{data.hex()}{'0' * 16}") == "M901"


def test_malformed_and_unknown_commands():
    hsm = SecurityModule(LMK)
    assert hsm.execute("CA") == "CB15"
    assert hsm.execute("QQ") == "ZZ68"
