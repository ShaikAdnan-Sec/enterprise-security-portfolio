import hashlib
import hmac
import secrets

from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
from cryptography.hazmat.primitives.ciphers import Cipher, modes

KEY_VARIANTS = {
    "ZPK": 0xA6,
    "TPK": 0x5A,
    "TAK": 0x6A,
    "PVK": 0xDE,
}


class KeyParityError(ValueError):
    pass


class PinBlockError(ValueError):
    pass


def _ecb(key: bytes, data: bytes, decrypt: bool = False) -> bytes:
    if len(key) == 8:
        key = key * 3
    elif len(key) == 16:
        key = key + key[:8]
    cipher = Cipher(TripleDES(key), modes.ECB())
    op = cipher.decryptor() if decrypt else cipher.encryptor()
    return op.update(data) + op.finalize()


def encrypt(key: bytes, data: bytes) -> bytes:
    return _ecb(key, data)


def decrypt(key: bytes, data: bytes) -> bytes:
    return _ecb(key, data, decrypt=True)


def with_odd_parity(key: bytes) -> bytes:
    out = bytearray()
    for b in key:
        b &= 0xFE
        out.append(b | (bin(b).count("1") % 2 == 0))
    return bytes(out)


def has_odd_parity(key: bytes) -> bool:
    return all(bin(b).count("1") % 2 == 1 for b in key)


def random_key(length: int = 16) -> bytes:
    return with_odd_parity(secrets.token_bytes(length))


def check_value(key: bytes) -> str:
    return encrypt(key, bytes(8))[:3].hex().upper()


def _variant(lmk: bytes, key_type: str) -> bytes:
    if key_type not in KEY_VARIANTS:
        raise ValueError(f"unknown key type {key_type}")
    return bytes([lmk[0] ^ KEY_VARIANTS[key_type]]) + lmk[1:]


def wrap(lmk: bytes, key_type: str, key: bytes) -> str:
    return "U" + encrypt(_variant(lmk, key_type), key).hex().upper()


def unwrap(lmk: bytes, key_type: str, cryptogram: str) -> bytes:
    if len(cryptogram) != 33 or cryptogram[0] != "U":
        raise ValueError("key cryptogram must be U followed by 32 hex digits")
    key = decrypt(_variant(lmk, key_type), bytes.fromhex(cryptogram[1:]))
    if not has_odd_parity(key):
        raise KeyParityError(key_type)
    return key


def account_number(pan: str) -> str:
    return pan[-13:-1]


def pin_block(pin: str, pan: str) -> bytes:
    if not (4 <= len(pin) <= 12 and pin.isdigit()):
        raise PinBlockError("PIN must be 4 to 12 digits")
    pin_field = bytes.fromhex(f"0{len(pin):X}{pin}".ljust(16, "F"))
    pan_field = bytes.fromhex("0000" + account_number(pan))
    return bytes(a ^ b for a, b in zip(pin_field, pan_field))


def pin_from_block(block: bytes, pan: str) -> str:
    pan_field = bytes.fromhex("0000" + account_number(pan))
    clear = bytes(a ^ b for a, b in zip(block, pan_field)).hex().upper()
    length = int(clear[1], 16)
    if clear[0] != "0" or not 4 <= length <= 12:
        raise PinBlockError("not an ISO format 0 PIN block")
    pin, filler = clear[2 : 2 + length], clear[2 + length :]
    if not pin.isdigit() or set(filler) - {"F"}:
        raise PinBlockError("PIN block does not contain valid values")
    return pin


DECIMALISATION_TABLE = "0123456789012345"


def ibm_natural_pin(pvk: bytes, validation: str, length: int, table: str = DECIMALISATION_TABLE) -> str:
    block = encrypt(pvk, bytes.fromhex(validation + "F" * (16 - len(validation)))).hex().upper()
    return "".join(table[int(c, 16)] for c in block)[:length]


def ibm_offset(pvk: bytes, validation: str, pin: str, table: str = DECIMALISATION_TABLE) -> str:
    natural = ibm_natural_pin(pvk, validation, len(pin), table)
    return "".join(str((int(p) - int(n)) % 10) for p, n in zip(pin, natural)).ljust(12, "F")


def ibm_verify(pvk: bytes, validation: str, pin: str, offset: str, table: str = DECIMALISATION_TABLE) -> bool:
    natural = ibm_natural_pin(pvk, validation, len(pin), table)
    return all((int(n) + int(o)) % 10 == int(p) for n, o, p in zip(natural, offset, pin))


def retail_mac(key: bytes, data: bytes) -> bytes:
    if len(data) % 8:
        data += bytes(8 - len(data) % 8)
    k1, k2 = key[:8], key[8:16]
    chain = bytes(8)
    for i in range(0, len(data), 8):
        block = bytes(a ^ b for a, b in zip(chain, data[i : i + 8]))
        chain = encrypt(k1, block)
    return encrypt(k1, decrypt(k2, chain))


def luhn_digit(partial: str) -> str:
    total = 0
    for i, ch in enumerate(reversed(partial)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def luhn_valid(pan: str) -> bool:
    return pan.isdigit() and luhn_digit(pan[:-1]) == pan[-1]


def pan_token(key: bytes, pan: str) -> str:
    return hmac.new(key, pan.encode(), hashlib.sha256).hexdigest()
