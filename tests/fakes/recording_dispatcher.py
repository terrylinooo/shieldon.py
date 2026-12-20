"""Keeps every dispatched event."""

from typing import TypeVar, final

E = TypeVar("E")


@final
class RecordingDispatcher:
    """An ``EventDispatcherInterface`` that keeps every dispatched event."""

    def __init__(self) -> None:
        self.events: list[object] = []

    def dispatch(self, event: E) -> E:
        self.events.append(event)
        return event
