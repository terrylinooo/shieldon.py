"""AlertTest.php."""

import pytest

from shieldon.alerts.alert import Alert
from shieldon.enums.alert_kind import AlertKind


def test_writes_itself_as_plain_text_details_one_per_line() -> None:
    alert = Alert(
        AlertKind.MANUAL_BAN,
        "Subject",
        "Intro.",
        {"IP address": "192.0.2.1", "Reason": "manual_ban"},
        "192.0.2.1",
    )

    assert alert.text() == "Subject\nIntro.\nIP address: 192.0.2.1\nReason: manual_ban"
    assert Alert(None, "S", "I").text() == "S\nI"


def test_keeps_a_read_only_copy_of_its_details() -> None:
    details = {"Time": "now"}
    alert = Alert(None, "S", "I", details)
    details["Time"] = "later"

    assert dict(alert.details) == {"Time": "now"}
    assert alert == Alert(None, "S", "I", {"Time": "now"})


def test_is_compared_by_value_but_not_hashable() -> None:
    # Its details are a mapping; hash() says so plainly rather than failing on it.
    with pytest.raises(TypeError, match="unhashable type: 'Alert'"):
        hash(Alert(None, "S", "I"))
