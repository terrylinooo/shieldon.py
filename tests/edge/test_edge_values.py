"""EdgeValuesTest.php: the edge module's values, failures and log.

EdgeEntry, EdgeSet, EdgeResponse, EdgeSyncFailed, EdgeLog; the EdgeSafety
cases of DesiredBlocklistTest.php that need no rules; and Python-only cases
of EdgeJson and EdgeSyncResult.
"""

import json
import logging
from datetime import UTC, datetime

import pytest

from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_json import EdgeJson
from shieldon.edge.edge_log import LOGGER, EdgeLog
from shieldon.edge.edge_response import EdgeResponse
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


def test_reads_a_provider_answer() -> None:
    response = EdgeResponse(201, '{"success":true}', {"etag": 'W/"1"'})

    assert response.is_successful()
    assert response.json() == {"success": True}
    assert response.header("ETag") == 'W/"1"'
    assert response.header("Missing") is None
    assert not EdgeResponse(199).is_successful()
    assert not EdgeResponse(300).is_successful()
    assert EdgeResponse(200, "not json").json() is None
    assert EdgeResponse(200, '"text"').json() is None


def test_describes_only_its_own_exceptions_in_full() -> None:
    anonymous = type("", (RuntimeError,), {})

    assert EdgeLog.describe(EdgeSyncFailed.unreachable("Cloudflare")) == (
        "Cloudflare could not be reached."
    )
    assert EdgeLog.describe(InvalidEdgeSetting("Bad cap.", "max_entries")) == "Bad cap."
    assert EdgeLog.describe(RuntimeError("https://user:pass@db/")) == "RuntimeError"
    assert EdgeLog.describe(anonymous("secret")) == "an exception"
    assert InvalidEdgeSetting("x", "max_entries").key == "max_entries"


def test_reports_to_a_closure_or_to_the_error_log_and_survives_a_closure_that_fails(
    caplog: pytest.LogCaptureFixture,
) -> None:
    seen: list[tuple[str, str]] = []
    EdgeLog.report(
        lambda e, source: seen.append((str(e), source)),
        InvalidEdgeSetting("Bad id."),
        "cloudflare",
        "set up cloudflare",
    )

    assert seen == [("Bad id.", "cloudflare")]

    def fails(e: Exception, source: str) -> None:
        msg = "secret"
        raise RuntimeError(msg)

    caplog.set_level(logging.ERROR, LOGGER.name)
    EdgeLog.report(None, RuntimeError("secret"), "cloudflare", "set up cloudflare")
    EdgeLog.report(fails, RuntimeError("secret"), "cloudflare", "set up cloudflare")
    written = "\n".join(r.getMessage() for r in caplog.records if r.name == LOGGER.name)

    assert "Shieldon could not set up cloudflare: RuntimeError" in written
    assert "Shieldon could not set up cloudflare, and the report closure failed too." in written
    assert "secret" not in written


# -- Python-only cases ---------------------------------------------------------


def test_keeps_the_headers_of_an_answer_read_only_and_compares_answers_by_value() -> None:
    headers = {"etag": "1"}
    response = EdgeResponse(200, "", headers)
    headers["etag"] = "2"

    assert response.header("etag") == "1"
    assert response == EdgeResponse(200, "", {"etag": "1"})

    with pytest.raises(TypeError):
        hash(response)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("NaN", id="NaN"),
        pytest.param('{"a": Infinity}', id="Infinity"),
        pytest.param("[" * 512 + "]" * 512, id="512 deep"),
        pytest.param(b'{"a": "\xff"}'.decode("utf-8", "surrogateescape"), id="not UTF-8"),
    ],
)
def test_refuses_json_php_refuses(body: str) -> None:
    assert EdgeResponse(200, body).json() is None


def test_takes_json_php_takes() -> None:
    assert EdgeResponse(200, "[" * 511 + "]" * 511).json() is not None
    assert EdgeResponse(200, "[1, 2]").json() == [1, 2]


def test_reads_lists_and_objects_as_php_arrays() -> None:
    assert EdgeJson.strings(["a", "b"]) == ["a", "b"]
    assert EdgeJson.strings({"0": "a", "1": "b"}) == ["a", "b"]
    assert EdgeJson.strings({}) == []
    assert EdgeJson.strings({"1": "a"}) is None
    assert EdgeJson.strings(["a", 1]) is None
    assert EdgeJson.strings("a") is None
    assert EdgeJson.values({"a": 1}) == [1]
    assert EdgeJson.values([1]) == [1]
    assert EdgeJson.values("x") == []
    assert EdgeJson.get([1], "a") is None
    assert EdgeJson.dig({"a": {"b": 1}}, "a", "b") == 1
    assert EdgeJson.dig({"a": [1]}, "a", "b") is None
    assert EdgeJson.encode({"url": "https://x/é"}) == '{"url":"https://x/\\u00e9"}'
    assert json.loads(EdgeJson.encode({"a": [1, None]})) == {"a": [1, None]}
