"""The contract's golden cases this stage serves: the pages, the logo, signing in, the account.

Every case whose steps all call an operation served so far
(``panel_cases.SERVED``) is replayed whole. A case of a served operation
that also calls a later stage's (``LATER``) is replayed up to that step;
the list is held exactly, so no case of a served operation is ever
skipped unseen.
"""

from pathlib import Path

import pytest
from tests.fakes.panel_cases import (
    SERVED,
    cases,
    load,
    matches,
    replay,
    served,
    served_steps,
)

ALL = cases()
REPLAYED = [path for path in ALL if served(load(path))]
# The cases of a served operation that need a later stage's, with what they need.
LATER = {
    "confirmPassword": {"createUser"},
    "disableTwoFactor--required": {"updateTwoFactorPolicy"},
    "getShellHome--screen-dashboard": {"getDashboard", "getEdge"},
    "getShellPage--screen-api-docs": {"getApiDocs", "getRestOpenApi"},
    "getShellPage--screen-api-keys": {"listApiKeys"},
    "getShellPage--screen-approvals": {"listApprovals"},
    "getShellPage--screen-audit": {"listAudit"},
    "getShellPage--screen-components": {"getPipeline", "getProbes", "getSettings"},
    "getShellPage--screen-edge-blocklist": {"getEdgeBlocklist"},
    "getShellPage--screen-edge-ranges": {"getEdgeRanges"},
    "getShellPage--screen-edge": {"getEdge", "getSettings", "listEdgeRanges"},
    "getShellPage--screen-logs": {"listLogs"},
    "getShellPage--screen-rules": {"listRules"},
    "getShellPage--screen-settings": {"getSettings"},
    "getShellPage--screen-system": {"getSystem"},
    "getShellPage--screen-users": {"listUsers"},
    "logout": {"getDashboard"},
    "verifyTwoFactor--recovery-code": {"listAudit"},
}
PARTIAL = [path for path in ALL if path.stem in LATER and served_steps(load(path)) > 0]


def test_replays_every_case_of_the_operations_served() -> None:
    names = {path.stem for path in REPLAYED}

    assert len(REPLAYED) == 76
    assert {
        "getLoginPage--screen-login",
        "getShellPage--screen-account",
        "login--throttled",
        "verifyTwoFactor",
        "changePassword--throttled",
        "beginTwoFactor--setup-required",
    } <= names


def test_skips_a_case_of_an_operation_served_only_for_a_later_stage_s() -> None:
    skipped = {}

    for path in ALL:
        case = load(path)

        if case["operationId"] in SERVED and not served(case):
            skipped[path.stem] = {step["operationId"] for step in case["steps"]} - SERVED

    assert skipped == LATER


@pytest.mark.parametrize("path", REPLAYED, ids=[path.stem for path in REPLAYED])
def test_answers_the_case_as_recorded(path: Path) -> None:
    replay(load(path))


@pytest.mark.parametrize("path", PARTIAL, ids=[path.stem for path in PARTIAL])
def test_answers_a_later_case_as_recorded_up_to_its_later_step(path: Path) -> None:
    case = load(path)

    replay(case, served_steps(case))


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
