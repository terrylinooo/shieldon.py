"""The panel's SecretBox: encrypt-then-MAC on HMAC-SHA256, from the standard library."""

import base64

import pytest

from shieldon.panel.auth.panel_secret_box import PanelSecretBox
from shieldon.settings.unreadable_secret import UnreadableSecret

KEY = "a-secret-key-of-more-than-32-characters-0123"


def test_opens_what_it_sealed_and_seals_alike_twice_differently() -> None:
    box = PanelSecretBox(KEY)
    secret = "JBSWY3DPEHPK3PXP" * 5  # more than one block of the key stream

    first, second = box.seal(secret), box.seal(secret)

    assert first.startswith("v1.")
    assert first != second
    assert secret not in first
    assert box.open(first) == box.open(second) == secret
    assert box.open(box.seal("")) == ""
    assert box.open(box.seal("pässwörd ✓")) == "pässwörd ✓"


def test_refuses_what_another_key_sealed() -> None:
    sealed = PanelSecretBox(KEY).seal("JBSWY3DPEHPK3PXP")

    with pytest.raises(UnreadableSecret):
        PanelSecretBox(KEY + "x").open(sealed)


@pytest.mark.parametrize(
    "sealed",
    [
        "JBSWY3DPEHPK3PXP",
        "v2.AAAA",
        "v1.not base64!",
        "v1.é",
        "v1." + base64.urlsafe_b64encode(b"short").decode(),
    ],
)
def test_refuses_what_it_did_not_seal(sealed: str) -> None:
    with pytest.raises(UnreadableSecret):
        PanelSecretBox(KEY).open(sealed)


def test_refuses_a_sealed_secret_altered_anywhere() -> None:
    box = PanelSecretBox(KEY)
    raw = bytearray(base64.urlsafe_b64decode(box.seal("JBSWY3DPEHPK3PXP")[3:]))

    for index in (0, 20, len(raw) - 1):
        altered = bytearray(raw)
        altered[index] ^= 1

        with pytest.raises(UnreadableSecret):
            box.open("v1." + base64.urlsafe_b64encode(bytes(altered)).decode())


def test_refuses_bytes_that_are_not_text_even_under_its_own_tag() -> None:
    box = PanelSecretBox(KEY)
    nonce = bytes(16)
    body = box._xor(nonce, b"\xff\xfe")

    with pytest.raises(UnreadableSecret):
        box.open("v1." + base64.urlsafe_b64encode(nonce + body + box._tag(nonce, body)).decode())
