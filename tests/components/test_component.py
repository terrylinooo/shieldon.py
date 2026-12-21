"""ComponentTest.php: components built in the panel, their conditions and their stage."""

import dataclasses
import time
from typing import Any

import pytest

from shieldon.components.component import Component
from shieldon.components.component_stage import ComponentStage
from shieldon.components.condition import Condition
from shieldon.components.glob import Glob
from shieldon.components.invalid_component import InvalidComponent
from shieldon.enums.action import Action
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.visitor import Visitor

Field = ConditionField
Op = ConditionOperator


def definition(**overrides: Any) -> dict[str, Any]:
    return {
        "name": "Block the admin area",
        "description": "Nobody outside the office opens /admin.",
        "match": "all",
        "action": "deny",
        "conditions": [
            {"field": "path", "operator": "prefix", "value": "/admin"},
            {"field": "ip", "operator": "in_range", "value": "192.0.2.0/24", "negate": True},
        ],
        **overrides,
    }


def condition(
    field: ConditionField,
    operator: ConditionOperator,
    value: str = "",
    header: str | None = None,
    negate: bool = False,
) -> Condition:
    return Condition(field, operator, value, header, negate)


def test_reads_a_definition_and_writes_it_back_as_stored() -> None:
    component = Component.from_dict(definition(name="  Block the admin area "), 4)

    assert component.id == 4
    assert component.stage_id() == "component:4"
    assert component.to_dict() == {
        "name": "Block the admin area",
        "description": "Nobody outside the office opens /admin.",
        "match": "all",
        "action": "deny",
        "conditions": [
            {
                "field": "path",
                "operator": "prefix",
                "value": "/admin",
                "header": None,
                "negate": False,
            },
            {
                "field": "ip",
                "operator": "in_range",
                "value": "192.0.2.0/24",
                "header": None,
                "negate": True,
            },
        ],
    }
    assert Component.from_dict(dict(component.to_dict()), 4) == component


def test_describes_itself_as_a_custom_stage_checked_in_memory() -> None:
    stage = Component.from_dict(definition(action="challenge"), 2).describe()

    assert stage.id == "component:2"
    assert stage.name == "Block the admin area"
    assert stage.kind is StageKind.CUSTOM
    assert stage.verdicts == (Action.CHALLENGE,)
    assert stage.cost is StageCost.MEMORY


def test_has_no_stage_id_before_it_is_stored() -> None:
    with pytest.raises(RuntimeError, match="no stage id before it is stored"):
        Component.from_dict(definition()).stage_id()


def test_reads_the_component_id_from_a_stage_id() -> None:
    assert Component.id_of("component:12") == 12
    assert Component.id_of("component:0") is None
    assert Component.id_of("component:x") is None
    assert Component.id_of("component:1\n") is None
    assert Component.id_of("ip") is None


def test_keeps_its_id_when_given_one() -> None:
    component = Component.from_dict(definition())

    assert component.id is None
    assert component.with_id(9).stage_id() == "component:9"
    assert component.with_id(9).conditions == component.conditions


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        pytest.param({"name": " "}, "name", id="no name"),
        pytest.param({"name": 5}, "name", id="a name that is not text"),
        pytest.param({"name": "a" * 101}, "name", id="a name too long"),
        pytest.param({"name": "a\nb"}, "name", id="a name on two lines"),
        pytest.param({"description": []}, "description", id="a description that is not text"),
        pytest.param({"description": "a" * 501}, "description", id="a description too long"),
        pytest.param(
            {"description": "a\x07"}, "description", id="a description with a control character"
        ),
        pytest.param({"match": "some"}, "match", id="no match"),
        pytest.param({"action": "queue"}, "action", id="no action"),
        pytest.param({"conditions": []}, "conditions", id="no conditions"),
        pytest.param({"conditions": {"a": {}}}, "conditions", id="conditions not a list"),
        pytest.param(
            {"conditions": [{"field": "method", "operator": "equals", "value": "GET"}] * 21},
            "conditions",
            id="too many conditions",
        ),
        pytest.param(
            {"conditions": ["x"]}, "conditions.0.field", id="a condition that is not an array"
        ),
        pytest.param(
            {"conditions": [{"field": "cookie", "operator": "equals", "value": "a"}]},
            "conditions.0.field",
            id="an unknown field",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "regex", "value": "/a"}]},
            "conditions.0.operator",
            id="an unknown operator",
        ),
        pytest.param(
            {"conditions": [{"field": "ip", "operator": "equals", "value": "192.0.2.1"}]},
            "conditions.0.operator",
            id="an operator the field does not take",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "equals", "value": 1}]},
            "conditions.0.value",
            id="a value that is not text",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "equals", "value": " "}]},
            "conditions.0.value",
            id="a blank value",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "equals", "value": "/" + "a" * 512}]},
            "conditions.0.value",
            id="a value too long",
        ),
        pytest.param(
            {"conditions": [{"field": "user_agent", "operator": "contains", "value": "bot\x00"}]},
            "conditions.0.value",
            id="a value with a control character",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "prefix", "value": "admin"}]},
            "conditions.0.value",
            id="a path without a slash",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "equals", "value": "/admin/"}]},
            "conditions.0.value",
            id="a path with a trailing slash",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "prefix", "value": "//admin"}]},
            "conditions.0.value",
            id="a path with a doubled slash",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "prefix", "value": "/x/../admin"}]},
            "conditions.0.value",
            id="a path with a dot segment",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "glob", "value": "/%61dmin/*"}]},
            "conditions.0.value",
            id="a path percent-encoded",
        ),
        pytest.param(
            {"conditions": [{"field": "path", "operator": "glob", "value": "/" + "*a" * 9}]},
            "conditions.0.value",
            id="a pattern with too many stars",
        ),
        pytest.param(
            {"conditions": [{"field": "method", "operator": "equals", "value": "get"}]},
            "conditions.0.value",
            id="a method not known",
        ),
        pytest.param(
            {"conditions": [{"field": "ip", "operator": "in_range", "value": "192.0.2.300"}]},
            "conditions.0.value",
            id="an address that is not one",
        ),
        pytest.param(
            {"conditions": [{"field": "header", "operator": "present"}]},
            "conditions.0.header",
            id="a header without a name",
        ),
        pytest.param(
            {"conditions": [{"field": "header", "operator": "present", "header": 5}]},
            "conditions.0.header",
            id="a header name that is not text",
        ),
        pytest.param(
            {"conditions": [{"field": "header", "operator": "present", "header": "X Key"}]},
            "conditions.0.header",
            id="a header name with a space",
        ),
        pytest.param(
            {
                "conditions": [
                    {"field": "path", "operator": "prefix", "value": "/", "header": "X-Key"}
                ]
            },
            "conditions.0.header",
            id="a header name on another field",
        ),
        pytest.param(
            {
                "conditions": [
                    {"field": "header", "operator": "present", "header": "X-Key", "value": "a"}
                ]
            },
            "conditions.0.value",
            id='a value for "present"',
        ),
        pytest.param(
            {
                "conditions": [
                    {"field": "method", "operator": "equals", "value": "GET", "negate": "yes"}
                ]
            },
            "conditions.0.negate",
            id="negate that is not a boolean",
        ),
    ],
)
def test_refuses_a_definition_that_does_not_fit_naming_the_field(
    overrides: dict[str, Any], field: str
) -> None:
    with pytest.raises(InvalidComponent) as caught:
        Component.from_dict(definition(**overrides))

    assert caught.value.field == field


def test_keeps_the_error_of_a_condition_as_the_cause() -> None:
    with pytest.raises(InvalidComponent) as caught:
        Component.from_dict(definition(conditions=[{"field": "ip", "operator": "in_range"}]))

    assert caught.value.field == "conditions.0.value"
    assert isinstance(caught.value.__cause__, InvalidComponent)
    assert caught.value.__cause__.field == "value"
    assert InvalidComponent("No.").under("conditions.1").field == "conditions.1"


def test_reads_an_empty_header_name_and_missing_values_as_none() -> None:
    component = Component.from_dict(
        definition(
            description=None,
            conditions=[
                {"field": "path", "operator": "prefix", "value": "/a", "header": "", "negate": None}
            ],
        )
    )

    assert component.description == ""
    assert component.conditions[0].header is None
    assert component.conditions[0].negate is False


def test_says_how_to_write_a_path_the_application_sees() -> None:
    with pytest.raises(InvalidComponent, match='trailing "/": /admin/users'):
        Component.from_dict(
            definition(
                conditions=[{"field": "path", "operator": "prefix", "value": "/%61dmin//users/"}]
            )
        )


def test_refuses_an_id_that_is_not_positive() -> None:
    with pytest.raises(InvalidComponent, match="positive"):
        Component.from_dict(definition(), 0)


def test_refuses_a_bool_for_an_id_as_php_strict_types_do() -> None:
    component = Component.from_dict(definition())

    with pytest.raises(TypeError, match="bool given"):
        Component.from_dict(definition(), True)
    with pytest.raises(TypeError, match="bool given"):
        component.with_id(True)
    with pytest.raises(TypeError, match="bool given"):
        dataclasses.replace(component, id=True)


def test_refuses_one_string_for_the_conditions() -> None:
    with pytest.raises(TypeError, match=r"^The conditions must be a list, not one string\.$"):
        Component(None, "x", "", ComponentMatch.ALL, ComponentAction.DENY, "path")  # type: ignore[arg-type]


def test_refuses_a_negate_that_is_not_a_bool_as_php_strict_types_do() -> None:
    with pytest.raises(TypeError, match=r'^"negate" must be a bool, int given\.$'):
        Condition(Field.METHOD, Op.EQUALS, "GET", None, 1)  # type: ignore[arg-type]


def test_rebuilds_and_checks_a_condition_or_a_component_on_replace() -> None:
    get = condition(Field.METHOD, Op.EQUALS, "GET")
    not_get = dataclasses.replace(get, negate=True)
    in_range = condition(Field.IP, Op.IN_RANGE, "192.0.2.0/24")
    component = Component.from_dict(definition())

    assert not_get == condition(Field.METHOD, Op.EQUALS, "GET", None, True)
    assert not_get.matches(Visitor("192.0.2.1", method="POST"))
    assert dataclasses.replace(in_range, value="198.51.100.0/24").matches(Visitor("198.51.100.7"))
    assert dataclasses.replace(component, id=3).stage_id() == "component:3"

    with pytest.raises(InvalidComponent) as caught:
        dataclasses.replace(get, value="FETCH")

    assert caught.value.field == "value"


def test_keeps_the_message_of_an_address_that_is_not_one() -> None:
    with pytest.raises(InvalidComponent, match=r"192\.0\.2\.300") as caught:
        condition(Field.IP, Op.IN_RANGE, "192.0.2.300")

    assert isinstance(caught.value.__cause__, ValueError)


V = "192.0.2.1"


@pytest.mark.parametrize(
    ("given", "visitor", "matches"),
    [
        pytest.param(
            condition(Field.PATH, Op.EQUALS, "/login"),
            Visitor(V, path="/login"),
            True,
            id="path equals",
        ),
        pytest.param(
            condition(Field.PATH, Op.EQUALS, "/login"),
            Visitor(V, path="/Login"),
            False,
            id="path equals is case-sensitive",
        ),
        pytest.param(
            condition(Field.PATH, Op.EQUALS, "/login"),
            Visitor(V, path="/login/"),
            True,
            id="path equals ignores a trailing slash",
        ),
        pytest.param(
            condition(Field.PATH, Op.PREFIX, "/api"),
            Visitor(V, path="/api/v1/users"),
            True,
            id="path prefix",
        ),
        pytest.param(
            condition(Field.PATH, Op.PREFIX, "/webhooks"),
            Visitor(V, path="/webhooks"),
            True,
            id="path prefix, the path itself",
        ),
        pytest.param(
            condition(Field.PATH, Op.PREFIX, "/webhooks"),
            Visitor(V, path="/webhooksevil"),
            False,
            id="path prefix stops at a segment",
        ),
        pytest.param(
            condition(Field.PATH, Op.PREFIX, "/"),
            Visitor(V, path="/anything"),
            True,
            id="path prefix, the root",
        ),
        pytest.param(
            condition(Field.PATH, Op.PREFIX, "/api"),
            Visitor(V, path="/apix"),
            False,
            id="path prefix, another path",
        ),
        pytest.param(
            condition(Field.PATH, Op.PREFIX, "/admin"),
            Visitor(V, path="/%61dmin/users"),
            True,
            id="path prefix, percent-encoded",
        ),
        pytest.param(
            condition(Field.PATH, Op.PREFIX, "/admin"),
            Visitor(V, path="//admin"),
            True,
            id="path prefix, doubled slashes",
        ),
        pytest.param(
            condition(Field.PATH, Op.PREFIX, "/admin"),
            Visitor(V, path="/x/../admin"),
            True,
            id="path prefix, dot segments",
        ),
        pytest.param(
            condition(Field.PATH, Op.PREFIX, "/admin"),
            Visitor(V, path="/admin/"),
            True,
            id="path prefix, trailing slash",
        ),
        pytest.param(
            condition(Field.PATH, Op.GLOB, "/wp-*.php"),
            Visitor(V, path="/wp-login%2Ephp"),
            True,
            id="path glob, percent-encoded",
        ),
        pytest.param(
            condition(Field.PATH, Op.GLOB, "/wp-*.php"),
            Visitor(V, path="/wp-login.php"),
            True,
            id="path glob",
        ),
        pytest.param(
            condition(Field.PATH, Op.GLOB, "/wp-*.php"),
            Visitor(V, path="/wp-login.php5"),
            False,
            id="path glob, no match",
        ),
        pytest.param(
            condition(Field.METHOD, Op.EQUALS, "POST"), Visitor(V, method="post"), True, id="method"
        ),
        pytest.param(
            condition(Field.METHOD, Op.EQUALS, "POST"),
            Visitor(V, method="GET"),
            False,
            id="method, another",
        ),
        pytest.param(
            condition(Field.METHOD, Op.EQUALS, "GET"),
            Visitor(V, method="HEAD"),
            True,
            id="GET also matches HEAD",
        ),
        pytest.param(
            condition(Field.METHOD, Op.EQUALS, "HEAD"),
            Visitor(V, method="GET"),
            False,
            id="HEAD does not match GET",
        ),
        pytest.param(
            condition(Field.HEADER, Op.PRESENT, header="X-Api-Key"),
            Visitor(V, headers={"x-api-key": "k"}),
            True,
            id="header present",
        ),
        pytest.param(
            condition(Field.HEADER, Op.PRESENT, header="X-Api-Key"),
            Visitor(V, headers={"X-Api-Key": " "}),
            False,
            id="header blank is not present",
        ),
        pytest.param(
            condition(Field.HEADER, Op.PRESENT, header="X-Api-Key"),
            Visitor(V),
            False,
            id="header missing is not present",
        ),
        pytest.param(
            condition(Field.HEADER, Op.EQUALS, "yes", "X-Test"),
            Visitor(V, headers={"X-Test": "yes"}),
            True,
            id="header equals",
        ),
        pytest.param(
            condition(Field.HEADER, Op.EQUALS, "yes", "X-Test"),
            Visitor(V, headers={"X-Test": "Yes"}),
            False,
            id="header equals is exact",
        ),
        pytest.param(
            condition(Field.HEADER, Op.EQUALS, "yes", "X-Test"),
            Visitor(V),
            False,
            id="header equals, missing",
        ),
        pytest.param(
            condition(Field.HEADER, Op.CONTAINS, "sqlmap", "X-Scanner"),
            Visitor(V, headers={"X-Scanner": "SQLMap/1.8"}),
            True,
            id="header contains",
        ),
        pytest.param(
            condition(Field.HEADER, Op.CONTAINS, "sqlmap", "X-Scanner"),
            Visitor(V),
            False,
            id="header contains, missing",
        ),
        pytest.param(
            condition(Field.USER_AGENT, Op.CONTAINS, "python-requests"),
            Visitor(V, "Python-Requests/2.31"),
            True,
            id="user agent contains",
        ),
        pytest.param(
            condition(Field.USER_AGENT, Op.EQUALS, "curl/8.0"),
            Visitor(V, "CURL/8.0"),
            True,
            id="user agent equals",
        ),
        pytest.param(
            condition(Field.USER_AGENT, Op.EQUALS, "curl/8.0"),
            Visitor(V, "curl/8.0.1"),
            False,
            id="user agent equals, another",
        ),
        pytest.param(
            condition(Field.IP, Op.IN_RANGE, "2001:db8::/32"),
            Visitor("2001:db8::1"),
            True,
            id="ip in a range",
        ),
        pytest.param(
            condition(Field.IP, Op.IN_RANGE, "2001:db8::/32"),
            Visitor(V),
            False,
            id="ip outside a range",
        ),
        pytest.param(
            condition(Field.IP, Op.IN_RANGE, "192.0.2.1"), Visitor(V), True, id="ip one address"
        ),
    ],
)
def test_matches_each_field_by_its_operator(
    given: Condition, visitor: Visitor, matches: bool
) -> None:
    negated = Condition(given.field, given.operator, given.value, given.header, True)

    assert given.matches(visitor) is matches
    assert negated.matches(visitor) is not matches


def test_compares_text_without_folding_letters_outside_ascii() -> None:
    # PHP's stripos() and strcasecmp() fold ASCII letters only.
    assert not condition(Field.USER_AGENT, Op.CONTAINS, "ä-bot").matches(Visitor(V, "Ä-BOT/1"))
    assert not condition(Field.USER_AGENT, Op.EQUALS, "ä-bot").matches(Visitor(V, "Ä-BOT"))
    assert condition(Field.USER_AGENT, Op.EQUALS, "Ä-bot").matches(Visitor(V, "Ä-BOT"))


@pytest.mark.parametrize(
    ("match", "path", "method", "matches"),
    [
        pytest.param(ComponentMatch.ALL, "/api/x", "POST", True, id="all, both hold"),
        pytest.param(ComponentMatch.ALL, "/api/x", "GET", False, id="all, one holds"),
        pytest.param(ComponentMatch.ANY, "/home", "POST", True, id="any, one holds"),
        pytest.param(ComponentMatch.ANY, "/home", "GET", False, id="any, none holds"),
    ],
)
def test_needs_every_condition_or_any(
    match: ComponentMatch, path: str, method: str, matches: bool
) -> None:
    component = Component(
        1,
        "API writes",
        "",
        match,
        ComponentAction.DENY,
        [
            condition(Field.PATH, Op.PREFIX, "/api"),
            condition(Field.METHOD, Op.EQUALS, "POST"),
        ],
    )

    assert component.matches(Visitor(V, method=method, path=path)) is matches


A = ComponentAction
WEBHOOKS = [condition(Field.PATH, Op.PREFIX, "/webhooks")]
ADMIN = [condition(Field.PATH, Op.PREFIX, "/admin")]
POST_NOT_API = [
    condition(Field.METHOD, Op.EQUALS, "POST"),
    condition(Field.PATH, Op.PREFIX, "/api", negate=True),
]


@pytest.mark.parametrize(
    ("action", "conditions", "method", "path", "matches"),
    [
        pytest.param(
            A.ALLOW, WEBHOOKS, "POST", "/webhooks/github", True, id="an allow, its own path"
        ),
        pytest.param(
            A.ALLOW, WEBHOOKS, "POST", "/x/../webhooks", False, id="an allow, borrowed through .."
        ),
        pytest.param(
            A.ALLOW, WEBHOOKS, "POST", "/webhooks/../admin", False, id="an allow, left through .."
        ),
        pytest.param(
            A.ALLOW,
            [condition(Field.PATH, Op.EQUALS, "/webhooks/github")],
            "POST",
            "/webhooks//github",
            False,
            id="an allow, borrowed through //",
        ),
        pytest.param(
            A.ALLOW,
            WEBHOOKS,
            "POST",
            "/webhooks/./github",
            True,
            id="an allow, a dot segment inside its own path",
        ),
        pytest.param(
            A.ALLOW, WEBHOOKS, "POST", "/%77ebhooks/github", True, id="an allow, encoded only"
        ),
        pytest.param(
            A.ALLOW, WEBHOOKS, "POST", "/webhooks//", True, id="an allow, a trailing slash"
        ),
        pytest.param(A.ALLOW, WEBHOOKS, "POST", "//webhooks", False, id="an allow, a leading //"),
        pytest.param(
            A.ALLOW, WEBHOOKS, "POST", "/webhooks%2F", False, id="an allow, an encoded trailing /"
        ),
        pytest.param(
            A.ALLOW, WEBHOOKS, "POST", "/%2Fwebhooks", False, id="an allow, an encoded leading /"
        ),
        pytest.param(
            A.ALLOW,
            WEBHOOKS,
            "POST",
            "/webhooks//github",
            False,
            id="an allow, an empty segment below it",
        ),
        pytest.param(A.DENY, ADMIN, "GET", "/admin%2F", True, id="a deny, an encoded trailing /"),
        pytest.param(A.DENY, ADMIN, "GET", "//admin", True, id="a deny, a leading //"),
        pytest.param(
            A.ALLOW,
            [condition(Field.PATH, Op.PREFIX, "/admin", negate=True)],
            "GET",
            "/admin/../home",
            False,
            id="an allow, a negated path dodged through ..",
        ),
        pytest.param(A.DENY, ADMIN, "GET", "/admin", True, id="a deny, its own path"),
        pytest.param(A.DENY, ADMIN, "GET", "/x/../admin", True, id="a deny, reached through .."),
        pytest.param(A.DENY, ADMIN, "GET", "/admin/../home", True, id="a deny, routed past .."),
        pytest.param(A.DENY, ADMIN, "GET", "/x/../home", False, id="a deny, another path"),
        pytest.param(
            A.CHALLENGE,
            [condition(Field.PATH, Op.EQUALS, "/login")],
            "GET",
            "/x//../login",
            True,
            id="a challenge, reached through //",
        ),
        pytest.param(
            A.DENY,
            POST_NOT_API,
            "POST",
            "/login/../api",
            True,
            id="a deny on POST and not /api, dodged through ..",
        ),
        pytest.param(
            A.DENY,
            POST_NOT_API,
            "POST",
            "/api/orders",
            False,
            id="a deny on POST and not /api, the API itself",
        ),
    ],
)
def test_reads_a_path_with_double_slashes_dots_the_safe_way_for_what_it_does(
    action: ComponentAction, conditions: list[Condition], method: str, path: str, matches: bool
) -> None:
    component = Component(1, "Paths", "", ComponentMatch.ALL, action, conditions)

    assert component.matches(Visitor(V, method=method, path=path)) is matches


@pytest.mark.parametrize(
    ("action", "verdict"),
    [
        (ComponentAction.ALLOW, Action.ALLOW),
        (ComponentAction.DENY, Action.DENY),
        (ComponentAction.CHALLENGE, Action.CHALLENGE),
    ],
)
def test_gives_the_component_action_as_a_verdict_with_its_name_or_passes(
    action: ComponentAction, verdict: Action
) -> None:
    component = Component(
        1,
        "Probe paths",
        "",
        ComponentMatch.ANY,
        action,
        [condition(Field.PATH, Op.GLOB, "/.env*")],
    )
    stage = ComponentStage(component)

    given = stage.inspect(Visitor(V, path="/.env.backup"))

    assert stage.component is component
    assert given is not None
    assert given.action is verdict
    assert given.reason is Reason.CUSTOM_RULE
    assert given.detail == "Probe paths"
    assert stage.inspect(Visitor(V, path="/home")) is None


@pytest.mark.parametrize(
    ("pattern", "subject", "matches"),
    [
        ("/a", "/a", True),
        ("/a", "/b", False),
        ("*", "", True),
        ("/*", "/x/y/z", True),
        ("/api/*/users", "/api/v1/users", True),
        ("/api/*/users", "/api/v1/users/2", False),
        ("/a*b*c", "/abc", True),
        ("/a*b*c", "/aXbYc", True),
        ("/a*b*c", "/acb", False),
        ("/a**b", "/ab", True),
        ("/ab*ba", "/aba", False),
        ("/x*", "/", False),
        ("*.php", "/index.php", True),
        ("/a*a*a*a*a*a*a*b", "/" + "a" * 5000, False),
    ],
)
def test_matches_a_glob_with_stars_for_any_run_of_characters(
    pattern: str, subject: str, matches: bool
) -> None:
    assert Glob.matches(pattern, subject) is matches


def test_stays_fast_on_a_long_path_whatever_the_pattern() -> None:
    start = time.perf_counter()

    for _ in range(100):
        Glob.matches("/*a*a*a*a*a*a*a*b", "/" + "a" * 8000)

    assert time.perf_counter() - start < 1.0
