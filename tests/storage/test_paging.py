"""Interim tests for Paging, pulled into stage 2 by InMemoryRuleRepository."""

import pytest

from shieldon.storage.paging import Paging


@pytest.mark.parametrize(("limit", "offset"), [(1, 0), (Paging.MAX_LIMIT, 0), (50, 10_000)])
def test_accepts_a_page_in_bounds(limit: int, offset: int) -> None:
    Paging.check(limit, offset)


@pytest.mark.parametrize(
    ("limit", "offset", "message"),
    [
        (0, 0, "The limit must be between 1 and 1000, 0 given."),
        (1001, 0, "The limit must be between 1 and 1000, 1001 given."),
        (10, -1, "The offset cannot be negative, -1 given."),
    ],
)
def test_rejects_a_page_out_of_bounds(limit: int, offset: int, message: str) -> None:
    with pytest.raises(ValueError, match=f"^{message.replace('.', r'\.')}$"):
        Paging.check(limit, offset)
