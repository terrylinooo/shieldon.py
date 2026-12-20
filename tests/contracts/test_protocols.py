"""The contracts are Protocols, and the fakes and implementations of this stage meet them."""

from typing import Protocol

import pytest
from tests.fakes.array_cache import ArrayCache
from tests.fakes.fake_resolver import FakeResolver
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.system_clock import SystemClock
from shieldon.contracts.app_routes import AppRoutes
from shieldon.contracts.cache import Cache
from shieldon.contracts.clock import Clock
from shieldon.contracts.component_repository import ComponentRepository
from shieldon.contracts.counter_store import CounterStore
from shieldon.contracts.event_dispatcher import EventDispatcherInterface, StoppableEventInterface
from shieldon.contracts.form_poster import FormPoster
from shieldon.contracts.hostname_resolver import HostnameResolver
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.contracts.settings_repository import SettingsRepository
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.dns.cached_resolver import CachedResolver
from shieldon.dns.system_resolver import SystemResolver

CONTRACTS: list[type] = [
    AppRoutes,
    Cache,
    Clock,
    ComponentRepository,
    CounterStore,
    EventDispatcherInterface,
    StoppableEventInterface,
    FormPoster,
    HostnameResolver,
    RuleRepository,
    SettingsRepository,
]


@pytest.mark.parametrize("contract", CONTRACTS, ids=lambda c: c.__name__)
def test_contracts_are_protocols(contract: type) -> None:
    assert Protocol in contract.__bases__


def test_the_implementations_meet_their_contracts() -> None:
    # mypy checks these assignments; at run time they only have to build.
    clocks: list[Clock] = [FrozenClock(), SystemClock()]
    caches: list[Cache] = [ArrayCache()]
    resolvers: list[HostnameResolver] = [
        FakeResolver(),
        SystemResolver(),
        CachedResolver(FakeResolver(), ArrayCache()),
    ]
    dispatchers: list[EventDispatcherInterface] = [EventDispatcher(), RecordingDispatcher()]

    assert len(clocks) + len(caches) + len(resolvers) + len(dispatchers) == 8
