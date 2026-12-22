import json
import re
from datetime import UTC, datetime, timedelta, timezone

import pytest

from shieldon.honeypot.invalid_trap_file import InvalidTrapFile
from shieldon.honeypot.trap import Trap
from shieldon.honeypot.trap_set import TrapSet
from shieldon.inspection.visitor import Visitor

TRAP = "/checkout/paypal/capture/7f3a9c2e"


def trap_set(*paths: str) -> TrapSet:
    return TrapSet(
        [Trap(path, "paypal", "paypalCapture") for path in paths],
        datetime(2026, 12, 13, 8, tzinfo=UTC),
    )


def trap_request(path: str, method: str = "GET") -> Visitor:
    return Visitor("203.0.113.7", method=method, path=path)


@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"])
def test_matches_a_request_for_a_trap_whatever_the_method(method: str) -> None:
    trap = trap_set(TRAP).match(trap_request(TRAP, method))

    assert trap is not None
    assert trap.path == TRAP


@pytest.mark.parametrize(
    "path",
    [
        pytest.param(TRAP + "/", id="a trailing slash"),
        pytest.param("/Checkout/PayPal/CAPTURE/7F3A9C2E", id="letter case"),
        pytest.param(TRAP + "?token=1", id="a query string"),
        pytest.param(TRAP + "#x", id="a fragment"),
        pytest.param("/checkout/%70aypal/capture/7f3a9c2e", id="percent-encoded letters"),
        pytest.param("/checkout/paypal%2Fcapture/7f3a9c2e", id="an encoded slash"),
        pytest.param("//checkout//paypal/capture/7f3a9c2e", id="a doubled slash"),
        pytest.param("/checkout/x/../paypal/./capture/7f3a9c2e", id="dot segments"),
    ],
)
def test_matches_the_spellings_a_router_or_a_server_reads_as_the_trap(path: str) -> None:
    assert trap_set(TRAP).match(trap_request(path)) is not None


@pytest.mark.parametrize(
    "path",
    [
        pytest.param("/", id="the root"),
        pytest.param("/checkout/paypal/capture", id="a prefix"),
        pytest.param(TRAP + "/x", id="a longer path"),
        pytest.param("/checkout/paypal/capture/7f3a9c2f", id="another token"),
        pytest.param("/checkout/%2570aypal/capture/7f3a9c2e", id="encoded twice"),
    ],
)
def test_does_not_match_other_paths(path: str) -> None:
    assert trap_set(TRAP).match(trap_request(path)) is None


def test_reads_and_writes_the_trap_file_format() -> None:
    written = trap_set(TRAP, "/api/v2/orders/482107/refund").to_json()
    read = TrapSet.from_json(written)

    assert json.loads(written) == {
        "version": 1,
        "generated_at": "2026-12-13T08:00:00+00:00",
        "traps": [
            {"path": TRAP, "family": "paypal", "name": "paypalCapture"},
            {"path": "/api/v2/orders/482107/refund", "family": "paypal", "name": "paypalCapture"},
        ],
    }
    assert '"/checkout/paypal/capture/7f3a9c2e"' in written
    assert read.traps == trap_set(TRAP, "/api/v2/orders/482107/refund").traps
    assert read.generated_at == datetime(2026, 12, 13, 8, tzinfo=UTC)
    assert read.has("/API/V2/ORDERS/482107/REFUND")
    assert not read.has("/api/v2/orders")


def test_writes_json_as_php_pretty_prints_it() -> None:
    eight = timezone(timedelta(hours=8))
    traps = TrapSet([Trap("/a/b", "x", "ab")], datetime(2026, 12, 13, 8, 0, 0, 500_000, eight))

    assert traps.to_json() == (
        "{\n"
        '    "version": 1,\n'
        '    "generated_at": "2026-12-13T08:00:00+08:00",\n'
        '    "traps": [\n'
        "        {\n"
        '            "path": "/a/b",\n'
        '            "family": "x",\n'
        '            "name": "ab"\n'
        "        }\n"
        "    ]\n"
        "}\n"
    )
    behind = TrapSet(
        [Trap("/a/b", "x", "ab")],
        datetime(999, 1, 2, tzinfo=timezone(-timedelta(hours=5, minutes=30))),
    )
    assert '"generated_at": "0999-01-02T00:00:00-05:30"' in behind.to_json()


T = '"generated_at": "2026-12-13T08:00:00Z"'


@pytest.mark.parametrize(
    ("document", "message"),
    [
        pytest.param("{", "not valid JSON", id="not JSON"),
        pytest.param("[]", '"version": 1', id="a list"),
        pytest.param('{"version": 2}', '"version": 1', id="another version"),
        pytest.param('{"version": 1, "traps": []}', "generated_at", id="no time"),
        pytest.param(
            '{"version": 1, "generated_at": "yesterday-ish", "traps": []}',
            "generated_at",
            id="a bad time",
        ),
        pytest.param('{"version": 1, ' + T + "}", '"traps", a list', id="no traps"),
        pytest.param(
            '{"version": 1, ' + T + ', "traps": {"a": 1}}',
            '"traps", a list',
            id="traps as an object",
        ),
        pytest.param(
            '{"version": 1, ' + T + ', "traps": []}',
            "from 1 to 500 traps, 0 given",
            id="an empty list",
        ),
        pytest.param(
            '{"version": 1, ' + T + ', "traps": [{"path": "/a/b", "family": "x"}]}',
            "Trap 1 needs",
            id="a trap without a name",
        ),
        pytest.param(
            '{"version": 1, ' + T + ', "traps": ["/a/b"]}',
            "Trap 1 needs",
            id="a trap that is a string",
        ),
        pytest.param(
            '{"version": 1, ' + T + ', "traps": [{"path": "/a/b", "family": "x", "name": "a"}, '
            '{"path": "/A/B", "family": "x", "name": "b"}]}',
            "listed twice",
            id="a path listed twice",
        ),
        pytest.param(
            '{"version": 1, ' + T + ', "traps": [{"path": [[[[[[[1]]]]]]]}]}',
            "not valid JSON",
            id="too deep",
        ),
        # Words strtotime() reads, which the Vite plugin does not.
        pytest.param(
            '{"version": 1, "generated_at": "now", "traps": []}',
            "generated_at",
            id="a relative time",
        ),
        pytest.param(
            '{"version": 1, "generated_at": "2026-12-13", "traps": []}',
            "generated_at",
            id="a date alone",
        ),
        pytest.param(
            '{"version": 1, "generated_at": "2026-12-13T08:00:00", "traps": []}',
            "generated_at",
            id="a time without its offset",
        ),
        # Python-only spellings PHP's json_decode() refuses or reads otherwise.
        pytest.param('{"version": true}', '"version": 1', id="true for a version"),
        pytest.param('{"version": NaN}', "not valid JSON: Syntax error", id="NaN"),
        pytest.param(
            '{"version": 1, "generated_at": "2026-02-30T08:00:00Z", "traps": []}',
            "generated_at",
            id="a day the month does not have",
        ),
        pytest.param(
            '{"version": 1, "generated_at": "٢026-12-13T08:00:00Z", "traps": []}',
            "generated_at",
            id="digits that are not ASCII",
        ),
        pytest.param("[" * 100_000, "not valid JSON: Maximum stack depth exceeded", id="very deep"),
        pytest.param(
            "[" * 9 + "x",
            "not valid JSON: Maximum stack depth exceeded",
            id="too deep before a syntax error",
        ),
        pytest.param(
            "[" * 7 + "x", "not valid JSON: Syntax error", id="a syntax error within the depth"
        ),
        pytest.param(b'{"version": "\xff"}', "Malformed UTF-8 characters", id="not UTF-8"),
    ],
)
def test_refuses_a_file_that_is_not_a_trap_file(document: str | bytes, message: str) -> None:
    with pytest.raises(InvalidTrapFile, match=re.escape(message)):
        TrapSet.from_json(document)


def test_refuses_a_file_the_decoder_runs_out_of_stack_on(monkeypatch: pytest.MonkeyPatch) -> None:
    # Whether "[" * 100_000 overflows depends on the machine's stack.
    def overflow(*_args: object, **_kwargs: object) -> object:
        raise RecursionError

    monkeypatch.setattr(json, "loads", overflow)
    with pytest.raises(InvalidTrapFile, match="not valid JSON: Maximum stack depth exceeded"):
        TrapSet.from_json("[[]]")


ONE = '"traps": [{"path": "/a/b", "family": "x", "name": "ab"}]'


@pytest.mark.parametrize(
    "document",
    [
        pytest.param('{"version": 1.0, ' + T + ", " + ONE + "}", id="version 1.0"),
        pytest.param(
            '{"version": 1, "generated_at": "2026-12-13T08:00:00.5+08:00", ' + ONE + "}",
            id="fractions of a second",
        ),
        # An unknown key nested to MAX_DEPTH, as the Vite plugin's test reads it too.
        pytest.param(
            '{"version": 1, ' + T + ', "traps": [{"path": "/a/b", "family": "x", "name": "ab", '
            '"note": [[[[1]]]]}]}',
            id="nested to the limit",
        ),
        # PHP reads an object of keys "0", "1", ... as a list.
        pytest.param(
            '{"version": 1, '
            + T
            + ', "traps": {"0": {"path": "/a/b", "family": "x", "name": "ab"}}}',
            id="a list written as an object",
        ),
        pytest.param(('{"version": 1, ' + T + ", " + ONE + "}").encode(), id="bytes"),
    ],
)
def test_reads_what_the_vite_plugin_reads(document: str | bytes) -> None:
    # Version 1.0, a time in UTC or with an offset, nesting up to the limit.
    assert len(TrapSet.from_json(document).traps) == 1


def test_keeps_the_offset_of_the_time_it_reads() -> None:
    read = TrapSet.from_json(
        '{"version": 1, "generated_at": "2026-12-13T08:00:00.5+08:00", ' + ONE + "}"
    )

    assert read.generated_at.utcoffset() == timedelta(hours=8)
    assert '"generated_at": "2026-12-13T08:00:00+08:00"' in read.to_json()


def test_refuses_more_traps_than_a_file_may_hold() -> None:
    paths = [f"/api/orders/{i}" for i in range(1, TrapSet.MAX_TRAPS + 2)]

    with pytest.raises(InvalidTrapFile, match="from 1 to 500 traps, 501 given"):
        trap_set(*paths)


def test_refuses_a_time_without_a_zone() -> None:
    with pytest.raises(ValueError, match="needs a time zone"):
        TrapSet([Trap("/a/b", "x", "ab")], datetime(2026, 12, 13))


@pytest.mark.parametrize(
    "path",
    [
        pytest.param("/", id="the root"),
        pytest.param("/login", id="one segment"),
        pytest.param("checkout/paypal", id="no leading slash"),
        pytest.param("/checkout/paypal/", id="a trailing slash"),
        pytest.param("/checkout//paypal", id="a doubled slash"),
        pytest.param("/checkout/./paypal", id="a dot segment"),
        pytest.param("/checkout/../paypal", id="a dot-dot segment"),
        pytest.param("/checkout/paypal?x=1", id="a query"),
        pytest.param("/checkout/%70aypal", id="a percent sign"),
        pytest.param("/checkout/pay pal", id="a space"),
        pytest.param("/checkout/*", id="a wildcard"),
        pytest.param("/checkout/päypal", id="non-ASCII"),
        pytest.param("/a" * 13, id="thirteen segments"),
        pytest.param("/checkout/" + "a" * 200, id="too long"),
    ],
)
def test_refuses_a_path_that_could_match_more_than_itself_or_read_two_ways(path: str) -> None:
    with pytest.raises(InvalidTrapFile, match="is not a trap path"):
        Trap(path, "paypal", "paypalCapture")


@pytest.mark.parametrize(
    ("family", "name", "message"),
    [
        pytest.param("PayPal", "paypal", "has the family", id="an upper case family"),
        pytest.param("", "paypal", "has the family", id="a blank family"),
        pytest.param("paypal", "pay-pal", "not a JavaScript identifier", id="a name with a dash"),
        pytest.param(
            "paypal", "1paypal", "not a JavaScript identifier", id="a name starting with a digit"
        ),
    ],
)
def test_refuses_a_family_or_a_name_that_does_not_fit(family: str, name: str, message: str) -> None:
    with pytest.raises(InvalidTrapFile, match=message):
        Trap("/checkout/paypal", family, name)


def test_takes_the_longest_path_and_the_most_segments_it_allows() -> None:
    longest = "/" + "a" * (Trap.MAX_PATH - 3) + "/b"

    assert Trap(longest, "x", "$x_1").path == longest
    assert Trap("/a" * 12, "x", "x").key() == "/a" * 12
    assert Trap("/A/B", "x", "x").to_dict() == {"path": "/A/B", "family": "x", "name": "x"}
