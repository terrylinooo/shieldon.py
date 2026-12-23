"""Shieldon's own stages, built from the settings in force (PHP: Inspection\\StageFactory)."""

from pathlib import Path
from typing import Any

import pytest
from tests.fakes.fake_resolver import FakeResolver

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.reason import Reason
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.rdns_rule import RdnsRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_catalog import DEFAULT_STAGES, PipelineCatalog
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.stage_context import StageContext, StageServices
from shieldon.pipeline.stage_factory import StageFactory, crawlers_checked_before
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

CLOCK = FrozenClock(1_700_000_000)


def settings(**values: Any) -> Settings:
    return Settings.resolve(values, {}, SettingsSchema.defaults())


def layout_of(values: Settings, stages: tuple[type, ...] = DEFAULT_STAGES) -> PipelineLayout:
    return PipelineCatalog(stages, InMemoryComponentRepository()).layout(values)


def services(resolver: FakeResolver | None = None) -> StageServices:
    return StageServices(
        rules=InMemoryRuleRepository(CLOCK),
        counters=InMemoryCounterStore(CLOCK),
        clock=CLOCK,
        resolver=resolver if resolver is not None else FakeResolver(),
    )


def factory(**values: Any) -> StageFactory:
    given = settings(**values)

    return StageFactory(services().context(given, layout_of(given)))


def context(**values: Any) -> StageContext:
    given = settings(**values)

    return services().context(given, layout_of(given))


def test_builds_every_built_in_stage() -> None:
    made = StageFactory(context())

    for stage in BuiltinStages.CLASSES:
        built = made.build(stage)

        assert callable(built.inspect)

        if stage is not BuiltinStages.CLASSES[3]:  # The honeypot without a trap file.
            assert type(built) is stage


def test_refuses_a_class_that_is_not_one_of_shieldon_s_own() -> None:
    with pytest.raises(ValueError, match="is not one of Shieldon's own stages"):
        StageFactory(context()).build(object)


def test_builds_the_stored_rules_with_escalation_when_it_is_on() -> None:
    made = factory(bans={"escalation": {"enabled": True, "attempts": 2, "within": 5}})
    assert isinstance(made.rule_list_rule(), RuleListRule)
    assert isinstance(factory().rule_list_rule(), RuleListRule)


def test_builds_the_trusted_crawlers_with_the_app_s_own() -> None:
    made = factory(
        rules={
            "trusted_bots": {
                "defaults": False,
                "bots": {"mine": {"user_agents": ["MineBot"], "domains": ["mine.example"]}},
                "lookups_per_client": 3,
            }
        }
    )

    assert [bot.name for bot in made.trusted_bots()] == ["mine"]
    assert isinstance(made.trusted_bot_rule(), TrustedBotRule)
    assert len(factory().trusted_bots()) > 1

    with pytest.raises(ValueError, match=r'"rules.trusted_bots.bots.mine" must map'):
        factory(rules={"trusted_bots": {"bots": {"mine": "MineBot"}}}).trusted_bots()

    with pytest.raises(ValueError, match=r'"rules.trusted_bots.bots.mine.domains" must be a list'):
        factory(rules={"trusted_bots": {"bots": {"mine": {"user_agents": ["x"]}}}}).trusted_bots()


def test_builds_the_reverse_dns_rule_on_the_resolver() -> None:
    resolver = FakeResolver({"192.0.2.1": "crawl.webcrawler.link"})
    given = settings(rules={"rdns": {"deny": ["webcrawler.link"]}})
    rule = StageFactory(services(resolver).context(given, layout_of(given))).rdns_rule()

    assert isinstance(rule, RdnsRule)
    verdict = rule.inspect(Visitor("192.0.2.1"))
    assert verdict is not None
    assert verdict.reason is Reason.RDNS_DENIED


def test_builds_the_filters_from_their_sections() -> None:
    made = factory(
        filters={
            "frequency": {"per_second": 1},
            "cookie": {"name": "seen", "value": "yes", "limit": 2},
            "referer": {"limit": 3},
            "multi_session": {"limit": 4},
            "session_limit": {"limit": 9},
        },
        ipv6_prefix=48,
    )

    assert isinstance(made.frequency_filter(), FrequencyFilter)
    assert isinstance(made.cookie_filter(), CookieFilter)
    assert isinstance(made.referer_filter(), RefererFilter)
    assert isinstance(made.multi_session_filter(), MultiSessionFilter)
    assert isinstance(made.session_limit_filter(), SessionLimitFilter)

    frequency = made.frequency_filter()
    assert frequency.inspect(Visitor("192.0.2.1")) is None
    assert frequency.inspect(Visitor("192.0.2.1")) is not None

    with pytest.raises(ValueError, match=r'"filters.cookie.name" must be a string'):
        factory(filters={"cookie": {"name": 5}}).cookie_filter()


def test_builds_the_honeypot_on_its_trap_file(tmp_path: Path) -> None:
    made = factory(honeypot={"file": str(tmp_path / "traps.json")})

    assert isinstance(made.honeypot_rule(True), HoneypotRule)
    assert isinstance(made.honeypot_rule(False), HoneypotRule)
    assert factory().honeypot_rule(False).inspect(Visitor("192.0.2.1")) is None
    assert (
        factory(honeypot={"file": " "}).honeypot_rule(False).inspect(Visitor("192.0.2.1")) is None
    )


def test_builds_the_user_agent_and_header_rules() -> None:
    made = factory(
        rules={
            "user_agent": {"deny": ["curl"]},
            "header": {"deny": {"X-A": "bad", "X-B": ["worse"]}, "require": ["Accept"]},
        }
    )

    assert made.user_agent_rule().inspect(Visitor("192.0.2.1", "curl/8")) is not None
    assert made.header_rule().inspect(Visitor("192.0.2.1", headers={"x-b": "worse"})) is not None

    with pytest.raises(ValueError, match=r'"rules.header.deny.X-A" must be a string or a list'):
        factory(rules={"header": {"deny": {"X-A": 5}}}).header_rule()


def test_refuses_probe_groups_that_do_not_fit() -> None:
    with pytest.raises(ValueError, match=r'must map group names .* "Bad" given'):
        factory(probes={"extra": {"Bad": ["/x"]}}).probe_groups()

    with pytest.raises(ValueError, match=r"probes.extra.mine must be a list of strings"):
        factory(probes={"extra": {"mine": [1]}}).probe_groups()

    assert factory(probes={"catalogue": {"mine": ["/x"]}}).probe_groups() == {"mine": ["/x"]}


def test_spares_the_crawlers_only_when_their_stage_runs_before_and_denies_impostors() -> None:
    on = settings()
    layout = layout_of(on)

    assert crawlers_checked_before(layout, BuiltinStages.HONEYPOT)
    assert not crawlers_checked_before(layout, "nothing")

    off = settings(rules={"trusted_bots": {"deny_impostors": False}})
    assert StageFactory(services().context(off, layout))._checked_crawlers(True) == []
    assert StageFactory(services().context(on, layout))._checked_crawlers(True) != []

    moved = layout.rearranged(
        ["honeypot", *[id for id in layout.ids() if id != "honeypot"]], ["rdns"]
    )
    assert not crawlers_checked_before(moved, BuiltinStages.HONEYPOT)
