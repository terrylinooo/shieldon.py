from collections import UserList
from collections.abc import Callable, Sized

from tests.fakes.recording_dispatcher import RecordingDispatcher

from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.dispatch.event_dispatcher import EventDispatcher


class Stoppable:
    def __init__(self) -> None:
        self.calls = 0

    def is_propagation_stopped(self) -> bool:
        return self.calls >= 1


def test_calls_the_listeners_of_the_events_class_and_its_parents_in_order() -> None:
    calls: list[str] = []
    event: UserList[int] = UserList()

    dispatcher = EventDispatcher(
        {
            UserList: [lambda e: calls.append("first"), lambda e: calls.append("second")],
            Sized: [lambda e: calls.append("interface")],
            Exception: [lambda e: calls.append("unrelated")],
        }
    )

    assert dispatcher.dispatch(event) is event
    assert calls == ["first", "second", "interface"]


def test_stops_when_a_stoppable_event_says_so() -> None:
    event = Stoppable()

    def listener(e: Stoppable) -> None:
        e.calls += 1

    EventDispatcher({Stoppable: [listener, listener]}).dispatch(event)

    assert event.calls == 1


def test_does_nothing_without_listeners() -> None:
    event = object()

    assert EventDispatcher().dispatch(event) is event


def test_runs_a_classs_listeners_in_map_order_and_the_classes_in_the_order_they_first_appear() -> (
    None
):
    calls: list[str] = []

    def listener(name: str) -> Callable[[object], None]:
        return lambda e: calls.append(name)

    EventDispatcher(
        {UserList: [listener("alerts")]},
        {Sized: [listener("count")]},
        {UserList: [listener("log")]},
    ).dispatch(UserList())

    assert calls == ["alerts", "log", "count"]


def test_both_dispatchers_meet_the_protocol() -> None:
    dispatchers: list[EventDispatcherInterface] = [EventDispatcher(), RecordingDispatcher()]
    recording = RecordingDispatcher()

    assert recording.dispatch("event") == "event"
    assert recording.events == ["event"]
    assert len(dispatchers) == 2
