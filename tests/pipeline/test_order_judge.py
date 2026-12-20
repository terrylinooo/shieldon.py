"""OrderJudgeTest.php: the order judge's findings on orders of the pipeline."""

from collections.abc import Sequence

from tests.fakes.pipelines import Pipelines

from shieldon.components.component import Component
from shieldon.enums.action import Action
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.finding_severity import FindingSeverity
from shieldon.enums.order_problem import OrderProblem
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rdns_rule import RdnsRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.stage_description import StageDescription
from shieldon.pipeline.order_finding import OrderFinding
from shieldon.pipeline.order_judge import OrderJudge
from shieldon.pipeline.pipeline_refused import PipelineRefused

type Judged = list[tuple[str, str | None, str | None]]

PARTNERS = StageDescription(
    "app.partners",
    "Partners",
    kind=StageKind.RULE,
    verdicts=[Action.ALLOW],
    cost=StageCost.MEMORY,
)


class Plain:
    """A stage that does not describe itself (PHP's stdClass in the tests)."""


def judged(
    stages: Sequence[type | StageDescription | Component], temporary_bans: bool = False
) -> Judged:
    """The findings when only ``stages`` are on, in that order.

    Classes and descriptions are configured, components built in the panel.
    """
    components = [stage for stage in stages if isinstance(stage, Component)]
    configured = [stage for stage in stages if not isinstance(stage, Component)]
    layout = Pipelines.layout(configured, components)
    on = [
        stage.stage_id()
        if isinstance(stage, Component)
        else stage.id
        if isinstance(stage, StageDescription)
        else Pipelines.entry(stage).id()
        for stage in stages
    ]
    off = [id for id in layout.ids() if id not in on]

    return [
        (finding.problem.value, finding.stage, finding.other)
        for finding in OrderJudge().judge(layout.rearranged([*on, *off], off), temporary_bans)
    ]


def test_finds_nothing_wrong_with_the_default_order() -> None:
    layout = Pipelines.layout(
        [
            IpRule,
            RuleListRule,
            TrustedBotRule,
            HoneypotRule,
            UserAgentRule,
            HeaderRule,
            FrequencyFilter,
        ]
    )

    assert OrderJudge().judge(layout, True) == []


def test_refuses_a_stage_that_allows_after_a_filter() -> None:
    for stage_class, id in [
        (IpRule, "ip"),
        (RuleListRule, "rule_list"),
        (TrustedBotRule, "trusted_bots"),
    ]:
        assert ("allow_after_filter", id, "frequency") in judged([FrequencyFilter, stage_class])


def test_only_warns_of_a_component_or_an_app_stage_that_allows_after_a_filter() -> None:
    # Count everyone, let the API past the cookie check, then check the cookie.
    allow = Pipelines.component(4, ComponentAction.ALLOW)

    assert judged([FrequencyFilter, allow, CookieFilter]) == [
        ("custom_allow_after_filter", "component:4", "frequency")
    ]
    assert judged([FrequencyFilter, PARTNERS]) == [
        ("custom_allow_after_filter", "app.partners", "frequency")
    ]
    assert OrderProblem.CUSTOM_ALLOW_AFTER_FILTER.severity() is FindingSeverity.WARNING


def test_refuses_the_stored_rules_after_a_rule_that_blocks_other_than_the_ip_rule() -> None:
    assert judged([IpRule, UserAgentRule, RuleListRule]) == [
        ("manual_rules_shadowed", "rule_list", "user_agent")
    ]
    assert judged([IpRule, Pipelines.component(2), RuleListRule]) == [
        ("manual_rules_shadowed", "rule_list", "component:2")
    ]
    assert judged([IpRule, RuleListRule]) == []


def test_refuses_a_built_in_stage_that_allows_before_the_stored_rules_which_lets_banned_in() -> (
    None
):
    assert judged([TrustedBotRule, RuleListRule]) == [("bans_skipped", "trusted_bots", "rule_list")]


def test_warns_of_a_component_or_an_app_stage_that_allows_before_the_stored_rules() -> None:
    allow = Pipelines.component(1, ComponentAction.ALLOW)

    assert judged([IpRule, allow, RuleListRule]) == [
        ("custom_bans_skipped", "component:1", "rule_list")
    ]
    assert judged([IpRule, PARTNERS, RuleListRule]) == [
        ("custom_bans_skipped", "app.partners", "rule_list")
    ]
    assert judged([IpRule, RuleListRule, allow]) == []


def test_warns_of_a_component_or_an_app_stage_that_allows_before_the_ip_rule() -> None:
    # Who it lets in skips the IP rule's deny list.
    assert judged([Pipelines.component(1, ComponentAction.ALLOW), IpRule]) == [
        ("custom_allow_before_ip", "component:1", "ip")
    ]


def test_refuses_the_ip_rule_after_a_rule_that_blocks_other_than_the_stored_rules() -> None:
    assert judged([HeaderRule, IpRule]) == [("allow_list_shadowed", "ip", "header")]


def test_warns_of_the_stored_rules_before_the_ip_rule_where_a_ban_wins_over_the_allow_list() -> (
    None
):
    assert judged([RuleListRule, IpRule]) == [("bans_over_allow_list", "rule_list", "ip")]


def test_warns_of_a_stage_that_blocks_before_the_trusted_crawlers() -> None:
    challenge = Pipelines.component(3, ComponentAction.CHALLENGE)

    assert judged([IpRule, RuleListRule, UserAgentRule, challenge, TrustedBotRule]) == [
        ("crawlers_blocked", "user_agent", "trusted_bots"),
        ("crawlers_blocked", "component:3", "trusted_bots"),
    ]
    assert judged([IpRule, RuleListRule, TrustedBotRule, UserAgentRule]) == []


def test_warns_of_the_honeypot_before_a_stage_that_allows_once() -> None:
    allow = Pipelines.component(5, ComponentAction.ALLOW)

    # Before the trusted crawlers: this finding, not crawlers_blocked as well.
    assert judged([IpRule, RuleListRule, HoneypotRule, TrustedBotRule]) == [
        ("ban_before_allow", "honeypot", "trusted_bots")
    ]
    assert ("ban_before_allow", "honeypot", "component:5") in judged(
        [IpRule, RuleListRule, HoneypotRule, allow, TrustedBotRule]
    )
    assert judged([IpRule, RuleListRule, TrustedBotRule, HoneypotRule, PARTNERS]) == [
        ("ban_before_allow", "honeypot", "app.partners")
    ]
    assert judged([IpRule, RuleListRule, TrustedBotRule, PARTNERS, HoneypotRule]) == []
    assert OrderProblem.BAN_BEFORE_ALLOW.severity() is FindingSeverity.WARNING
    assert not OrderProblem.BAN_BEFORE_ALLOW.needs_confirmation()


def test_warns_of_an_app_stage_that_asks_for_bans_before_a_stage_that_allows() -> None:
    tarpit = StageDescription(
        "app.tarpit",
        "Tarpit",
        kind=StageKind.RULE,
        verdicts=[Action.DENY],
        cost=StageCost.MEMORY,
        bans=True,
    )
    blocker = StageDescription(
        "app.blocker", "Blocker", kind=StageKind.RULE, verdicts=[Action.DENY], cost=StageCost.MEMORY
    )

    assert judged([IpRule, RuleListRule, tarpit, TrustedBotRule]) == [
        ("ban_before_allow", "app.tarpit", "trusted_bots")
    ]
    # A stage that only denies is told it blocks the crawlers instead.
    assert judged([IpRule, RuleListRule, blocker, TrustedBotRule]) == [
        ("crawlers_blocked", "app.blocker", "trusted_bots")
    ]
    assert HoneypotRule.describe().bans
    assert not TrustedBotRule.describe().bans


def test_refuses_the_honeypot_before_the_allow_list_or_the_stored_rules() -> None:
    assert judged([HoneypotRule, IpRule, RuleListRule]) == [
        ("allow_list_shadowed", "ip", "honeypot"),
        ("manual_rules_shadowed", "rule_list", "honeypot"),
    ]
    assert judged([IpRule, HoneypotRule, RuleListRule]) == [
        ("manual_rules_shadowed", "rule_list", "honeypot")
    ]


def test_warns_of_the_honeypot_below_a_filter_or_a_dns_rule() -> None:
    assert judged([IpRule, FrequencyFilter, HoneypotRule]) == [
        ("deny_after_filter", "honeypot", "frequency")
    ]
    assert judged([IpRule, RdnsRule, HoneypotRule]) == [("costly_before_cheap", "rdns", "honeypot")]


def test_warns_of_a_stage_that_denies_or_challenges_after_a_filter() -> None:
    challenge = Pipelines.component(2, ComponentAction.CHALLENGE)

    assert judged([IpRule, FrequencyFilter, Pipelines.component(2)]) == [
        ("deny_after_filter", "component:2", "frequency")
    ]
    assert judged([IpRule, FrequencyFilter, challenge]) == [
        ("deny_after_filter", "component:2", "frequency")
    ]


def test_warns_of_a_dns_rule_before_a_cheaper_rule_that_denies() -> None:
    assert judged([RdnsRule, UserAgentRule]) == [("costly_before_cheap", "rdns", "user_agent")]
    assert judged([UserAgentRule, RdnsRule]) == []
    # The crawler rule allows, so it belongs early whatever it costs.
    assert judged([TrustedBotRule, UserAgentRule]) == []


def test_warns_of_the_online_limit_without_the_frequency_filter_before_it() -> None:
    assert judged([SessionLimitFilter, FrequencyFilter]) == [
        ("session_limit_unguarded", "session_limit", "frequency")
    ]
    assert judged([FrequencyFilter, SessionLimitFilter]) == []


def test_warns_when_the_stored_rules_are_off_while_temporary_bans_are_on() -> None:
    assert judged([IpRule], True) == [("stored_rules_off", "rule_list", None)]
    assert judged([IpRule]) == []


def test_asks_for_a_confirmation_only_for_an_order_that_opens_the_site_up() -> None:
    assert [problem for problem in OrderProblem if problem.needs_confirmation()] == [
        OrderProblem.CUSTOM_BANS_SKIPPED,
        OrderProblem.CUSTOM_ALLOW_BEFORE_IP,
        OrderProblem.STORED_RULES_OFF,
        OrderProblem.NOTHING_ENABLED,
    ]


def test_warns_when_every_stage_is_off() -> None:
    layout = Pipelines.layout([IpRule])
    off = layout.rearranged(layout.ids(), layout.ids())

    assert OrderJudge().judge(off) == [OrderFinding(OrderProblem.NOTHING_ENABLED)]


def test_judges_an_app_stage_by_what_it_says_it_does_and_leaves_a_plain_one_alone() -> None:
    counter = StageDescription(
        "quota",
        "Quota",
        kind=StageKind.FILTER,
        verdicts=[Action.CHALLENGE],
        cost=StageCost.COUNTERS,
    )

    assert judged([counter, IpRule]) == [("allow_after_filter", "ip", "quota")]
    assert judged([Plain, IpRule]) == []


def test_lists_errors_before_warnings() -> None:
    assert judged([FrequencyFilter, UserAgentRule, IpRule]) == [
        ("allow_after_filter", "ip", "frequency"),
        ("allow_list_shadowed", "ip", "user_agent"),
        ("deny_after_filter", "user_agent", "frequency"),
    ]
    assert OrderProblem.ALLOW_LIST_SHADOWED.severity() is FindingSeverity.ERROR
    assert OrderProblem.DENY_AFTER_FILTER.severity() is FindingSeverity.WARNING
    assert not OrderFinding(OrderProblem.COSTLY_BEFORE_CHEAP).is_error()


def test_only_judges_the_stages_that_are_on() -> None:
    # The frequency filter comes first but is off.
    layout = Pipelines.layout([IpRule, FrequencyFilter])
    off = [id for id in layout.ids() if id != "ip"]
    order = ["frequency", "ip", *[id for id in off if id != "frequency"]]

    assert OrderJudge().judge(layout.rearranged(order, off)) == []


def test_refuses_an_order_naming_its_errors_and_keeping_every_finding() -> None:
    findings = [
        OrderFinding(OrderProblem.DENY_AFTER_FILTER, "user_agent", "frequency"),
        OrderFinding(OrderProblem.ALLOW_AFTER_FILTER, "ip", "frequency"),
        OrderFinding(OrderProblem.NOTHING_ENABLED),
        OrderFinding(OrderProblem.ALLOW_LIST_SHADOWED),
    ]
    refused = PipelineRefused(findings)

    assert str(refused) == (
        "This order of the pipeline is refused: allow_after_filter (ip), allow_list_shadowed."
    )
    assert refused.findings == tuple(findings)
    assert isinstance(refused, ValueError)
