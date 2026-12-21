"""PipelineLayoutTest.php: the order and the switches of the pipeline."""

import pytest
from tests.fakes.pipelines import Pipelines

from shieldon.enums.component_action import ComponentAction
from shieldon.enums.stage_kind import StageKind
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.stage_description import StageDescription
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout

DEFAULT_STAGES: list[type | StageDescription] = [
    IpRule,
    RuleListRule,
    TrustedBotRule,
    UserAgentRule,
    HeaderRule,
    FrequencyFilter,
]


class Plain:
    """A stage that does not describe itself (PHP's stdClass in the tests)."""


PLAIN = StageDescription.for_class(Plain).id


def switches(layout: PipelineLayout) -> dict[str, bool]:
    return {entry.id(): entry.enabled for entry in layout.entries}


def test_runs_the_configured_stages_in_their_order_and_offers_the_other_built_ins_off() -> None:
    layout = Pipelines.layout(DEFAULT_STAGES)
    ip = layout.find("ip")

    assert layout.ids() == [
        "ip", "rule_list", "trusted_bots", "honeypot", "probes", "user_agent", "header", "rdns",
        "frequency", "cookie", "referer", "multi_session", "session_limit",
    ]  # fmt: skip
    assert [entry.id() for entry in layout.enabled()] == [
        "ip", "rule_list", "trusted_bots", "user_agent", "header", "frequency",
    ]  # fmt: skip
    assert not layout.stored
    assert not layout.differs_from_default()
    assert ip is not None
    assert ip.source is StageSource.BUILTIN
    assert ip.stage_class is IpRule


def test_keeps_an_unusual_configured_order_putting_each_left_out_built_in_after_its_own() -> None:
    layout = Pipelines.layout([FrequencyFilter, IpRule])

    assert layout.ids() == [
        "frequency", "cookie", "referer", "multi_session", "session_limit", "ip", "rule_list",
        "trusted_bots", "honeypot", "probes", "user_agent", "header", "rdns",
    ]  # fmt: skip


def test_lists_an_app_stage_under_its_id_when_it_describes_itself_under_its_class_otherwise() -> (
    None
):
    own = StageDescription("geo", "Countries", kind=StageKind.RULE)
    layout = Pipelines.layout([IpRule, own, Plain, FrequencyFilter])
    geo = layout.find("geo")
    plain = layout.find(PLAIN)

    assert layout.ids()[:4] == ["ip", "rule_list", "trusted_bots", "honeypot"]
    assert geo is not None
    assert geo.source is StageSource.APP
    assert plain is not None
    assert not plain.stage.described
    assert plain.stage.name == "Plain"
    assert plain.source is StageSource.APP
    assert layout.is_enabled("geo")
    assert not layout.is_enabled("missing")
    assert layout.find("missing") is None


def test_runs_a_class_listed_twice_once() -> None:
    assert len(Pipelines.layout([IpRule, IpRule]).ids()) == 13


def test_puts_new_components_before_the_first_filter_switched_off() -> None:
    layout = Pipelines.layout(DEFAULT_STAGES, [Pipelines.component(3), Pipelines.component(7)])
    component = layout.find("component:3")

    assert layout.ids() == [
        "ip", "rule_list", "trusted_bots", "honeypot", "probes", "user_agent", "header", "rdns",
        "component:3", "component:7", "frequency", "cookie", "referer", "multi_session",
        "session_limit",
    ]  # fmt: skip
    assert not layout.is_enabled("component:3")
    assert component is not None
    assert component.source is StageSource.PANEL


def test_puts_components_last_when_there_is_no_filter_at_all() -> None:
    component = Pipelines.component(1)
    layout = PipelineLayout.arrange(
        [Pipelines.entry(IpRule)],
        [],
        [PipelineEntry(component.describe(), StageSource.PANEL, True, component=component)],
    )

    assert layout.ids() == ["ip", "component:1"]


def test_keeps_a_stored_order_and_its_switches() -> None:
    order = [
        "rule_list", "ip", "trusted_bots", "honeypot", "probes", "component:3", "user_agent",
        "header", "rdns", "frequency", "cookie", "referer", "multi_session", "session_limit",
    ]  # fmt: skip
    layout = Pipelines.layout(
        DEFAULT_STAGES, [Pipelines.component(3)], order, ["header"], ["component:3"]
    )

    assert layout.ids() == order
    assert layout.stored
    assert layout.unknown == ()
    assert layout.differs_from_default()
    assert (
        switches(layout).items()
        >= {
            "rule_list": True,
            "component:3": True,
            "header": False,
            "frequency": True,
        }.items()
    )


def test_puts_a_stage_the_stored_order_does_not_know_after_the_stage_before_it_by_default() -> None:
    # Stored before HeaderRule and the session limit were configured, and before
    # component 9 was built.
    order = ["ip", "rule_list", "trusted_bots", "user_agent", "frequency"]
    layout = Pipelines.layout(
        [*DEFAULT_STAGES, SessionLimitFilter], [Pipelines.component(9)], order, []
    )

    assert layout.ids() == [
        "ip", "rule_list", "trusted_bots", "honeypot", "probes", "user_agent", "header", "rdns",
        "component:9", "frequency", "cookie", "referer", "multi_session", "session_limit",
    ]  # fmt: skip
    assert (
        switches(layout).items()
        >= {
            "header": True,
            "rdns": False,
            "component:9": False,
            "session_limit": True,
        }.items()
    )


def test_puts_a_new_stage_first_when_nothing_before_it_in_the_default_order_is_stored() -> None:
    layout = Pipelines.layout(DEFAULT_STAGES, order=["frequency", "rule_list"])

    assert layout.ids() == [
        "ip", "frequency", "cookie", "referer", "multi_session", "session_limit", "rule_list",
        "trusted_bots", "honeypot", "probes", "user_agent", "header", "rdns",
    ]  # fmt: skip


def test_drops_stages_the_stored_order_or_switches_name_that_are_gone_and_lists_them() -> None:
    layout = Pipelines.layout(
        DEFAULT_STAGES,
        order=["App\\Gone", "ip", "ip", "component:4"],
        disabled=["component:5", "App\\Gone"],
    )

    assert layout.unknown == ("App\\Gone", "component:4", "component:5")
    assert "App\\Gone" not in layout.ids()
    assert len(layout.ids()) == 13


def test_switches_a_stage_off_from_the_stored_switches_even_without_a_stored_order() -> None:
    layout = Pipelines.layout(DEFAULT_STAGES, [Pipelines.component(2)], None, ["ip"])

    assert not layout.is_enabled("ip")
    assert layout.stored
    assert not layout.moved()
    assert layout.overrides() == {"enabled": [], "disabled": ["ip"]}
    assert layout.differs_from_default()


def test_lets_a_stage_switched_off_win_over_the_same_stage_switched_on() -> None:
    layout = Pipelines.layout(DEFAULT_STAGES, disabled=["rdns"], enabled=["rdns"])

    assert not layout.is_enabled("rdns")


def test_follows_the_configuration_after_a_save_for_every_stage_the_page_did_not_switch() -> None:
    # Saved once with the default stages, moving the header rule up and switching
    # the cookie filter on.
    saved = Pipelines.layout(DEFAULT_STAGES)
    order = saved.ids()
    order[5], order[6] = order[6], order[5]
    stored = saved.rearranged(
        order, ["honeypot", "probes", "rdns", "referer", "multi_session", "session_limit"]
    ).to_settings()["values"]

    assert stored == {"pipeline.order": order, "pipeline.enabled": ["cookie"]}

    # Then the configuration gains the session limit and loses the header and the user agent rules.
    later = Pipelines.layout(
        [IpRule, RuleListRule, TrustedBotRule, FrequencyFilter, SessionLimitFilter],
        order=stored["pipeline.order"],
        enabled=stored["pipeline.enabled"],
    )

    assert later.is_enabled("session_limit")
    assert not later.is_enabled("header")
    assert not later.is_enabled("user_agent")
    assert later.is_enabled("cookie")
    assert later.ids()[:7] == [
        "ip", "rule_list", "trusted_bots", "honeypot", "probes", "header", "user_agent",
    ]  # fmt: skip


def test_keeps_a_switch_the_page_made_against_the_configuration_when_it_changes() -> None:
    # The page switched the header rule off; the configuration still lists it,
    # then lists it no more.
    off = Pipelines.layout(DEFAULT_STAGES, disabled=["header"])
    gone = Pipelines.layout([IpRule, FrequencyFilter], disabled=["header"])

    assert not off.is_enabled("header")
    assert not gone.is_enabled("header")
    assert gone.overrides() == {"enabled": [], "disabled": []}


def test_stores_nothing_for_an_order_and_switches_that_are_the_configurations() -> None:
    layout = Pipelines.layout(DEFAULT_STAGES, [Pipelines.component(3)])
    same = layout.rearranged(
        layout.ids(),
        [
            "honeypot", "probes", "rdns", "component:3", "cookie", "referer", "multi_session",
            "session_limit",
        ],
    )  # fmt: skip

    assert not same.stored
    assert same.to_settings() == {
        "values": {},
        "forget": ["pipeline.order", "pipeline.enabled", "pipeline.disabled"],
    }


def test_goes_back_to_the_configuration() -> None:
    layout = Pipelines.layout(
        DEFAULT_STAGES,
        [Pipelines.component(3)],
        ["frequency", "ip"],
        ["ip"],
        ["component:3", "App\\Gone"],
    )
    reset = layout.reset()

    assert layout.stored
    assert layout.unknown == ("App\\Gone",)
    assert not reset.stored
    assert reset.unknown == ()
    assert tuple(reset.ids()) == reset.defaults
    assert not reset.differs_from_default()


def test_rearranges_every_stage_and_stores_the_whole_order_with_the_switches() -> None:
    layout = Pipelines.layout(DEFAULT_STAGES, [Pipelines.component(3, ComponentAction.ALLOW)])
    order = list(reversed(layout.ids()))
    following = layout.rearranged(order, ["frequency"])
    off = [
        "honeypot", "probes", "rdns", "cookie", "referer", "multi_session", "session_limit",
        "component:3",
    ]  # fmt: skip

    assert following.ids() == order
    assert following.stored
    assert following.moved()
    assert following.is_enabled("component:3")
    assert following.is_enabled("rdns")
    assert following.to_settings() == {
        "values": {
            "pipeline.order": order,
            "pipeline.enabled": [
                "session_limit", "multi_session", "referer", "cookie", "component:3", "rdns",
                "probes", "honeypot",
            ],
            "pipeline.disabled": ["frequency"],
        },
        "forget": [],
    }  # fmt: skip
    assert not layout.rearranged(layout.ids(), off).differs_from_default()


ORDER_WITHOUT_SESSION_LIMIT = [
    "ip", "rule_list", "trusted_bots", "user_agent", "header", "rdns", "frequency", "cookie",
    "referer", "multi_session",
]  # fmt: skip


@pytest.mark.parametrize(
    ("order", "disabled"),
    [
        pytest.param(["ip"], [], id="a stage missing"),
        pytest.param(["ip", *ORDER_WITHOUT_SESSION_LIMIT], [], id="a stage twice"),
        pytest.param(
            [*ORDER_WITHOUT_SESSION_LIMIT, "session_limit", "App\\Gone"], [], id="an unknown stage"
        ),
        pytest.param([*ORDER_WITHOUT_SESSION_LIMIT, 3], [], id="not a string"),
        pytest.param(None, ["App\\Gone"], id="switching off a stage there is not"),
        pytest.param(None, [False], id="a switch that is not a string"),
    ],
)
def test_refuses_an_order_that_does_not_name_every_stage_once(
    order: list[object] | None, disabled: list[object]
) -> None:
    layout = Pipelines.layout(DEFAULT_STAGES)

    with pytest.raises(ValueError, match="stage of the pipeline"):
        layout.rearranged(layout.ids() if order is None else order, disabled)


@pytest.mark.parametrize(
    ("order", "disabled", "what"),
    [
        pytest.param("ip", [], "The order", id="order"),
        pytest.param(None, "ip", "The stages switched off", id="disabled"),
    ],
)
def test_refuses_one_string_for_a_list_when_rearranging(
    order: str | None, disabled: list[str] | str, what: str
) -> None:
    layout = Pipelines.layout(DEFAULT_STAGES)

    with pytest.raises(TypeError, match=rf"^{what} must be a list, not one string\.$"):
        layout.rearranged(layout.ids() if order is None else order, disabled)


@pytest.mark.parametrize(
    ("argument", "what"),
    [
        pytest.param("order", "The order", id="order"),
        pytest.param("enabled", "The stages switched on", id="enabled"),
        pytest.param("disabled", "The stages switched off", id="disabled"),
    ],
)
def test_refuses_one_string_for_a_list_when_arranging(argument: str, what: str) -> None:
    with pytest.raises(TypeError, match=rf"^{what} must be a list, not one string\.$"):
        Pipelines.layout(DEFAULT_STAGES, **{argument: "ip"})  # type: ignore[arg-type]


def test_compares_switches_by_value_not_identity() -> None:
    ip = Pipelines.entry(IpRule)

    # A switch given as 1 is the same switch as True.
    layout = PipelineLayout([ip], ["ip"], {"ip": 1}, False, [])  # type: ignore[dict-item]

    assert layout.overrides() == {"enabled": [], "disabled": []}
    assert not layout.differs_from_default()
