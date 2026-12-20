"""A minimal PSR-14 style dispatcher for setups without a framework."""

from collections.abc import Callable, Mapping, Sequence
from typing import Any, TypeVar, final

from shieldon.contracts.event_dispatcher import StoppableEventInterface

E = TypeVar("E")

# A listener takes the event; what it returns is ignored. Any, because a
# listener annotated for one event class (IpBanned) must fit the map.
Listener = Callable[[Any], object]


@final
class EventDispatcher:
    """A minimal PSR-14 style dispatcher for setups without a framework.

    Give it the listeners per event class and pass it to Firewall and the
    actions. Give it several maps (the alerts' and your own) and it hears
    them all.

    A listener registered for a class, an ABC or a runtime-checkable
    Protocol hears its subclasses and implementations too (``isinstance``).
    The listeners of one class run in the order of the maps, and the classes
    in the order they first appear: with ``{A: [a1]}, {B: [b1]}, {A: [a2]}``,
    an event that is both an A and a B reaches a1, a2, then b1. What a
    listener raises reaches the caller, as PSR-14 says.
    """

    def __init__(self, *maps: Mapping[type, Sequence[Listener]]) -> None:
        listeners: dict[type, list[Listener]] = {}

        for listener_map in maps:
            for cls, callables in listener_map.items():
                listeners.setdefault(cls, []).extend(callables)

        self._listeners = listeners

    def dispatch(self, event: E) -> E:
        for cls, listeners in self._listeners.items():
            if not isinstance(event, cls):
                continue

            for listener in listeners:
                if isinstance(event, StoppableEventInterface) and event.is_propagation_stopped():
                    return event

                listener(event)

        return event
