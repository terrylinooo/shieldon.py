"""The pipeline the firewall runs, rebuilt only when the stored state changes."""

import threading
import time

import pytest
from tests.fakes.fake_resolver import FakeResolver

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.reason import Reason
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_catalog import PipelineCatalog, describe
from shieldon.pipeline.running_pipeline import RunningPipeline
from shieldon.pipeline.stage_context import StageContext, StageServices
from shieldon.settings.default_settings import DEFAULT_SETTINGS
from shieldon.settings.settings_loader import SettingsLoader
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository

CLOCK = FrozenClock(1_700_000_000)


class Slow:
    """An app's stage whose factory waits until it is let go, to build two versions at once."""

    def inspect(self, visitor: Visitor) -> Verdict | None:
        return None


def pipeline(
    stages: list[object], factories: dict[str, object] | None = None
) -> tuple[RunningPipeline, InMemorySettingsRepository]:
    store = InMemorySettingsRepository()
    services = StageServices(
        rules=InMemoryRuleRepository(CLOCK),
        counters=InMemoryCounterStore(CLOCK),
        clock=CLOCK,
        resolver=FakeResolver(),
    )
    catalog = PipelineCatalog(stages, InMemoryComponentRepository(), factories)  # type: ignore[arg-type]

    return RunningPipeline(catalog, SettingsLoader(DEFAULT_SETTINGS, store), services), store


def test_keeps_the_settings_and_the_stages_while_nothing_stored_changes() -> None:
    running, store = pipeline(["ip", "frequency"])
    first = running.current()

    assert running.current() is first
    assert running.services.clock is CLOCK
    assert not running.bypassed

    store.put({"filters.frequency.per_minute": 2})
    second = running.current()

    assert second is not first
    assert second.version != first.version
    assert second.settings.integer("filters.frequency.per_minute", 0) == 2
    assert running.layout().ids() == second.layout.ids()


def test_resets_the_counts_of_the_stages_in_force() -> None:
    running, store = pipeline(["frequency"])
    store.put({"filters.frequency.per_second": 1})
    visitor = Visitor("192.0.2.1")

    assert running.inspect(visitor).is_allowed()
    assert running.inspect(visitor).reason is Reason.SECONDLY_LIMIT

    running.reset(visitor)
    assert running.inspect(visitor).is_allowed()
    assert running.current().stages() == ["frequency"]
    assert FrequencyFilter.describe().id in running.current().stages()


def test_raises_when_a_stored_setting_does_not_fit() -> None:
    running, store = pipeline(["ip"])
    store.put({"filters.frequency.per_minute": "many"})

    with pytest.raises(ValueError, match=r"filters.frequency.per_minute"):
        running.inspect(Visitor("192.0.2.1"))


def test_builds_one_version_once_when_threads_ask_for_it_together() -> None:
    entered = threading.Event()
    release = threading.Event()
    built: list[StageContext] = []

    def slow(context: StageContext) -> Slow:
        built.append(context)
        entered.set()
        release.wait(5)
        return Slow()

    running, _ = pipeline(["ip", Slow], {describe(Slow).id: slow})
    answers: list[object] = []
    first = threading.Thread(target=lambda: answers.append(running.current()))
    first.start()
    assert entered.wait(5)
    # A second thread finds the version being built, waits for it, and takes it.
    second = threading.Thread(target=lambda: answers.append(running.current()))
    second.start()
    time.sleep(0.2)
    release.set()
    first.join(5)
    second.join(5)

    assert len(built) == 1
    assert len(answers) == 2
    assert answers[0] is answers[1]
