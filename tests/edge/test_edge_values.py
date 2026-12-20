"""EdgeEntry, EdgeSafety, InvalidEdgeSetting (stage 1) and EdgeSet, EdgeSyncFailed,
EdgeSyncResult (stage 4) ahead of their PHP tests (stage 7)."""

from datetime import UTC, datetime

import pytest

from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.edge_sync_result import EdgeSyncResult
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


# -- Stage 4: EdgeSet, EdgeSyncFailed and EdgeSyncResult, ahead of EdgeValuesTest.php


def test_keeps_entries_with_their_ids_versions_and_duplicates_and_changes_them_in_batches() -> None:
    a = EdgeEntry("1.1.1.1")
    b = EdgeEntry("1.0.0.1")
    c = EdgeEntry("9.9.9.9")
    edge_set = EdgeSet(
        [a, b, EdgeEntry("1.1.1.1/32")],
        {"1.1.1.1/32": "id-a", "5.5.5.5/32": "stray"},
        {"ipv4": "v1", "ipv6": "w1"},
        ["dup-1", "dup-2", "dup-1"],
    )

    assert edge_set.count() == 2
    assert edge_set.has(a)
    assert not edge_set.has(c)
    assert edge_set.ref(a) == "id-a"
    assert edge_set.ref(b) is None
    assert edge_set.version("ipv4") == "v1"
    assert edge_set.version("other") is None
    assert edge_set.duplicates() == ["dup-1", "dup-2"]
    assert edge_set.with_duplicates(["dup-2"]).duplicates() == ["dup-2"]
    assert edge_set.with_duplicates(["dup-2"]).ref(a) == "id-a"
    assert edge_set.with_duplicates([]).versions == {"ipv4": "v1", "ipv6": "w1"}

    after = edge_set.with_changes([c], [b])

    assert [e.cidr for e in after.entries()] == ["1.1.1.1/32", "9.9.9.9/32"]
    assert after.ref(a) == "id-a"
    assert after.versions == {"ipv4": "v1", "ipv6": "w1"}
    assert after.duplicates() == []
    assert list(after.with_changes([], [a], {"ipv6": "w2"}).versions.items()) == [
        ("ipv6", "w2"),
        ("ipv4", "v1"),
    ]
    assert after.with_changes([], [a]).ref(a) is None
    assert edge_set.count() == 2


def test_words_failures_without_the_secrets() -> None:
    assert (
        str(EdgeSyncFailed.invalid_request("Cloudflare"))
        == "Cloudflare: the request could not be built; check the settings."
    )
    assert str(EdgeSyncFailed.unreachable("Cloudflare")) == "Cloudflare could not be reached."
    assert (
        str(EdgeSyncFailed.unreachable("Cloudflare", "network error"))
        == "Cloudflare could not be reached (network error)."
    )
    assert str(EdgeSyncFailed.refused("Cloudflare", 502)) == "Cloudflare answered with HTTP 502."
    assert (
        str(
            EdgeSyncFailed.refused(
                "Cloudflare", 400, "bad token tok-123\nin tok-1234", ["tok-123", "", "tok-1234"]
            )
        )
        == "Cloudflare answered with HTTP 400: bad token [redacted] in [redacted]"
    )
    assert (
        str(EdgeSyncFailed.unexpected("Cloudflare", "no items"))
        == "Cloudflare gave an unexpected answer: no items."
    )
    assert (
        str(EdgeSyncFailed.operation_failed("Cloudflare"))
        == "Cloudflare could not apply the change."
    )
    assert (
        str(EdgeSyncFailed.operation_failed("Cloudflare", "quota exceeded for s3cr3t", ["s3cr3t"]))
        == "Cloudflare could not apply the change: quota exceeded for [redacted]"
    )
    assert str(EdgeSyncFailed.still_pending("Cloudflare", 120)) == (
        "Cloudflare was still applying the change after about 120 seconds; "
        "the next run picks up where it stands."
    )
    assert EdgeSyncFailed.unreachable("Cloudflare").provider == "Cloudflare"
    assert (
        len(str(EdgeSyncFailed.refused("X", 400, "a" * 1000)))
        == len("X answered with HTTP 400: ") + EdgeSyncFailed.MAX_DETAIL
    )


def test_words_sign_in_and_capacity_failures() -> None:
    assert (
        str(EdgeSyncFailed.sign_in_refused("Azure", 401)) == "Azure could not sign in (HTTP 401)."
    )
    assert (
        str(EdgeSyncFailed.sign_in_refused("Azure", 400, "bad secret s3", ["s3"]))
        == "Azure could not sign in (HTTP 400): bad secret [redacted]"
    )
    assert (
        str(EdgeSyncFailed.too_many("AWS WAF", 10_001, 10_000, "lower max_entries."))
        == "AWS WAF can hold 10000 entries here and 10001 are wanted; lower max_entries."
    )


def test_summarises_a_sync_in_one_line() -> None:
    entry = EdgeEntry("192.0.2.1")
    full = EdgeSyncResult(
        "cloudflare",
        "Cloudflare",
        False,
        added=2,
        removed=1,
        unchanged=40,
        excluded={"reserved": 1, "allowed": 2},
        over_cap=3,
        duplicates=2,
        error="Cloudflare could not be reached.",
    )

    assert full.summary() == (
        "cloudflare (Cloudflare): 2 added, 1 removed, 40 unchanged; 2 duplicate items; "
        "left out: 1 reserved, 2 allowed; at most 3 over the cap; "
        "failed: Cloudflare could not be reached."
    )
    assert not full.succeeded()
    assert EdgeSyncResult(
        "aws", "AWS WAF", True, [entry], [entry, entry], unchanged=4
    ).summary() == ("aws (AWS WAF): dry run, would add 1 and remove 2, 4 unchanged")
    assert EdgeSyncResult("aws", "AWS WAF", False).succeeded()
