"""Turns the firewall's bans into alerts, for setups without a framework."""

from collections.abc import Callable, Iterable
from typing import Final, Self, final

from shieldon import _php
from shieldon.alerts.alert import Alert
from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.alert_log import AlertLog, Report
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.alerts.suppressed import Suppressed
from shieldon.alerts.throttle_decision import ThrottleDecision
from shieldon.contracts.alert_writer import AlertWriter
from shieldon.dispatch.event_dispatcher import Listener
from shieldon.enums.alert_kind import AlertKind
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned

# Permanent bans only by default, as in 2.x.
_DEFAULT_KINDS: Final[tuple[AlertKind, ...]] = (AlertKind.BAN_ESCALATED,)

# The kinds, or a function that gives the event names in force on each ban.
type Kinds = Iterable[AlertKind | str] | Callable[[], Iterable[str]]


@final
class SendBanAlerts:
    """An event listener that turns the firewall's bans into alerts.

    It handles ``IpBanned`` and ``BanEscalated``. Register it with
    ``EventDispatcher(alerts.listeners())``. It runs inside the request that
    caused the ban and never raises into it: a channel, the throttle's store
    or the writer that fails is passed to ``report``, or logged to the
    ``shieldon.alerts`` logger without it, and a ``report`` that raises is
    logged as well.

    With an ``AlertThrottle``, one alert of each kind is sent per window and
    the rest are summed up once the window is over (see ``AlertThrottle``).
    A ban then sends at most two messages per channel, the summary of
    earlier windows and its own alert, so the request waits at worst about
    2 x channels x the HTTP client's timeout. When the throttle's store
    fails, nothing is sent (the failure is reported): without the count, a
    flood of bans would flood the channels. Call ``flush()`` from a
    scheduled job, at least once per window, so the summary of a window
    also goes out when no ban follows it.

    Nothing is retried. The throttle counts an alert before it is sent, so
    when the first alert of a window fails, the window's summary still says
    "N more", and a summary that fails is not sent again; the failure is
    reported, and the firewall's logs list every ban.

    With no channels, it does nothing, and touches no store.
    """

    __slots__ = ("_channels", "_kinds", "_read", "_report", "_throttle", "_writer")

    def __init__(
        self,
        channels: AlertChannels,
        throttle: AlertThrottle | None,
        writer: AlertWriter,
        kinds: Kinds,
        report: Report | None,
    ) -> None:
        """Prefer ``throttled()`` or ``unthrottled()``, which say whether a flood is held back.

        Raise InvalidAlertSetting when a kind is neither an ``AlertKind`` nor
        one's value, and TypeError when ``kinds`` is one string. A function
        for ``kinds`` is called on each ban and ``flush()``: the event names
        it gives that are no kind of ban ("approval_requested", the
        panel's) are skipped.
        """
        self._read: Callable[[], Iterable[str]] | None = None

        if callable(kinds):
            self._read = kinds
            kinds = ()

        if isinstance(kinds, str):
            msg = "The alert kinds must be a list of kinds, not one string."
            raise TypeError(msg)

        known: dict[AlertKind, None] = {}

        for kind in kinds:
            case = kind if isinstance(kind, AlertKind) else _php.try_from(AlertKind, kind)

            if case is None:
                values = ", ".join(case.value for case in AlertKind)
                named = f'"{kind}"' if isinstance(kind, str) else _php.debug_type(kind)
                msg = f"Unknown alert kind {named}; use an AlertKind or one of {values}."
                raise InvalidAlertSetting(msg, "kinds")

            known[case] = None

        self._channels = channels
        self._throttle = throttle
        self._writer = writer
        self._kinds = tuple(known)
        self._report = report

    @classmethod
    def throttled(
        cls,
        channels: AlertChannels,
        throttle: AlertThrottle,
        writer: AlertWriter | None = None,
        kinds: Kinds = _DEFAULT_KINDS,
        report: Report | None = None,
    ) -> Self:
        """Alerts held back by ``throttle``: one per kind and window, then a summary.

        - ``writer``: ``AlertComposer()`` by default.
        - ``kinds``: the kinds to alert about, as ``AlertKind`` members or
          their values ("ban_escalated", "temporary_ban", "manual_ban",
          "honeypot_ban", "probe_ban", "stage_ban"); permanent bans only by
          default, as in 2.x; or a function that gives the names in force
          (``Setup.ban_alerts()`` reads ``notifications.events``).
        - ``report``: receives each failure and the name of the channel, or
          "@throttle", "@writer" or "@settings" (the ``kinds`` function).

        Raise InvalidAlertSetting when a kind is unknown, so a typo never
        silences the alerts.
        """
        return cls(channels, throttle, AlertComposer() if writer is None else writer, kinds, report)

    @classmethod
    def unthrottled(
        cls,
        channels: AlertChannels,
        writer: AlertWriter | None = None,
        kinds: Kinds = _DEFAULT_KINDS,
        report: Report | None = None,
    ) -> Self:
        """An alert for every ban, for kinds a flood cannot cause, such as ``MANUAL_BAN`` alone.

        Without a throttle, every ban sends its alert while the request
        waits. The arguments are those of ``throttled()``.
        """
        return cls(channels, None, AlertComposer() if writer is None else writer, kinds, report)

    def __call__(self, event: object) -> None:
        if self._channels.is_empty() or not isinstance(event, IpBanned | BanEscalated):
            return

        kind = AlertKind.from_event(event)

        try:
            kinds = self._in_force()
        except Exception as e:
            # The settings could not be read: nothing is sent, the failure is reported.
            self._report_failure(e, "@settings")
            return

        if kind not in kinds:
            return

        try:
            decision = (
                ThrottleDecision(True) if self._throttle is None else self._throttle.hit(kind)
            )
        except Exception as e:
            # Without the throttle's count, sending could flood the channels.
            self._report_failure(e, "@throttle")
            return

        summary = decision.summary

        if summary is not None:
            self._deliver(lambda: self._writer.summary(summary))

        if decision.send:
            self._deliver(lambda: self._writer.for_ban(event))

    def flush(self) -> None:
        """Send the summaries of past windows that are still due, one per kind.

        Call it from a scheduled job built like the requests' listener: the
        same ``CounterStore``, and an ``AlertThrottle`` with the same window
        and scope, with the same kinds (share one bootstrap module). The
        counts are keyed by scope and window, so a job built otherwise finds
        nothing, and the summaries are dropped unreported once their
        lookback is over.
        """
        if self._channels.is_empty():
            return

        try:
            kinds = self._in_force()
        except Exception as e:
            self._report_failure(e, "@settings")
            return

        try:
            due = [] if self._throttle is None else self._throttle.due(kinds)
        except Exception as e:
            self._report_failure(e, "@throttle")
            return

        for summary in due:
            self._deliver(_summary_of(self._writer, summary))

    def listeners(self) -> dict[type, list[Listener]]:
        """This listener for the events it handles, for ``EventDispatcher``."""
        return {IpBanned: [self], BanEscalated: [self]}

    def _in_force(self) -> tuple[AlertKind, ...]:
        """The kinds alerted about now: those given, or those the function gives."""
        if self._read is None:
            return self._kinds

        names = self._read()
        found = (_php.try_from(AlertKind, name) for name in names if isinstance(name, str))

        return tuple(dict.fromkeys(kind for kind in found if kind is not None))

    def _deliver(self, write: Callable[[], Alert]) -> None:
        try:
            alert = write()
        except Exception as e:
            self._report_failure(e, "@writer")
            return

        for channel, failure in self._channels.send(alert).items():
            if failure is not None:
                self._report_failure(failure, channel)

    def _report_failure(self, e: Exception, source: str) -> None:
        AlertLog.report(self._report, e, source, f"send an alert through {source}")


def _summary_of(writer: AlertWriter, summary: Suppressed) -> Callable[[], Alert]:
    return lambda: writer.summary(summary)
