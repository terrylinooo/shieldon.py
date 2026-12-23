"""One edge provider's blocklist, for the panel, a page at a time."""

from datetime import datetime
from typing import Final, final

from shieldon.contracts.clock import Clock
from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.panel.api import answers
from shieldon.panel.firewall.edge_setup import DRIVERS
from shieldon.panel.firewall.edge_status import EdgeStatus
from shieldon.rules.rule import Rule
from shieldon.settings.settings import Settings
from shieldon.storage.edge_state_values import EdgeStateValues

# The lists the page shows.
VIEWS: Final = ("held", "pending", "excluded")


@final
class EdgeBlocklistView:
    """One edge provider's blocklist, a page at a time (PHP: Http\\Panel\\EdgeBlocklistView).

    - "held": the entries it held after its last sync, as the sync
      recorded them (``EdgeStateRepository``), each with the permanent ban
      it stands for and whether the next sync keeps it ("kept") or takes
      it off ("removing": no active permanent ban, an exclusion such as
      ``edge.never_block``, or the cap);
    - "pending": permanent bans it does not hold yet, which the next sync
      adds;
    - "excluded": permanent bans kept off it, with the ``EdgeExclusion``
      value.

    Where a ban stands comes from ``EdgeStatus``, and the cap is applied as
    ``DesiredBlocklist`` applies it: the most recent bans first, an entry a
    driver merged into one already counted skipped, those past the cap not
    examined (counted in "over_cap"). So the work is bounded by the cap, as
    a sync's is. The provider itself is never asked.
    """

    __slots__ = ("_clock", "_rules", "_state", "_status")

    def __init__(
        self,
        status: EdgeStatus,
        state: EdgeStateRepository,
        rules: RuleRepository,
        clock: Clock,
    ) -> None:
        self._status = status
        self._state = state
        self._rules = rules
        self._clock = clock

    def page(
        self, name: str, view: str, search: str, page: int, per_page: int, settings: Settings
    ) -> dict[str, object]:
        """The page's entries and what the page says of the list (``data`` and ``meta``).

        ``view`` is one of ``VIEWS``; ``search`` a part of an address
        (``EdgeStateValues.search()``), one no address has matches nothing.
        """
        now = self._clock.now()
        wanted = EdgeStateValues.search(search)
        offset = (page - 1) * per_page
        cap = settings.integer("edge.max_entries", 1000)
        listing = view == "held" and wanted is not None

        # The held entries of this page, matched to their bans below.
        held: dict[str, tuple[Rule, str | None] | None] = (
            dict.fromkeys(self._state.entries(name, wanted, per_page, offset))
            if listing and wanted is not None
            else {}
        )
        total = self._state.count_entries(name, wanted) if listing and wanted is not None else 0
        items: list[dict[str, object]] = []
        counts = {
            "held": self._state.count_entries(name),
            "pending": 0,
            "excluded": 0,
            "removing": 0,
        }
        seen: set[str] = set()
        kept_held = 0
        examined = 0
        over_cap = 0
        capped = False

        # The bans the sync pushes, in its order (DesiredBlocklist.for_edge()):
        # the manual bans, then the rest. A ban a stage asked for with an
        # expiry is never pushed, so it waits for nothing here.
        for manual in (True, False):
            after: Rule | None = None

            while not capped:
                rules = self._rules.edge_bans(manual, DesiredBlocklist.PAGE, after)
                after = rules[-1] if rules else None
                states = self._status.for_provider(name, rules, settings)

                for rule in rules:
                    if len(seen) >= cap:
                        over_cap = max(0, self._rules.count_edge_bans() - examined)
                        capped = True

                        break

                    examined += 1
                    place = states[rule.ip]
                    reason, cidr = place["reason"], place["cidr"]

                    # A ban whose entry the provider holds for an earlier one.
                    if cidr is not None and cidr in seen:
                        continue

                    if cidr is not None and cidr in held:
                        held[cidr] = (rule, reason)

                    status = (
                        "excluded" if reason is not None else "held" if place["held"] else "pending"
                    )

                    if reason is None:
                        seen.add(str(cidr))

                    if status == "held":
                        kept_held += 1

                        continue

                    counts[status] += 1

                    if status == view and wanted is not None and wanted in (cidr or rule.ip):
                        if total >= offset and len(items) < per_page:
                            items.append(_item(cidr or rule.ip, status, reason, rule, now))

                        total += 1

                if len(rules) != DesiredBlocklist.PAGE:
                    break

            if capped:
                break

        items += [self._held_item(cidr, match, now) for cidr, match in held.items()]
        counts["removing"] = max(0, counts["held"] - kept_held)
        sync = next((record for record in self._state.syncs() if record.name == name), None)

        return {
            "data": items,
            "meta": {
                **answers.paging(total, page, per_page),
                "name": name,
                "provider": DRIVERS.get(name, name) if sync is None else sync.provider,
                "view": view,
                "counts": counts,
                "over_cap": over_cap,
                "max_entries": cap,
                "dry_run": settings.boolean("edge.dry_run", False),
                "sync_on_change": settings.boolean("edge.sync_on_change", True),
                # This port queues no sync: one runs when the site runs it.
                "sync_queued": False,
                "sync": None if sync is None else answers.edge_sync(sync),
            },
        }

    def _held_item(
        self, cidr: str, match: tuple[Rule, str | None] | None, now: datetime
    ) -> dict[str, object]:
        """A held entry: kept when it stands for a ban the next sync pushes, removing otherwise."""
        if match is not None:
            rule, reason = match

            return _item(cidr, "kept" if reason is None else "removing", reason, rule, now)

        # Not among the bans examined: a ban past the cap, or none at all.
        entry = EdgeEntry(cidr)
        found = self._rules.find(entry.notation()) if entry.is_single_address() else None

        if found is not None and DesiredBlocklist.pushes(found):
            return _item(cidr, "removing", "over_cap", found, now)

        return _item(cidr, "removing", "no_ban", None, now)


def _item(
    cidr: str, status: str, reason: str | None, rule: Rule | None, now: datetime
) -> dict[str, object]:
    return {
        "cidr": cidr,
        "address": EdgeEntry(cidr).notation(),
        "status": status,
        "reason": reason,
        "rule": None if rule is None else answers.rule(rule, now),
    }
