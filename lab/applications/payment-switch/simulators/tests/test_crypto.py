import pytest

from cardsim import crypto

LMK = crypto.with_odd_parity(bytes.fromhex("0123456789ABCDEFFEDCBA9876543210"))


def test_des_matches_the_fips_81_example():
    assert crypto.encrypt(bytes.fromhex("0123456789ABCDEF"), b"Now is t").hex() == "3fa40e8a984d4815"


def test_retail_mac_matches_iso_9797_1_annex_b_algorithm_3():
    key = bytes.fromhex("0123456789ABCDEFFEDCBA9876543210")
    assert crypto.retail_mac(key, b"Now is the time for all ").hex().upper() == "A1C72E74EA3FA9B6"


def test_iso_format_0_pin_block():
    block = crypto.pin_block("1234", "4111111111111111")
    assert block.hex().upper() == "041225EEEEEEEEEE"
    assert crypto.pin_from_block(block, "4111111111111111") == "1234"


def test_pin_block_with_the_wrong_account_is_rejected():
    block = crypto.pin_block("123456", "4761730012345678")
    with pytest.raises(crypto.PinBlockError):
        crypto.pin_from_block(block, "4761730099999990")


def test_generated_keys_have_odd_parity_and_a_check_value():
    key = crypto.random_key()
    assert crypto.has_odd_parity(key)
    assert len(crypto.check_value(key)) == 6


def test_a_key_only_unwraps_as_its_own_type():
    key = crypto.random_key()
    cryptogram = crypto.wrap(LMK, "TPK", key)
    assert crypto.unwrap(LMK, "TPK", cryptogram) == key
    with pytest.raises(crypto.KeyParityError):
        crypto.unwrap(LMK, "TAK", cryptogram)


def test_ibm_3624_offset_verifies_only_the_right_pin():
    pvk = crypto.random_key()
    offset = crypto.ibm_offset(pvk, "123456789012", "975310")
    assert offset.endswith("FFFFFF")
    assert crypto.ibm_verify(pvk, "123456789012", "975310", offset)
    assert not crypto.ibm_verify(pvk, "123456789012", "975311", offset)


def test_luhn():
    assert crypto.luhn_valid("4111111111111111")
    assert not crypto.luhn_valid("4111111111111112")
    assert crypto.luhn_digit("411111111111111") == "1"
