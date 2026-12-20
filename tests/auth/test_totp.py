import hashlib

import pytest

from shieldon.auth.base32 import Base32
from shieldon.auth.recovery_codes import RecoveryCodes
from shieldon.auth.totp import Totp


# RFC 6238 appendix B, SHA-1, with its seed "12345678901234567890".
@pytest.mark.parametrize(
    ("time", "expected"),
    [
        (59, "94287082"),
        (1111111109, "07081804"),
        (1111111111, "14050471"),
        (1234567890, "89005924"),
        (2000000000, "69279037"),
        (20000000000, "65353130"),
    ],
)
def test_matches_the_rfc_6238_test_vectors(time: int, expected: str) -> None:
    key = b"12345678901234567890"

    assert Totp.at(key, Totp.step(time), 8) == expected
    assert Totp.code(Base32.encode(key), time) == expected[-6:]


@pytest.mark.parametrize(
    ("data", "text"),
    [
        (b"f", "MY"),
        (b"fo", "MZXQ"),
        (b"foo", "MZXW6"),
        (b"foob", "MZXW6YQ"),
        (b"fooba", "MZXW6YTB"),
        (b"foobar", "MZXW6YTBOI"),
    ],
)
def test_encodes_and_decodes_base32_as_rfc_4648_does(data: bytes, text: str) -> None:
    assert Base32.encode(data) == text
    assert Base32.decode(text) == data
    assert Base32.decode(text.lower() + "====") == data


@pytest.mark.parametrize("text", ["", "====", "MZ1W", "MZ!W"])
def test_refuses_what_is_not_base32(text: str) -> None:
    with pytest.raises(ValueError, match=r"^Not a base32 string\.$"):
        Base32.decode(text)


def test_decodes_lengths_strict_decoders_refuse_dropping_the_leftover_bits() -> None:
    assert Base32.decode("M") == b""
    assert Base32.decode("MZX") == b"f"
    assert Base32.decode("MZ XW 6") == b"foo"


def test_makes_160_bit_secrets() -> None:
    secret = Totp.secret()

    assert len(secret) == 32
    assert set(secret) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567")
    assert len(Base32.decode(secret)) == 20
    assert Totp.secret() != secret


def test_accepts_a_code_one_step_either_side_and_never_one_step_again() -> None:
    secret = Base32.encode(b"12345678901234567890")
    time = 1111111111
    step = Totp.step(time)

    assert Totp.verify(secret, "050471", time) == step
    assert Totp.verify(secret, "050 471", time) == step
    assert Totp.verify(secret, Totp.code(secret, time - 30), time) == step - 1
    assert Totp.verify(secret, Totp.code(secret, time + 30), time) == step + 1
    assert Totp.verify(secret, Totp.code(secret, time - 60), time) is None
    assert Totp.verify(secret, Totp.code(secret, time + 60), time) is None
    # Replays: the step used last, or an earlier one, is refused.
    assert Totp.verify(secret, "050471", time, step) is None
    assert Totp.verify(secret, Totp.code(secret, time - 30), time, step - 1) is None
    assert Totp.verify(secret, Totp.code(secret, time + 30), time, step) == step + 1
    assert Totp.verify(secret, "12345", time) is None
    assert Totp.verify(secret, "abcdef", time) is None
    assert Totp.verify(secret, "0504711", time) is None
    full_width = "".join(chr(0xFF10 + int(digit)) for digit in "050471")
    assert Totp.verify(secret, full_width, time) is None


def test_rounds_steps_toward_zero_as_php_intdiv() -> None:
    assert Totp.step(59) == 1
    assert Totp.step(-59) == -1
    assert len(Totp.at(b"key", -1)) == 6


def test_writes_the_otpauth_uri_authenticator_apps_read() -> None:
    assert Totp.uri("JBSWY3DPEHPK3PXP", "Shieldon (Example)", "admin@example") == (
        "otpauth://totp/Shieldon%20%28Example%29:admin%40example?secret=JBSWY3DPEHPK3PXP"
        "&issuer=Shieldon%20%28Example%29&algorithm=SHA1&digits=6&period=30"
    )


def test_makes_single_use_recovery_codes_kept_as_hashes() -> None:
    codes = RecoveryCodes.generate()
    hashes = RecoveryCodes.hash_all(codes)

    assert len(codes) == 10
    assert len(set(codes)) == 10
    assert len(codes[0]) == 11
    assert codes[0][5] == "-"
    assert set(codes[0].replace("-", "")) <= set("abcdefghjkmnpqrstuvwxyz23456789")
    assert hashes[0] == hashlib.sha256(codes[0].replace("-", "").encode()).hexdigest()
    assert len(RecoveryCodes.generate(3)) == 3

    left = RecoveryCodes.redeem(hashes, codes[3].replace("-", " ").upper())

    assert left is not None
    assert len(left) == 9
    assert hashes[3] not in left
    assert RecoveryCodes.redeem(left, codes[3]) is None
    assert RecoveryCodes.redeem(hashes, "aaaaa-aaaaa") is None
