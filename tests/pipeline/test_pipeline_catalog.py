"""The one catalogue of stages the firewall and the panel read (PHP: PipelineCatalog)."""

from typing import Any

import pytest
from tests.fakes.fake_resolver import FakeResolver

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.components.component import Component
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.reason import Reason
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_catalog import DEFAULT_STAGES, PipelineCatalog, describe
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.stage_context import StageContext, StageServices
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

CLOCK = FrozenClock(1_700_000_000)


class Geo:
    """An app's stage, built with no argument."""

    def __init__(self, reason: Reason = Reason.CUSTOM_RULE) -> None:
        self.reason = reason

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription.for_class("geo")

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return Verdict.deny(self.reason, "geo")


class OtherIp:
    """An app's stage that claims the IP rule's id."""

    @classmethod
    def describe(cls) -> StageDescription:
        return IpRule.describe()

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return None


class BadId:
    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription.for_class("Not.An:Id")

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return None


def settings(**stored: object) -> Settings:
    return Settings.resolve({}, stored, SettingsSchema.defaults())


def catalog(stages: Any = DEFAULT_STAGES, **options: Any) -> PipelineCatalog:
    return PipelineCatalog(
        stages, options.pop("components", InMemoryComponentRepository()), **options
    )


def context(of: PipelineCatalog, values: Settings | None = None) -> StageContext:
    given = values if values is not None else settings()
    services = StageServices(
        rules=InMemoryRuleRepository(CLOCK),
        counters=InMemoryCounterStore(CLOCK),
        clock=CLOCK,
        resolver=FakeResolver(),
    )

    return services.context(given, of.layout(given))


def entry(of: PipelineCatalog, id: str) -> PipelineEntry:
    found = of.layout(settings()).find(id)
    assert found is not None

    return found


def test_takes_stages_by_id_class_or_instance_in_their_order() -> None:
    mine = Geo(Reason.MANUAL_BAN)
    made = catalog(["ip", Geo, FrequencyFilter, mine])

    assert made.classes() == [IpRule, Geo, FrequencyFilter]
    layout = made.layout(settings())
    assert [e.id() for e in layout.enabled()] == ["ip", "geo", "frequency"]
    assert entry(made, "geo").source is StageSource.APP
    # The instance given is the stage, built already.
    assert made.build(entry(made, "geo"), context(made)) is mine


def test_builds_shieldon_s_own_stages_from_the_settings_and_an_app_s_class_with_no_argument() -> (
    None
):
    made = catalog(["ip", Geo])
    ip = made.build(entry(made, "ip"), context(made, settings(**{"rules.ip.deny": ["192.0.2.1"]})))

    assert isinstance(ip, IpRule)
    assert ip.inspect(Visitor("192.0.2.1")) is not None
    built = made.build(entry(made, "geo"), context(made))
    assert isinstance(built, Geo)
    assert built.reason is Reason.CUSTOM_RULE


def test_builds_a_stage_with_its_factory_or_the_stage_given_under_its_id() -> None:
    seen: list[StageContext] = []

    def geo(context: StageContext) -> Geo:
        seen.append(context)
        return Geo(Reason.HONEYPOT)

    fixed = IpRule(deny=["192.0.2.9"])
    made = catalog(["ip", Geo], factories={"geo": geo, "ip": fixed, "rdns": geo})
    built = made.build(entry(made, "geo"), context(made))

    assert isinstance(built, Geo)
    assert built.reason is Reason.HONEYPOT
    assert len(seen) == 1
    assert made.build(entry(made, "ip"), context(made)) is fixed
    # rdns is offered switched off; its factory runs only when it is built.
    assert not made.layout(settings()).is_enabled("rdns")


def test_builds_a_component_switched_on_as_a_component_stage() -> None:
    components = InMemoryComponentRepository()
    component = components.add(
        Component.from_dict(
            {
                "name": "Admin",
                "match": "any",
                "action": "deny",
                "conditions": [{"field": "path", "operator": "prefix", "value": "/admin"}],
            }
        )
    )
    made = catalog(["ip"], components=components)
    on = settings(**{"pipeline.enabled": [component.stage_id()]})

    assert made.components_on(on) == [component.id]
    assert [c.id for c in made.switched_on(on)] == [component.id]
    assert made.switched_on(settings()) == []
    assert made.running(on).is_enabled(component.stage_id())
    assert isinstance(made.build(entry(made, component.stage_id()), context(made)), ComponentStage)


def test_refuses_stages_that_do_not_fit() -> None:
    with pytest.raises(TypeError, match="not one string"):
        catalog("ip")

    with pytest.raises(ValueError, match=r'"geo" is not one of Shieldon\'s own stages \(cookie,'):
        catalog(["geo"])

    with pytest.raises(ValueError, match="int is not a stage, a stage class or the id of one"):
        catalog([5])

    with pytest.raises(ValueError, match="str is not a stage: it has no inspect"):
        catalog([str])

    with pytest.raises(ValueError, match='OtherIp and IpRule both describe themselves as "ip"'):
        catalog([OtherIp])

    with pytest.raises(ValueError, match=r'BadId.describe\(\) gives the id "Not.An:Id"'):
        catalog([BadId])

    with pytest.raises(ValueError, match='factories: "nothing" is not the id of a stage'):
        catalog(factories={"nothing": lambda context: Geo()})

    with pytest.raises(ValueError, match='factories: "ip" must be a function'):
        catalog(factories={"ip": 5})

    # A class listed twice runs once.
    assert catalog([IpRule, IpRule]).classes() == [IpRule]


def test_refuses_what_a_factory_builds_that_is_no_stage_and_an_entry_of_nothing() -> None:
    made = catalog(["ip"], factories={"ip": lambda context: object()})

    with pytest.raises(TypeError, match='The stage "ip" was built as object'):
        made.build(entry(made, "ip"), context(made))

    nothing = PipelineEntry(StageDescription.for_class("nothing"), StageSource.APP, True)
    with pytest.raises(ValueError, match="neither a component nor a stage class"):
        made.build(nothing, context(made))


def test_describes_a_class_without_a_description_by_its_name() -> None:
    class Plain:
        def inspect(self, visitor: Visitor) -> Verdict | None:
            return None

    assert describe(Plain).id.endswith("Plain")
    assert catalog([Plain]).stage_of("rules.ip.allow") == "ip"
