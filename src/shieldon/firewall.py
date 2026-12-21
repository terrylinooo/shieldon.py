"""The entry point every platform calls once per request."""

from typing import ClassVar, Final, final

from shieldon import _php
from shieldon._version import version
from shieldon.clock.system_clock import SystemClock
from shieldon.contracts.clock import Clock
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.stage import Stage
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.rules.requested_bans import RequestedBans
from shieldon.rules.temporary_bans import TemporaryBans

_VERSION: Final = version()


@final
class Firewall:
    """The entry point every platform calls once per request.

    With TemporaryBans, a challenged visitor is also banned for a while, so
    the stored rule (RuleListRule) keeps challenging them on later requests,
    and the verdict returned says how long that ban lasts (``retry_after``).
    With RequestedBans, a visitor denied by a stage that asks for a ban (the
    honeypot) is banned as it asks, and ``retry_after`` says until when.

    Events, for a blocked visitor only: IpBanned when a temporary or a
    requested ban is stored, BanEscalated when RuleListRule made a ban
    permanent, then VisitorBlocked. A visitor let through costs no event and
    no clock read.
    """

    # The release of this package, as tagged and listed in CHANGELOG.md.
    VERSION: ClassVar[str] = _VERSION

    __slots__ = ("_clock", "_events", "_pipeline", "_requested_bans", "_temporary_bans")

    def __init__(
        self,
        pipeline: InspectionPipeline,
        events: EventDispatcherInterface | None = None,
        temporary_bans: TemporaryBans | None = None,
        clock: Clock | None = None,
        requested_bans: RequestedBans | None = None,
    ) -> None:
        """``clock`` defaults to the SystemClock."""
        self._pipeline = pipeline
        self._events = events
        self._temporary_bans = temporary_bans
        self._clock: Clock = SystemClock() if clock is None else clock
        self._requested_bans = requested_bans

    def inspect(self, visitor: Visitor) -> Verdict:
        return self._settle(visitor, self._pipeline.inspect(visitor))

    def inspect_with(self, stage: Stage, visitor: Visitor, previous: Verdict) -> Verdict:
        """A second look by one stage at a visitor the pipeline already let through.

        When something the stage could not know then has come to light (the
        scanner probes: the route that was to serve the path answered 404).
        Only ``stage`` runs, so no other stage counts the request twice; a
        verdict it returns is stored, announced and dispatched as
        ``inspect()`` does. ``previous`` is the verdict ``inspect()`` gave
        the visitor: unless it is undecided (every stage passed), a stage
        decided, an allow too (an allow list, a trusted crawler, a stage of
        the app letting its monitoring in), and it is returned as it is,
        ``stage`` never run.
        """
        if not previous.undecided:
            return previous

        verdict = stage.inspect(visitor)

        return self._settle(visitor, Verdict.undecided_allow() if verdict is None else verdict)

    def _settle(self, visitor: Visitor, verdict: Verdict) -> Verdict:
        if verdict.is_allowed():
            return verdict

        if self._temporary_bans is not None:
            ban = self._temporary_bans.ban(visitor, verdict)

            if ban is not None:
                verdict = self._temporary_bans.announce(verdict, ban)
                self._dispatch(IpBanned(ban, manual=False))

        if self._requested_bans is not None:
            requested = self._requested_bans.ban(visitor, verdict)

            if requested is not None:
                verdict = self._requested_bans.announce(verdict, requested)
                self._dispatch(IpBanned(requested, manual=False))

        if self._events is not None:
            now = self._clock.now()
            attempts = verdict.context.get(RuleListRule.ESCALATED)

            if _php.is_int(attempts) and verdict.reason is not None:
                self._events.dispatch(BanEscalated(visitor, verdict.reason, attempts, now))

            self._events.dispatch(VisitorBlocked(visitor, verdict, now))

        return verdict

    def _dispatch(self, event: object) -> None:
        if self._events is not None:
            self._events.dispatch(event)
