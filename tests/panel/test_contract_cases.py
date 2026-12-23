"""The contract's golden cases this stage serves: the pages and the logo."""

from pathlib import Path

import pytest
from tests.fakes.panel_cases import cases, load, matches, replay, served

SERVED = [path for path in cases() if served(load(path))]


def test_replays_the_cases_of_the_pages_and_the_logo() -> None:
    names = {path.stem for path in SERVED}

    assert len(SERVED) == 11
    assert {"getLoginPage", "getShellHome--guest", "getShellPage--nested", "getLogo"} <= names


@pytest.mark.parametrize("path", SERVED, ids=[path.stem for path in SERVED])
def test_answers_the_case_as_recorded(path: Path) -> None:
    replay(load(path))


def test_holds_the_answers_to_the_placeholders() -> None:
    assert matches("anything", "<any>")
    assert matches({"a": 1}, "<ecosystem>")
    assert matches(3, "<any:integer>")
    assert not matches(True, "<any:integer>")
    assert matches(None, "<any:string|null>")
    assert not matches(3.5, "<any:integer>")
    assert matches(3.5, "<any:number>")
    assert not matches({"a": 1}, {"a": 1, "b": 2})
    assert not matches([1], [1, 2])
    assert not matches(1.0, 1)
    assert matches("<not a placeholder>", "<not a placeholder>")
