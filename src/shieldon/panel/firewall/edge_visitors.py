"""The VisitorFactory for a site behind an edge network, following the ranges the panel edits."""

import threading
from collections.abc import Iterable
from typing import final

from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.proxy_ranges import ProxyRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.panel.firewall.edge_ranges_source import EdgeRangesSource


@final
class EdgeVisitors:
    """The VisitorFactory for a site behind ``edge``, built from the ranges in force.

    A function the middleware calls on each request (``VisitorSource``,
    what ``Setup.visitors()`` gives): it reads the edge's ranges from the
    same ``EdgeRangesSource`` the Edge firewalls page edits, and builds a
    new ``VisitorFactory.for_edge()`` only when they changed. So an edit,
    a refresh or a reset made on the panel decides the client's address
    from the next request, without a restart (on every server, with
    ``SqlEdgeRanges``, within its minute). The panel reads the same object
    for the client IP of its own requests, and says which edge is in force.
    """

    __slots__ = ("_built", "_edge", "_lock", "_proxies", "_source", "_unix")

    def __init__(
        self,
        source: EdgeRangesSource,
        edge: TrustedEdge,
        proxies: Iterable[str] = (),
        *,
        trust_unix_socket: bool = False,
    ) -> None:
        """Raise ValueError when a proxy entry is invalid (checked now, not on a request)."""
        self._source = source
        self._edge = edge
        self._proxies = tuple(proxies)
        self._unix = trust_unix_socket
        self._lock = threading.Lock()
        self._built: tuple[ProxyRanges, VisitorFactory] | None = None
        VisitorFactory(self._proxies)

    def __call__(self) -> VisitorFactory:
        ranges = self._source.ranges(self._edge)
        built = self._built

        if built is not None and (built[0] is ranges or built[0] == ranges):
            return built[1]

        factory = VisitorFactory.for_edge(
            self._edge, ranges, self._proxies, trust_unix_socket=self._unix
        )

        with self._lock:
            self._built = (ranges, factory)

        return factory
