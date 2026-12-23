"""InMemoryStoresTest.php: the rule, log, settings, edge state, component contracts, in memory."""

import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from tests.contracts.component_repository_contract import ComponentRepositoryContract, sample
from tests.contracts.edge_state_repository_contract import EdgeStateRepositoryContract
from tests.contracts.log_repository_contract import LogRepositoryContract
from tests.contracts.rule_repository_contract import RuleRepositoryContract
from tests.contracts.settings_repository_contract import SettingsRepositoryContract

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_component_repository import InMemoryComponentRepository
from shieldon.storage.in_memory_edge_state_repository import InMemoryEdgeStateRepository
from shieldon.storage.in_memory_log_repository import InMemoryLogRepository
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository


def at(offset: int = 0) -> datetime:
    return Timestamp.at(1_700_000_000 + offset)


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_700_000_000)


@pytest.fixture
def rules(clock: FrozenClock) -> InMemoryRuleRepository:
    return InMemoryRuleRepository(clock)


@pytest.fixture
def logs() -> InMemoryLogRepository:
    return InMemoryLogRepository()


@pytest.fixture
def settings() -> InMemorySettingsRepository:
    return InMemorySettingsRepository()


@pytest.fixture
def edge_state() -> InMemoryEdgeStateRepository:
    return InMemoryEdgeStateRepository()


class TestRules(RuleRepositoryContract):
    pass


class TestLogs(LogRepositoryContract):
    pass


class TestSettings(SettingsRepositoryContract):
    pass


class TestEdgeState(EdgeStateRepositoryContract):
    pass


class TestComponents(ComponentRepositoryContract):
    @pytest.fixture
    def components(self) -> InMemoryComponentRepository:
        return InMemoryComponentRepository()

    @pytest.fixture
    def broken(self, components: InMemoryComponentRepository) -> Callable[[int], None]:
        return lambda id: components.put(id, {"name": "Broken", "match": "any", "action": "x"})


def test_numbers_a_component_after_the_highest_row_put() -> None:
    components = InMemoryComponentRepository()
    components.put(5, {"name": "Broken"})

    assert components.add(sample()).id == 6


# Python only: the in-memory stores are shared by the threads of a process.


def test_the_rule_repository_reads_the_system_clock_by_default() -> None:
    rules = InMemoryRuleRepository()
    rules.save(Rule.deny("192.0.2.1", Reason.MANUAL_BAN, at()))

    assert rules.find("192.0.2.1") is not None


def test_the_rule_repository_counts_every_attempt_made_by_threads_that_share_it(
    rules: InMemoryRuleRepository,
) -> None:
    threads, rounds = 8, 2000
    rules.save(Rule.temporary_deny("192.0.2.1", Reason.MINUTELY_LIMIT, at(), at(3600)))
    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)

    def work() -> None:
        for _ in range(rounds):
            rules.record_attempt("192.0.2.1", 5, 1800)

    try:
        with ThreadPoolExecutor(threads) as pool:
            for future in [pool.submit(work) for _ in range(threads)]:
                future.result()
    finally:
        sys.setswitchinterval(interval)

    found = rules.find("192.0.2.1")
    assert found is not None
    assert found.attempts == threads * rounds


def test_the_log_repository_numbers_every_entry_appended_by_threads_that_share_it(
    logs: InMemoryLogRepository,
) -> None:
    threads, rounds = 8, 250

    def work() -> None:
        for _ in range(rounds):
            logs.append(LogEntry("192.0.2.1", Action.DENY, Reason.IP_DENIED, at()))

    with ThreadPoolExecutor(threads) as pool:
        for future in [pool.submit(work) for _ in range(threads)]:
            future.result()

    ids = {entry.id for entry in logs.query(LogQuery(limit=1000))} | {
        entry.id for entry in logs.query(LogQuery(limit=1000, offset=1000))
    }

    assert logs.count(LogQuery()) == threads * rounds
    assert ids == set(range(1, threads * rounds + 1))
