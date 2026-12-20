"""What the edge sync last did, kept for an admin screen and health checks."""

from collections.abc import Iterable
from datetime import datetime
from typing import Protocol

from shieldon.edge.edge_sync_record import EdgeSyncRecord
from shieldon.edge.edge_sync_result import EdgeSyncResult


class EdgeStateRepository(Protocol):
    """What the edge sync last did, kept for an admin screen and health checks.

    The last run of each provider (EdgeSyncRecord) and the entries each
    provider held after it, so a ban can be shown as at the edge or not yet.

    It is a record, never a source: EdgeSync always reads the provider
    itself, so a store that lost this state only shows less until the next
    run.
    """

    def record(self, result: EdgeSyncResult, at: datetime) -> None:
        """Keep ``result`` as its provider's last run, at ``at``.

        When ``result.held`` is known, the entries it held after it replace
        those recorded before. A run whose list could not be read keeps the
        entries recorded before: they are the last ones known. A dry run
        changed nothing and is not recorded. Raises ValueError when the
        provider's name is empty or longer than ``EdgeStateValues.MAX_NAME``.
        """

    def syncs(self) -> list[EdgeSyncRecord]:
        """The last run of each provider, by name."""

    def holders(self, cidrs: Iterable[str]) -> dict[str, list[str]]:
        """Which providers held each of ``cidrs`` after their last run.

        The CIDRs are canonical (``EdgeEntry.cidr``). Provider names,
        sorted, keyed by CIDR, the CIDRs sorted. CIDRs no provider held are
        left out.
        """

    def entries(self, name: str, search: str = "", limit: int = 100, offset: int = 0) -> list[str]:
        """The entries the provider ``name`` held after its last run, as canonical CIDRs.

        Sorted by CIDR as text (byte order, so IPv4 and IPv6 interleave: a
        fixed order that pages stably, not a numeric one), ``limit`` of them
        from ``offset``, for an admin screen that pages through them.
        ``search`` keeps those whose CIDR contains it (case is ignored; a
        whole address is first written the canonical way, so 2001:0db8::1
        finds 2001:db8::1/128); one with a character no CIDR has matches
        none.
        """

    def count_entries(self, name: str, search: str = "") -> int:
        """How many entries ``entries()`` has for ``name`` and ``search`` in all."""

    def keep_only(self, names: Iterable[str]) -> None:
        """Forget every provider but ``names``, such as one taken out of the configuration."""
