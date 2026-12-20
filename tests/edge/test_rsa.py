"""The RS256 signer GoogleServiceAccount uses: Python-only, PHP had openssl_sign().

Checked against signatures OpenSSL made with the test key
("openssl dgst -sha256 -sign tests/data/google_test_key.pem").
"""

import base64
import dataclasses
import pickle
import secrets
from pathlib import Path

import pytest

from shieldon.edge import _rsa
from shieldon.edge._rsa import RsaPrivateKey, load_private_key

DATA = Path(__file__).resolve().parent.parent / "data"
PKCS8 = (DATA / "google_test_key.pem").read_text()
PKCS1 = (DATA / "google_test_key_pkcs1.pem").read_text()
MODULUS = int((DATA / "google_test_key.modulus").read_text(), 16)

OPENSSL_VECTOR = base64.b64decode(
    "4fWYgw4bOxLmamf1P24fuusMV/RuGqXOCuysU48fLIFNNUWssjYG7QuXYtegCOm+gpR36RPHKg+wnovEFpTnyMCb"
    "T2hrbghJb67v86RMYux+xGfZ0L3EbeGJpZ6kYpsHKl39mQF59QEXQRYYTYvTsJbRCj7E1Yra++TBz7c6jY7cpQaV"
    "iomLTvOG0NIKC4mu85xvmOW91DdStsbar/NDlhJz15bXk8jSRI1KyDW3N1jVTa2BKffBLYEF5yDx1GbVKa96Zdt7"
    "9A7oe1/haGNUaYSKytPTx6VxI539+pBtK2w2g2XAHpnALJ01pTGW4797RjEtnrvl4wwLuhTgYvC4dw=="
)
OPENSSL_EMPTY = base64.b64decode(
    "2Xg88MNJugMRqbSk0wuJ0f8Xda2AfDPkQbT0xS1akEbmyNOh34zFAv694pSvL8gbdJ9uShJ9tNHPokubBlxJyjA6"
    "1zzmvI8Fxh2YWNFgBbY8nTLPASq7g0Nr7F38Bxx9Bwm9YulqlxZJkt6X/AJ8Du7SQEBQQjBqV2qwE/UnTK4JnfWM"
    "+u3kMnnASb1LdqwYROEQg6wvY/wmMXpfM/mnwJCD1BqvvKfM61IDtLMkS+pCRNn3uF96+PNsxPy4RLbThvjR3lB3"
    "8kY1+VAUQuwhH9AL14848s4qF9igynpQJFVM0G8bMEtV+7u0Xn4DXICAipZj0SloeZwdHQ19cTsFEw=="
)


def key() -> RsaPrivateKey:
    loaded = load_private_key(PKCS8)
    assert loaded is not None
    return loaded


def der(tag: int, content: bytes) -> bytes:
    """A DER element, with a long-form length when it needs one."""
    if len(content) < 0x80:
        return bytes([tag, len(content)]) + content

    length = len(content).to_bytes((len(content).bit_length() + 7) // 8)

    return bytes([tag, 0x80 | len(length)]) + length + content


def integer(value: int) -> bytes:
    return der(0x02, value.to_bytes(value.bit_length() // 8 + 1))


def pkcs1(fields: list[int], version: int = 0, extra: bytes = b"") -> bytes:
    return der(0x30, integer(version) + b"".join(integer(f) for f in fields) + extra)


def fields(k: RsaPrivateKey) -> list[int]:
    return [k.n, k.e, k.d, k.p, k.q, k.dp, k.dq, k.qinv]


def pkcs8(
    inner: bytes,
    version: int = 0,
    oid: bytes = bytes.fromhex("2a864886f70d010101"),
    parameters: bytes = der(0x05, b""),
) -> bytes:
    algorithm = der(0x30, der(0x06, oid) + parameters)

    return der(0x30, integer(version) + algorithm + der(0x04, inner))


def pem(data: bytes, label: str = "PRIVATE KEY") -> str:
    body = base64.encodebytes(data).decode()

    return f"-----BEGIN {label}-----\n{body}-----END {label}-----\n"


def test_signs_as_openssl_does() -> None:
    assert key().sign_sha256(b"Shieldon RS256 vector") == OPENSSL_VECTOR
    assert key().sign_sha256(b"") == OPENSSL_EMPTY


def test_reads_pkcs8_and_pkcs1_alike_and_finds_the_modulus_openssl_printed() -> None:
    assert load_private_key(PKCS1) == key()
    assert key().n == MODULUS
    assert key().e == 65537


def test_rebuilds_a_key_from_its_der_as_the_tests_encode_it() -> None:
    assert load_private_key(pem(pkcs8(pkcs1(fields(key()))))) == key()
    assert load_private_key(pem(pkcs8(pkcs1(fields(key())), version=1))) == key()
    assert load_private_key(pem(pkcs8(pkcs1(fields(key())), parameters=b""))) == key()


def test_never_prints_nor_pickles_the_key() -> None:
    assert repr(key()) == "RsaPrivateKey('[redacted]')"
    assert str(key().d) not in repr(key())

    with pytest.raises(TypeError, match="not serialized"):
        pickle.dumps(key())


def test_refuses_a_signature_that_does_not_verify() -> None:
    faulty = dataclasses.replace(key(), dp=key().dp + 1)

    with pytest.raises(ArithmeticError):
        faulty.sign_sha256(b"x")


def _malformed() -> list[object]:
    good = fields(key())
    inner = pkcs1(good)

    return [
        pytest.param("no PEM at all", id="no PEM"),
        pytest.param(
            "-----BEGIN PRIVATE KEY-----\nAAA\n-----END RSA PRIVATE KEY-----", id="labels differ"
        ),
        pytest.param("-----BEGIN PRIVATE KEY-----\nA===\n-----END PRIVATE KEY-----", id="base64"),
        pytest.param(pem(pkcs8(inner, version=2)), id="PKCS #8 version"),
        pytest.param(pem(pkcs8(inner, oid=bytes.fromhex("2a8648ce3d0201"))), id="not RSA"),
        pytest.param(pem(pkcs8(inner, parameters=der(0x05, b"\x00"))), id="parameters not NULL"),
        pytest.param(
            pem(pkcs8(inner, parameters=der(0x05, b"") + der(0x05, b""))), id="after the NULL"
        ),
        pytest.param(pem(pkcs8(inner) + b"\x00"), id="trailing bytes"),
        pytest.param(pem(pkcs1(good, version=1), "RSA PRIVATE KEY"), id="PKCS #1 version"),
        pytest.param(pem(pkcs1(good, extra=integer(1)), "RSA PRIVATE KEY"), id="a third prime"),
        pytest.param(pem(der(0x31, b""), "RSA PRIVATE KEY"), id="not a sequence"),
        pytest.param(pem(b"\x30\x80", "RSA PRIVATE KEY"), id="indefinite length"),
        pytest.param(pem(b"\x30\x85\x00\x00\x00\x00\x01", "RSA PRIVATE KEY"), id="length 5"),
        pytest.param(pem(b"\x30\x05\x02", "RSA PRIVATE KEY"), id="too short"),
        pytest.param(pem(der(0x30, der(0x02, b"")), "RSA PRIVATE KEY"), id="empty integer"),
        pytest.param(pem(der(0x30, der(0x02, b"\xff")), "RSA PRIVATE KEY"), id="negative"),
        pytest.param(pem(b"", "RSA PRIVATE KEY"), id="empty"),
    ]


@pytest.mark.parametrize("text", _malformed())
def test_refuses_a_key_it_cannot_read(text: str) -> None:
    assert load_private_key(text) is None


def _inconsistent() -> list[object]:
    k = key()
    small = [3233, 17, 413, 61, 53, 53, 49, 38]

    return [
        pytest.param(small, id="under 512 bits"),
        pytest.param([k.n, 1, *fields(k)[2:]], id="exponent 1"),
        pytest.param([k.n + 2, *fields(k)[1:]], id="n is not pq"),
        pytest.param([k.n, k.e, k.d + 1, *fields(k)[3:]], id="d"),
        pytest.param([*fields(k)[:5], k.dp + 1, k.dq, k.qinv], id="dp"),
        pytest.param([*fields(k)[:6], k.dq + 1, k.qinv], id="dq"),
        pytest.param([*fields(k)[:7], k.qinv + 1], id="qinv"),
    ]


@pytest.mark.parametrize("values", _inconsistent())
def test_refuses_a_key_whose_parts_do_not_agree(values: list[int]) -> None:
    assert load_private_key(pem(pkcs1(values), "RSA PRIVATE KEY")) is None


def test_draws_a_blinding_factor_prime_to_the_modulus(monkeypatch: pytest.MonkeyPatch) -> None:
    draws = iter([59, 3])
    monkeypatch.setattr(secrets, "randbelow", lambda _: next(draws))

    # 61 shares the factor 61 with 3233; 5 does not.
    assert _rsa._blinding_factor(3233) == 5
