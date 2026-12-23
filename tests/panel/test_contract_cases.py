"""The contract's golden cases served so far: the pages, signing in, the account, the panel.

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
    answers_pipeline,
    cases,
    load,
    matches,
    own_descriptions,
    replay,
    served,
    served_steps,
)

ALL = cases()
REPLAYED = [path for path in ALL if served(load(path))]
# The cases of a served operation that need a later stage's, with what they need.
LATER = {
    "deleteUser--keys": {"listApiKeys"},
    "getShellPage--screen-api-docs": {"getApiDocs", "getRestOpenApi"},
    "getShellPage--screen-api-keys": {"listApiKeys"},
    "getShellPage--screen-approvals": {"listApprovals"},
}
PARTIAL = [path for path in ALL if path.stem in LATER and served_steps(load(path)) > 0]


def test_replays_every_case_of_the_operations_served() -> None:
    names = {path.stem for path in REPLAYED}

    assert len(REPLAYED) == 350
    assert {
        "getLoginPage--screen-login",
        "getShellPage--screen-account",
        "getShellHome--screen-dashboard",
        "getShellPage--screen-rules",
        "getShellPage--screen-logs",
        "getShellPage--screen-audit",
        "getShellPage--screen-users",
        "getShellPage--screen-settings",
        "getShellPage--screen-system",
        "getShellPage--screen-edge",
        "getShellPage--screen-edge-blocklist",
        "getShellPage--screen-edge-ranges",
        "getShellPage--screen-components",
        "logout",
        "verifyTwoFactor--recovery-code",
        "login--throttled",
        "verifyTwoFactor",
        "changePassword--throttled",
        "beginTwoFactor--setup-required",
        "arrangePipeline",
        "resetPipeline",
        "updateSettings",
        "createRule",
        "syncEdge",
        "addEdgeRanges",
        "uploadLogo",
        "createUser",
        "confirmPassword",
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


def test_compares_a_stage_description_as_this_ports_own_only_in_a_pipeline_body() -> None:
    assert answers_pipeline("getPipeline", 200)
    assert answers_pipeline("arrangePipeline", 200)
    assert answers_pipeline("resetPipeline", 200)
    assert not answers_pipeline("arrangePipeline", 422)
    assert not answers_pipeline("getSystem", 200)
    assert not answers_pipeline("noSuchOperation", 200)

    body = {
        "stages": [
            {"id": "ip", "source": "builtin", "description": "PHP's words"},
            {"id": "component:1", "source": "panel", "description": "Recorded"},
            {"id": "x", "description": "No source"},
        ]
    }

    assert own_descriptions(body)["stages"] == [
        {"id": "ip", "source": "builtin", "description": "<any:string>"},
        {"id": "component:1", "source": "panel", "description": "Recorded"},
        {"id": "x", "description": "<any:string>"},
    ]
