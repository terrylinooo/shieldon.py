"""An administrator starts the filter counts of an IP address over."""

from typing import final

from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.events.counters_reset import CountersReset
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.visitor import Visitor


@final
class ResetCounters:
    """An administrator starts the filter counts of an IP address over, as a solved challenge does.

    Every Resettable stage forgets what it counted for the address's client
    (the address, or its IPv6 network) in its current windows. Stored rules
    are not touched; UnbanIp lifts a ban.
    """

    __slots__ = ("_events", "_pipeline")

    def __init__(
        self, pipeline: InspectionPipeline, events: EventDispatcherInterface | None = None
    ) -> None:
        self._pipeline = pipeline
        self._events = events

    def __call__(self, ip: str) -> None:
        """Raise ValueError when the IP is not valid."""
        visitor = Visitor(ip)

        self._pipeline.reset(visitor)

        if self._events is not None:
            self._events.dispatch(CountersReset(visitor.ip))
