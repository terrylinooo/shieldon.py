"""EdgeEntry, EdgeSafety and InvalidEdgeSetting ahead of their PHP tests (stage 7)."""

from datetime import UTC, datetime

import pytest

from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.edge_exclusion import EdgeExclusion
from shieldon.enums.ip_family import IpFamily
from shieldon.enums.reason import Reason
from shieldon.rules.rule import Rule


def test_keeps_an_entry_in_canonical_cidr_form_with_its_family() -> None:
    v4 = EdgeEntry("8.8.8.8")
    v6 = EdgeEntry("2606:4700:0000::0001/64")

    assert v4.cidr == "8.8.8.8/32"
    assert v4.family is IpFamily.V4
    assert v4.is_single_address()
    assert v4.notation() == "8.8.8.8"
    assert v6.cidr == "2606:4700::/64"
    assert v6.family is IpFamily.V6
    assert v6.notation() == "2606:4700::/64"
    assert v6.range().prefix() == 64
    assert EdgeEntry("::ffff:8.8.4.4").cidr == "8.8.4.4/32"
    assert EdgeEntry("192.0.2.1") == EdgeEntry("192.0.2.1/32")


def test_refuses_an_entry_that_is_not_an_address_or_range() -> None:
    with pytest.raises(ValueError, match="not a valid IP address"):
        EdgeEntry("8.8.8.300")


def test_builds_an_entry_from_a_stored_ban_to_the_second() -> None:
    since = datetime(2026, 12, 1, 8, 0, 0, 750_000, tzinfo=UTC)
    entry = EdgeEntry.from_rule(Rule.deny("1.1.1.1", Reason.MANUAL_BAN, since))

    assert entry.cidr == "1.1.1.1/32"
    assert entry.reason is Reason.MANUAL_BAN
    assert entry.since == datetime(2026, 12, 1, 8, tzinfo=UTC)
    assert EdgeEntry("1.1.1.1").since is None


@pytest.mark.parametrize(
    ("never_block", "allowed", "key", "message"),
    [
        pytest.param(
            ["1.2.3"],
            [],
            "never_block",
            'Every entry of never_block must be an IP address or CIDR range, "1.2.3" given.',
            id="typo",
        ),
        pytest.param(
            [],
            [42],
            "allowed",
            "Every entry of allowed must be an IP address or CIDR range, int given.",
            id="not a string",
        ),
    ],
)
def test_refuses_never_block_and_allowed_entries_that_are_not_addresses(
    never_block: list[object], allowed: list[object], key: str, message: str
) -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        EdgeSafety(never_block, allowed)

    assert raised.value.key == key
    assert str(raised.value) == message


@pytest.mark.parametrize(
    ("entry", "exclusion"),
    [
        pytest.param("10.1.2.3", EdgeExclusion.RESERVED, id="private"),
        pytest.param("8.0.0.0/4", EdgeExclusion.RESERVED, id="covers a private range"),
        pytest.param("fe80::1", EdgeExclusion.RESERVED, id="link-local"),
        pytest.param("8.8.8.8", EdgeExclusion.NEVER_BLOCK, id="never block"),
        pytest.param("1.1.1.0/24", EdgeExclusion.ALLOWED, id="covers an allowed address"),
        pytest.param("66.249.66.1", EdgeExclusion.TRUSTED_BOT, id="trusted bot"),
        pytest.param("66.249.66.0/24", None, id="a range is not asked about"),
        pytest.param("9.9.9.9", None, id="anything else"),
    ],
)
def test_says_why_an_entry_must_not_be_pushed(entry: str, exclusion: EdgeExclusion | None) -> None:
    asked: list[str] = []

    def is_trusted_bot(ip: str) -> bool:
        asked.append(ip)
        return ip == "66.249.66.1"

    safety = EdgeSafety(["8.8.8.8"], ["1.1.1.1"], is_trusted_bot)

    assert safety.exclusion(EdgeEntry(entry)) is exclusion
    assert EdgeSafety().exclusion(EdgeEntry("66.249.66.1")) is None
    assert all(ip == entry for ip in asked)


def test_names_the_setting_at_fault_or_none() -> None:
    assert InvalidEdgeSetting("bad provider").key is None
    assert isinstance(InvalidEdgeSetting("x", "max_entries"), ValueError)
