"""Holds the ban events of a request and sends their alerts later."""

import threading
from typing import final

from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.dispatch.event_dispatcher import Listener
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned


@final
class DeferredAlerts:
    """Holds the ban events of a request and sends their alerts when ``send()`` is called.

    So the visitor does not wait for the channels. Register its listeners
    instead of ``SendBanAlerts``', and call ``send()`` once the response is
    out: after the WSGI response iterable is closed, or from a background
    task of your ASGI server::

        deferred = DeferredAlerts(alerts)
        events = EventDispatcher(deferred.listeners())
        ...  # handle the request, send the response
        deferred.send()

    Build one per request: the events are kept in this object only, so
    ``send()`` before it is dropped, or they are lost. The worker (or
    thread) stays busy until the alerts are sent, so the HTTP client's
    timeout still matters. Like ``SendBanAlerts``, it never raises.
    """

    __slots__ = ("_alerts", "_lock", "_pending")

    def __init__(self, alerts: SendBanAlerts) -> None:
        self._alerts = alerts
        self._pending: list[object] = []
        self._lock = threading.Lock()

    def __call__(self, event: object) -> None:
        """Keep ``event`` for ``send()``."""
        with self._lock:
            self._pending.append(event)

    def send(self) -> None:
        """Send the alerts of the events kept so far, in the order they came, and forget them.

        A second call sends nothing twice.
        """
        with self._lock:
            pending, self._pending = self._pending, []

        for event in pending:
            self._alerts(event)

    def listeners(self) -> dict[type, list[Listener]]:
        """This holder for the events ``SendBanAlerts`` handles, for ``EventDispatcher``."""
        return {IpBanned: [self], BanEscalated: [self]}
