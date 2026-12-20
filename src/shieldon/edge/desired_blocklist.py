"""Works out what an edge firewall should block."""

from typing import Final, final

from shieldon.contracts.edge_blocklist import EdgeBlocklist
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.edge.desired_set import DesiredSet
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.edge_exclusion import EdgeExclusion
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.rules.rule import Rule


@final
class DesiredBlocklist:
    """Works out what an edge firewall should block.

    The site's active permanent bans (``RuleType.DENY`` rules: manual bans,
    with or without an expiry, escalated bans, and bans a stage asked for
    without an expiry), without the addresses EdgeSafety protects, at most
    ``max_entries`` of them: the manual bans first, then the others, each
    most recent first, so automatic bans never push an administrator's off
    the edge.

    A ban a stage asked for with an expiry (the honeypot's day, say) stays
    with the firewall: it ends soon, and a flood of them would fill the
    edge's list. Such bans are never read either:
    ``RuleRepository.edge_bans()`` gives only the bans pushed, page by page
    by key, so a sync reads at most what the cap lets through (and the bans
    excluded on the way), however many automatic bans there are.

    Temporary bans (``RuleType.TEMPORARY_DENY``) are never pushed: the
    firewall challenges those visitors, and a CAPTCHA they solve lifts the
    ban, which an edge that drops them would never let them reach.
    """

    __slots__ = ("_max_entries", "_rules", "_safety")

    # Rules read per page.
    PAGE: Final = 500

    def __init__(
        self,
        rules: RuleRepository,
        safety: EdgeSafety | None = None,
        max_entries: int = 1000,
    ) -> None:
        """``max_entries`` is the most entries pushed to one provider.

        The most recent bans are kept. Keep it within the provider's own
        limit. Raises InvalidEdgeSetting when it is below one.
        """
        if max_entries < 1:
            msg = f"max_entries must be at least 1, {max_entries} given."
            raise InvalidEdgeSetting(msg, "max_entries")

        self._rules = rules
        self._safety = safety if safety is not None else EdgeSafety()
        self._max_entries = max_entries

    def for_edge(self, edge: EdgeBlocklist) -> DesiredSet:
        """PHP's ``for()``: the set ``edge`` should hold, in its own form (``normalize()``).

        Any exception from reading the rules or a safety check propagates:
        nothing is pushed then, rather than a set built on half the facts.
        """
        entries: dict[str, EdgeEntry] = {}
        excluded: dict[str, int] = {}
        examined = 0

        # The manual bans, then the rest; only the bans pushed are read
        # (RuleRepository.edge_bans()), page by page by key, up to the cap.
        for manual in (True, False):
            after: Rule | None = None

            while True:
                page = self._rules.edge_bans(manual, self.PAGE, after)
                after = page[-1] if page else None

                for rule in page:
                    if len(entries) >= self._max_entries:
                        # The rest are not examined: an upper bound of the bans
                        # the cap keeps out, without the cost of checking them.
                        over_cap = max(0, self._rules.count_edge_bans() - examined)

                        return DesiredSet(tuple(entries.values()), excluded, over_cap)

                    examined += 1
                    entry = edge.normalize(EdgeEntry.from_rule(rule))

                    if entry is None:
                        why = EdgeExclusion.UNSUPPORTED
                    elif entry.cidr in entries:
                        # A driver may merge addresses into one range.
                        continue
                    else:
                        excluded_as = self._safety.exclusion(entry)

                        if excluded_as is None:
                            entries[entry.cidr] = entry
                            continue

                        why = excluded_as

                    excluded[why.value] = excluded.get(why.value, 0) + 1

                if len(page) != self.PAGE:
                    break

        return DesiredSet(tuple(entries.values()), excluded)

    @staticmethod
    def pushes(rule: Rule) -> bool:
        """Whether a ban stored now goes to the edge.

        A permanent ban, that is, not one a stage asked for with an expiry.
        """
        return rule.type is RuleType.DENY and (
            rule.expires_at is None or rule.reason is Reason.MANUAL_BAN
        )
