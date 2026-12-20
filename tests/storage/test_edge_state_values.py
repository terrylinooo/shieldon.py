"""EdgeStateValuesTest.php."""

from datetime import UTC, datetime

import pytest

from shieldon.clock.timestamp import Timestamp
from shieldon.edge.edge_sync_record import EdgeSyncRecord
from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.storage.edge_state_values import EdgeStateValues


def test_encodes_the_exclusions_sorted_and_reads_back_only_counts_by_name() -> None:
    assert (
        EdgeStateValues.encode_excluded({"reserved": 1, "allowed": 2})
        == '{"allowed":2,"reserved":1}'
    )
    assert EdgeStateValues.encode_excluded({}) == "{}"
    assert EdgeStateValues.decode_excluded('{"allowed":2,"0":3,"odd":"x"}') == {"allowed": 2}
    assert EdgeStateValues.decode_excluded('{"cut off') == {}
    assert EdgeStateValues.decode_excluded("7") == {}


def test_trims_and_lowers_a_search_writes_an_address_the_canonical_way_and_refuses_others() -> None:
    assert EdgeStateValues.search(" 198.51 ") == "198.51"
    assert EdgeStateValues.search("2001:0DB8::1") == "2001:db8::1"
    assert EdgeStateValues.search("::ffff:198.51.100.7") == "198.51.100.7"
    assert EdgeStateValues.search("2001:DB8") == "2001:db8"
    assert EdgeStateValues.search("1%") is None


def test_works_out_what_to_delete_and_insert() -> None:
    assert EdgeStateValues.diff(["a", "b"], ["b", "c"]) == (["a"], ["c"])


def test_builds_a_record_from_a_result_to_the_second() -> None:
    record = EdgeSyncRecord.from_result(
        EdgeSyncResult("main", "Fake", False, added=1, held=["1.1.1.1/32"]),
        datetime.fromtimestamp(1_700_000_000.75, UTC),
    )

    assert record.synced_at == Timestamp.at(1_700_000_000)
    assert record.held == 1
    assert record.succeeded()


# -- Python only -------------------------------------------------------------


@pytest.mark.parametrize(
    "stored",
    [
        "[1, 2]",
        '{"a": {"b": {"c": 1}}}',  # deeper than PHP's json_decode() depth of 4 allows
        '{"big": 9223372036854775808, "float": 2.0, "bool": true}',
        '{"-1": 1, "9223372036854775807": 1}',
    ],
)
def test_reads_only_what_php_reads_as_counts_by_name(stored: str) -> None:
    assert EdgeStateValues.decode_excluded(stored) == {}


def test_keeps_names_php_keeps_as_strings() -> None:
    assert EdgeStateValues.decode_excluded(
        '{"-0": 1, "01": 2, "9223372036854775808": 3, "a/b": 4}'
    ) == {"-0": 1, "01": 2, "9223372036854775808": 3, "a/b": 4}
    assert EdgeStateValues.encode_excluded({"a/b": 1, "é": 2}) == '{"a\\/b":1,"\\u00e9":2}'


def test_sorts_the_holders_and_their_names() -> None:
    assert EdgeStateValues.sorted({"b": ["y", "x"], "a": ["z"]}) == {
        "a": ["z"],
        "b": ["x", "y"],
    }


@pytest.mark.parametrize("name", ["", "n" * 65, "é" * 33])
def test_refuses_a_name_longer_than_it_keeps_in_bytes(name: str) -> None:
    with pytest.raises(
        ValueError, match=r"^An edge provider's name must be 1 to 64 bytes long to be recorded\.$"
    ):
        EdgeStateValues.check_name(name)


def test_keeps_a_name_of_up_to_64_bytes() -> None:
    assert EdgeStateValues.check_name("é" * 32) == "é" * 32
