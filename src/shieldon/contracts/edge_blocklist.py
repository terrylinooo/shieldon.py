"""An edge firewall's list of blocked addresses, which Shieldon owns."""

from collections.abc import Sequence
from typing import Protocol

from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_set import EdgeSet


class EdgeBlocklist(Protocol):
    """An edge firewall's list of blocked addresses, which Shieldon owns.

    A Cloudflare IP list, an AWS WAF IP set, ...: EdgeSync makes it hold the
    site's bans and nothing else, so give it a list of its own.

    A driver only reads and changes the list. What goes on it, the safety
    exclusions, the cap and the batching are EdgeSync's.
    """

    def provider(self) -> str:
        """The service, for messages: "Cloudflare"."""

    def batch_size(self) -> int:
        """The most entries one ``apply()`` call may add and remove together, at least one."""

    def normalize(self, entry: EdgeEntry) -> EdgeEntry | None:
        """``entry`` as the provider stores it, or None when it cannot hold it.

        None for a range wider than the provider allows, say. Entries that
        come out the same are merged; the result is checked against the
        safety exclusions again, so a driver that widens an address to a
        range never blocks a protected address with it.
        """

    def read(self) -> EdgeSet:
        """Everything the list holds now.

        An item that comes out as an entry already read goes to
        ``EdgeSet.duplicates()`` by its id, so it can be removed. Raises
        EdgeSyncFailed.
        """

    def apply(
        self, current: EdgeSet, add: Sequence[EdgeEntry], remove: Sequence[EdgeEntry]
    ) -> EdgeSet:
        """Add ``add``, remove ``remove`` (entries of ``current``) and ``current``'s duplicates.

        At most ``batch_size()`` together, and return the set after the
        change (``EdgeSet.with_changes()``, which drops the duplicates).
        EdgeSync sends duplicates in batches of their own. Raises
        EdgeSyncFailed.
        """
