"""PSR-14's dispatcher and stoppable event, as Protocols."""

from typing import Protocol, TypeVar, runtime_checkable

E = TypeVar("E")


class EventDispatcherInterface(Protocol):
    """Hands an event to its listeners (PSR-14's EventDispatcherInterface).

    ``dispatch()`` returns the event it was given. The bundled implementation
    is ``shieldon.dispatch.event_dispatcher.EventDispatcher``; any object with
    this method, a framework's bus wrapped in one line, will do.
    """

    def dispatch(self, event: E) -> E: ...


@runtime_checkable
class StoppableEventInterface(Protocol):
    """An event whose propagation a listener can stop (PSR-14's StoppableEventInterface)."""

    def is_propagation_stopped(self) -> bool: ...
