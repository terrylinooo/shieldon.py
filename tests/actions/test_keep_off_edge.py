"""KeepOffEdgeTest.php: an administrator keeps addresses off the edge firewalls."""

from dataclasses import dataclass

import pytest
from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.actions.keep_off_edge import KeepOffEdge
from shieldon.actions.update_settings import UpdateSettings
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.in_memory_settings_repository import InMemorySettingsRepository


@dataclass
class Setup:
    store: InMemorySettingsRepository
    events: RecordingDispatcher
    keep: KeepOffEdge


@pytest.fixture
def s() -> Setup:
    store = InMemorySettingsRepository()
    events = RecordingDispatcher()
    keep = KeepOffEdge(
        UpdateSettings(
            store, SettingsSchema.defaults(), {"edge": {"never_block": ["192.0.2.10"]}}, events
        )
    )

    return Setup(store, events, keep)


def test_adds_addresses_to_never_block_keeping_the_list_in_force(s: Setup) -> None:
    listed = s.keep(["198.51.100.7", "2001:db8::/48"])

    assert listed == ["192.0.2.10", "198.51.100.7", "2001:db8::/48"]
    assert s.store.all() == {"edge.never_block": ["192.0.2.10", "198.51.100.7", "2001:db8::/48"]}
    assert s.events.events == [SettingsUpdated(("edge.never_block",), ())]


def test_stores_nothing_when_every_address_is_listed_already(s: Setup) -> None:
    listed = s.keep(["192.0.2.10/32", "::ffff:192.0.2.10"])

    assert listed == ["192.0.2.10"]
    assert s.store.all() == {}
    assert s.events.events == []


def test_adds_an_address_given_twice_once(s: Setup) -> None:
    assert s.keep(["198.51.100.7", "198.51.100.7/32"]) == ["192.0.2.10", "198.51.100.7"]


def test_refuses_what_is_not_an_address_storing_nothing(s: Setup) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 -- PHP checks the class alone
        s.keep(["198.51.100.7", "nope"])

    assert s.store.all() == {}


def test_refuses_to_work_over_a_malformed_list_in_force() -> None:
    keep = KeepOffEdge(
        UpdateSettings(
            InMemorySettingsRepository(),
            SettingsSchema.defaults(),
            {"edge": {"never_block": "nope"}},
        )
    )

    with pytest.raises(ValueError):  # noqa: PT011 -- PHP checks the class alone
        keep(["198.51.100.7"])


def test_starts_from_an_empty_list_when_none_is_set() -> None:
    keep = KeepOffEdge(UpdateSettings(InMemorySettingsRepository(), SettingsSchema.defaults()))

    assert keep(["198.51.100.7"]) == ["198.51.100.7"]
