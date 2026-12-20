"""DeferredAlertsTest.php."""

from tests.fakes.recording_sender import RecordingSender

from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.deferred_alerts import DeferredAlerts
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.clock.timestamp import Timestamp
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.enums.alert_kind import AlertKind
from shieldon.enums.reason import Reason
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned
from shieldon.inspection.visitor import Visitor
from shieldon.rules.rule import Rule


def test_sends_nothing_until_send_then_each_held_ban_once_in_order() -> None:
    sender = RecordingSender()
    deferred = DeferredAlerts(
        SendBanAlerts.unthrottled(
            AlertChannels({"test": sender}),
            kinds=[AlertKind.BAN_ESCALATED, AlertKind.MANUAL_BAN],
        )
    )
    events = EventDispatcher(deferred.listeners())

    events.dispatch(
        BanEscalated(Visitor("192.0.2.1"), Reason.SECONDLY_LIMIT, 10, Timestamp.at(1_700_000_000))
    )
    events.dispatch(
        IpBanned(
            Rule.deny("192.0.2.9", Reason.MANUAL_BAN, Timestamp.at(1_700_000_000)), manual=True
        )
    )

    assert sender.alerts == []

    deferred.send()
    deferred.send()

    assert sender.subjects() == [
        "Shieldon: 192.0.2.1 is now banned for good",
        "Shieldon: 192.0.2.9 was banned by an administrator",
    ]


def test_lists_itself_for_the_events_send_ban_alerts_handles() -> None:
    deferred = DeferredAlerts(SendBanAlerts.unthrottled(AlertChannels({})))

    assert deferred.listeners() == {IpBanned: [deferred], BanEscalated: [deferred]}
