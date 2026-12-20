"""The events are frozen values; their PHP tests come with the actions that dispatch them."""

import dataclasses
from datetime import UTC, datetime

import pytest

from shieldon.edge.edge_sync_result import EdgeSyncResult
from shieldon.enums.reason import Reason
from shieldon.events.allow_revoked import AllowRevoked
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.captcha_passed import CaptchaPassed
from shieldon.events.counters_reset import CountersReset
from shieldon.events.edge_synced import EdgeSynced
from shieldon.events.expired_pruned import ExpiredPruned
from shieldon.events.ip_allowed import IpAllowed
from shieldon.events.ip_banned import IpBanned
from shieldon.events.ip_unbanned import IpUnbanned
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.inspection.visitor import Visitor
from shieldon.rules.rule import Rule

NOW = datetime(2026, 12, 1, tzinfo=UTC)
RULE = Rule.allow("192.0.2.1", NOW)
VISITOR = Visitor("192.0.2.1")

EVENTS = [
    AllowRevoked(RULE),
    BanEscalated(VISITOR, Reason.DAILY_LIMIT, 10, NOW),
    CaptchaPassed(VISITOR, ban_lifted=True),
    CountersReset("192.0.2.1"),
    EdgeSynced({"main": EdgeSyncResult("main", "Fake", False)}, dry_run=False),
    ExpiredPruned(rules=3, logs=4),
    IpAllowed(RULE),
    IpBanned(RULE, manual=True),
    IpUnbanned(RULE),
    SettingsUpdated(stored=("a",), forgotten=()),
]


@pytest.mark.parametrize("event", EVENTS, ids=lambda e: type(e).__name__)
def test_events_are_frozen_values(event: object) -> None:
    assert dataclasses.is_dataclass(event)
    first = dataclasses.fields(event)[0].name

    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(event, first, None)

    assert event == dataclasses.replace(event)  # type: ignore[type-var]


def test_edge_synced_keeps_a_read_only_copy_of_the_results() -> None:
    results = {"main": EdgeSyncResult("main", "Fake", False)}
    event = EdgeSynced(results, dry_run=True)
    results["other"] = EdgeSyncResult("other", "Fake", False, error="down")

    assert list(event.results) == ["main"]
    assert event.succeeded()
    assert not EdgeSynced(results, dry_run=False).succeeded()

    with pytest.raises(TypeError):
        event.results["x"] = results["main"]  # type: ignore[index]

    with pytest.raises(TypeError):
        hash(event)
