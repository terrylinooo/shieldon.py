"""TruncateTest.php."""

from shieldon.alerts.truncate import Truncate


def test_truncates_to_a_number_of_characters_not_bytes() -> None:
    assert Truncate.to("short", 10) == "short"
    assert Truncate.to("封" * 10, 10) == "封" * 10
    assert Truncate.to("封" * 11, 10) == "封" * 9 + "…"
    assert Truncate.to("a" * 11, 10) == "a" * 9 + "…"


def test_counts_characters_outside_the_bmp_twice_in_utf_16_mode() -> None:
    assert Truncate.to("🔥" * 10, 10) == "🔥" * 10
    assert Truncate.to("🔥" * 5, 10, utf16=True) == "🔥" * 5
    assert Truncate.to("🔥" * 6, 10, utf16=True) == "🔥" * 4 + "…"
    assert Truncate.to("a" + "🔥" * 5, 10, utf16=True) == "a" + "🔥" * 4 + "…"


def test_truncates_text_that_is_not_utf_8_by_bytes() -> None:
    # "\xFF" as surrogateescape reads it.
    assert Truncate.to("\udcff" * 11, 10) == "\udcff" * 7 + "..."
    assert Truncate.to("\udcff" * 10, 10) == "\udcff" * 10
    assert Truncate.to("\udcff" * 5, 2) == "..."
