"""What an edge firewall holds, as a driver read it."""

from collections.abc import Iterable, Mapping, Sequence
from typing import final

from shieldon.edge.edge_entry import EdgeEntry


@final
class EdgeSet:
    """What an edge firewall holds, as a driver read it.

    The entries, each one's id at the provider when removing it needs one,
    the versions the provider gave the lists the set is kept in, for a
    driver whose updates must name them, and the ids of duplicate items.

    ``versions`` is keyed by the driver's own name for each list: AWS WAF
    keeps IPv4 and IPv6 in two IP sets, each with its own lock token, keyed
    by IpFamily value ("ipv4", "ipv6"); a provider with one list and one
    ETag (Azure) uses one key.

    ``duplicates()`` are the provider's ids of items that come out as an
    entry the set already holds ("192.0.2.1" next to "::ffff:192.0.2.1", or
    "2001:db8::1/64" next to "2001:db8::/64"), as a hand edit can leave
    them. EdgeSync removes them, so the list converges on one item per
    entry.

    A driver hands it to ``EdgeBlocklist.apply()`` back, and gets the set
    after the change, so batches can follow one another without reading the
    set again.
    """

    __slots__ = ("_duplicates", "_entries", "_refs", "_versions")

    def __init__(
        self,
        entries: Iterable[EdgeEntry] = (),
        refs: Mapping[str, str] | None = None,
        versions: Mapping[str, str] | None = None,
        duplicates: Iterable[str] = (),
    ) -> None:
        """``refs`` are the provider's ids of entries, keyed by ``EdgeEntry.cidr``.

        ``versions`` the provider's version of each list (lock token, ETag),
        keyed by the driver's name for the list; ``duplicates`` the
        provider's ids of items that repeat an entry of the set.
        """
        keyed = {entry.cidr: entry for entry in entries}
        refs = refs or {}

        self._entries = keyed
        self._refs = {cidr: ref for cidr, ref in refs.items() if cidr in keyed}
        self._versions = dict(versions or {})
        self._duplicates = list(dict.fromkeys(duplicates))

    @property
    def versions(self) -> dict[str, str]:
        return dict(self._versions)

    def entries(self) -> list[EdgeEntry]:
        return list(self._entries.values())

    def count(self) -> int:
        return len(self._entries)

    def has(self, entry: EdgeEntry) -> bool:
        return entry.cidr in self._entries

    def ref(self, entry: EdgeEntry) -> str | None:
        """The provider's id of ``entry``, or None when it has none here."""
        return self._refs.get(entry.cidr)

    def version(self, key: str) -> str | None:
        """The provider's version of the list named ``key``, or None."""
        return self._versions.get(key)

    def duplicates(self) -> list[str]:
        """The provider's ids of items that repeat an entry of this set."""
        return list(self._duplicates)

    def with_duplicates(self, ids: Iterable[str]) -> "EdgeSet":
        """This set with only ``ids`` as its duplicates.

        So that EdgeSync can hand them to ``EdgeBlocklist.apply()`` in batches.
        """
        return EdgeSet(self._entries.values(), self._refs, self._versions, ids)

    def with_changes(
        self,
        add: Sequence[EdgeEntry],
        remove: Sequence[EdgeEntry],
        versions: Mapping[str, str] | None = None,
    ) -> "EdgeSet":
        """PHP's ``with()``: this set after adding ``add``, removing ``remove`` and its duplicates.

        Added entries have no id until the set is read again. ``versions``
        are the provider's new versions of the lists changed; the others are
        kept.
        """
        entries = dict(self._entries)

        for entry in remove:
            entries.pop(entry.cidr, None)

        for entry in add:
            entries[entry.cidr] = entry

        # PHP's $versions + $this->versions: the new ones first, then the rest.
        merged = dict(versions or {})
        for key, version in self._versions.items():
            merged.setdefault(key, version)

        return EdgeSet(entries.values(), self._refs, merged)
