"""Glob cases beyond ComponentTest.php's (tests/components/test_component.py)."""

import time

import pytest

from shieldon.components.glob import Glob


@pytest.mark.parametrize(
    ("pattern", "subject", "matches"),
    [
        ("/admin", "/admin", True),
        ("/admin", "/admin/", False),
        ("*", "", True),
        ("*", "anything", True),
        ("/admin/*", "/admin/", True),
        ("/admin/*", "/admin/users", True),
        ("/admin/*", "/administrator", False),
        ("*.php", "/index.php", True),
        ("*.php", "/index.phps", False),
        ("/a*b*c", "/abc", True),
        ("/a*b*c", "/a-x-b-y-c", True),
        ("/a*b*c", "/a-c-b", False),
        ("/a**c", "/ac", True),
        ("ab*ba", "aba", False),
        ("a*b*c*d", "a-b-c", False),
        ("x*", "y", False),
        ("a*x*c", "a-y-c", False),
        ("*x", "y", False),
    ],
)
def test_matches_a_star_against_any_run_of_characters(
    pattern: str, subject: str, matches: bool
) -> None:
    assert Glob.matches(pattern, subject) is matches


def test_treats_every_other_character_as_itself() -> None:
    assert Glob.matches("/a?b[c].d", "/a?b[c].d")
    assert not Glob.matches("/a?b", "/axb")


def test_never_backtracks_on_a_hostile_pattern() -> None:
    start = time.perf_counter()

    assert not Glob.matches("*a" * 50 + "b", "a" * 10_000)
    assert time.perf_counter() - start < 1.0
