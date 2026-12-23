"""Where the panel reads, and keeps the edits of, the edge networks' published address ranges."""

import os
from collections.abc import Sequence
from typing import Protocol, final

from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.proxy_ranges import ProxyRanges


class EdgeRangesSource(Protocol):
    """Where the panel reads the edge networks' published address ranges, and keeps its edits.

    The ranges the firewall trusts as an edge's: ``Setup.visitors()`` reads
    them from the same source on every request, so the Edge firewalls page
    shows what the firewall reads and its edits apply from the next
    request (PHP: Storage\\EdgeRangesStore). ``build()`` gives
    ``SqlEdgeRanges`` on a database, which every server shares.
    """

    def ranges(self, edge: TrustedEdge) -> ProxyRanges:
        """The ranges of ``edge``; never raises (the shipped ones, at worst).

        Called on every request behind an edge: keep it cheap (the same
        object while nothing changed lets ``Setup.visitors()`` reuse its
        factory).
        """

    def put(
        self,
        edge: TrustedEdge,
        ranges: Sequence[str],
        updated: str,
        source: str,
        edited: str | None = None,
    ) -> ProxyRanges:
        """Keep ``ranges`` for ``edge`` in place of any copy; the ranges now in force.

        ``edited`` is the day an administrator changed them by hand, None
        for a provider's list as it was taken. Raises ValueError when a
        range is invalid or there are none or too many, RuntimeError when
        they cannot be kept.
        """

    def forget(self, edge: TrustedEdge) -> ProxyRanges:
        """Drop the copy, so the ranges Shieldon ships apply again; those ranges.

        RuntimeError when the copy cannot be dropped.
        """


@final
class ShippedEdgeRanges:
    """The ranges ``EdgeRanges.load()`` reads: a refreshed file in ``directory``, or the shipped.

    The panel's edits are written to that directory (``EdgeRanges.write()``,
    the day of the edit kept). A file is read again when it changes (its
    modification time and size), so ``Setup.visitors()`` follows an edit
    from the next request. Each server reads its own directory unless
    they share one (``SqlEdgeRanges`` shares a database instead). Without a
    directory there is nowhere to keep an edit: it fails with RuntimeError
    (502 on the panel).
    """

    __slots__ = ("_directory", "_read")

    def __init__(self, directory: str | None = None) -> None:
        self._directory = directory
        # What was read for each edge, and the file's state it was read in.
        self._read: dict[TrustedEdge, tuple[object, ProxyRanges]] = {}

    def ranges(self, edge: TrustedEdge) -> ProxyRanges:
        state = self._state(edge)
        known = self._read.get(edge)

        if known is not None and known[0] == state:
            return known[1]

        ranges = EdgeRanges.load(edge, self._directory)
        self._read[edge] = (state, ranges)

        return ranges

    def _state(self, edge: TrustedEdge) -> object:
        if not self._directory:
            return None

        try:
            found = os.stat(EdgeRanges.file(edge, self._directory))
        except OSError:
            return None

        return (found.st_mtime_ns, found.st_size, found.st_ino)

    def put(
        self,
        edge: TrustedEdge,
        ranges: Sequence[str],
        updated: str,
        source: str,
        edited: str | None = None,
    ) -> ProxyRanges:
        directory = self._writable()
        EdgeRanges.write(edge, ranges, updated, source, directory, edited)
        self._read.pop(edge, None)

        return self.ranges(edge)

    def forget(self, edge: TrustedEdge) -> ProxyRanges:
        file = EdgeRanges.file(edge, self._writable())

        try:
            os.unlink(file)
        except FileNotFoundError:
            pass
        except OSError:
            msg = f"{file} could not be deleted."
            raise RuntimeError(msg) from None

        self._read.pop(edge, None)

        return self.ranges(edge)

    def _writable(self) -> str:
        if not self._directory:
            msg = (
                "No directory keeps the edge ranges: give ShippedEdgeRanges(directory) "
                "as the panel's edge_ranges to edit them here."
            )
            raise RuntimeError(msg)

        return self._directory


@final
class InMemoryEdgeRanges:
    """The ranges Shieldon ships, with the panel's edits kept in this process.

    What ``build()`` gives on the ``memory`` database, whose firewall and
    panel are one process; tests and demos.
    """

    __slots__ = ("_copies",)

    def __init__(self) -> None:
        self._copies: dict[TrustedEdge, ProxyRanges] = {}

    def ranges(self, edge: TrustedEdge) -> ProxyRanges:
        kept = self._copies.get(edge)

        if kept is None:
            kept = self._copies[edge] = EdgeRanges.shipped(edge)

        return kept

    def put(
        self,
        edge: TrustedEdge,
        ranges: Sequence[str],
        updated: str,
        source: str,
        edited: str | None = None,
    ) -> ProxyRanges:
        kept = EdgeRanges.from_dict(edge, EdgeRanges.to_dict(edge, ranges, updated, source, edited))
        self._copies[edge] = kept

        return kept

    def forget(self, edge: TrustedEdge) -> ProxyRanges:
        self._copies.pop(edge, None)

        return self.ranges(edge)
