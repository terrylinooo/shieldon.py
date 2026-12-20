"""The contracts are Protocols, and the fakes and implementations of this stage meet them."""

import sqlite3
from collections.abc import Sequence
from typing import Protocol

import pytest
from tests.fakes.array_cache import ArrayCache
from tests.fakes.fake_resolver import FakeResolver
from tests.fakes.recording_dispatcher import RecordingDispatcher
from tests.fakes.scripted_connection import ScriptedConnection

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.system_clock import SystemClock
from shieldon.contracts.app_routes import AppRoutes
from shieldon.contracts.cache import Cache
from shieldon.contracts.clock import Clock
from shieldon.contracts.component_repository import ComponentRepository
from shieldon.contracts.counter_store import CounterStore
from shieldon.contracts.edge_blocklist import EdgeBlocklist
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.event_dispatcher import EventDispatcherInterface, StoppableEventInterface
from shieldon.contracts.form_poster import FormPoster
from shieldon.contracts.hostname_resolver import HostnameResolver
from shieldon.contracts.log_repository import LogRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.contracts.settings_repository import SettingsRepository
from shieldon.contracts.sql_connection import SqlConnection, SqlCursor
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.dns.cached_resolver import CachedResolver
from shieldon.dns.system_resolver import SystemResolver
from shieldon.storage.cache.cache_counter_store import CacheCounterStore
from shieldon.storage.in_memory_counter_store import InMemoryCounterStore
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository
from shieldon.storage.sql.sql_log_repository import SqlLogRepository
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

CONTRACTS: list[type] = [
    AppRoutes,
    Cache,
    Clock,
    ComponentRepository,
    CounterStore,
    EdgeBlocklist,
    EdgeStateRepository,
    EventDispatcherInterface,
    StoppableEventInterface,
    FormPoster,
    HostnameResolver,
    LogRepository,
    RuleRepository,
    SettingsRepository,
    SqlConnection,
    SqlCursor,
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


def test_the_stores_meet_their_contracts() -> None:
    # mypy checks these assignments; at run time they only have to build.
    scripted = ScriptedConnection()
    native = sqlite3.connect(":memory:")
    connections: list[SqlConnection] = [native, scripted]
    cursors: list[SqlCursor] = [native.cursor(), scripted.cursor()]
    db = Database(native)
    counters: list[CounterStore] = [
        InMemoryCounterStore(),
        CacheCounterStore(ArrayCache()),
        SqlCounterStore(db),
    ]
    rules: list[RuleRepository] = [InMemoryRuleRepository(), SqlRuleRepository(db)]
    logs: list[LogRepository] = [InMemoryLogRepository(), SqlLogRepository(db)]
    settings: list[SettingsRepository] = [InMemorySettingsRepository(), SqlSettingsRepository(db)]
    edge_states: list[EdgeStateRepository] = [
        InMemoryEdgeStateRepository(),
        SqlEdgeStateRepository(db),
    ]
    native.close()

    built: list[Sequence[object]] = [
        connections,
        cursors,
        counters,
        rules,
        logs,
        settings,
        edge_states,
    ]
    assert [len(kind) for kind in built] == [2, 2, 3, 2, 2, 2, 2]
