"""Where the panel reads the edge networks' published address ranges."""

from typing import Protocol, final

from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.proxy_ranges import ProxyRanges


class EdgeRangesSource(Protocol):
    """Where the panel reads the edge networks' published address ranges.

    The ranges each server trusts as an edge's (``VisitorFactory.for_edge()``),
    so the Edge firewalls page shows what the firewall reads.
    """

    def ranges(self, edge: TrustedEdge) -> ProxyRanges:
        """The ranges of ``edge``; never raises (the shipped ones, at worst)."""


@final
class ShippedEdgeRanges:
    """The ranges ``EdgeRanges.load()`` reads: a refreshed file in ``directory``, or the shipped.

    PHP's EdgeRangesStore also keeps a copy in the database, which the
    panel edits; this port's panel only reads the ranges so far.
    """

    __slots__ = ("_directory",)

    def __init__(self, directory: str | None = None) -> None:
        self._directory = directory

    def ranges(self, edge: TrustedEdge) -> ProxyRanges:
        return EdgeRanges.load(edge, self._directory)
