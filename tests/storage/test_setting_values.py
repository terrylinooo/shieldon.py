"""SettingValues: what a SQL settings store reads back (Python only).

PHP's json_decode() reads only what Shieldon could have written; these
cases pin the stored text Python's json module would read otherwise.
"""

import pytest

from shieldon.storage.setting_values import SettingValues


@pytest.mark.parametrize(
    "stored",
    ["NaN", "[Infinity]", '{"a": -Infinity}', '{"cut off', "", "[" * 33 + "]" * 33],
)
def test_reads_text_php_would_not_decode_as_null(stored: str) -> None:
    assert SettingValues.decode(stored) is None


def test_reads_back_what_it_wrote() -> None:
    encoded = SettingValues.encode_all({"a": {"b": [1, 2.5, "é", None, True]}})

    assert encoded == {"a": '{"b":[1,2.5,"é",null,true]}'}
    assert SettingValues.decode(encoded["a"]) == {"b": [1, 2.5, "é", None, True]}
    assert SettingValues.decode("[" * 32 + "]" * 32) is not None
