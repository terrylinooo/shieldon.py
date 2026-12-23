"""Where each permanent ban stands with the edge firewalls, for the panel's rules."""

from collections.abc import Sequence
from typing import TypedDict, final

from shieldon.contracts.edge_state_repository import EdgeStateRepository
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.enums.edge_exclusion import EdgeExclusion
from shieldon.enums.rule_type import RuleType
from shieldon.panel.firewall.edge_setup import EdgeSetup
from shieldon.rules.rule import Rule
from shieldon.settings.settings import Settings


class RuleEdge(TypedDict):
    """A ban at the edge (the contract's ``RuleEdge``)."""

    state: str
    reason: str | None
    providers: dict[str, str]


@final
class EdgeStatus:
    """Where each permanent ban stands with the edge firewalls (PHP: Http\\Panel\\EdgeStatus).

    Held by a provider after its last sync ("synced"), kept off the edge
    for a reason ("excluded", with the ``EdgeExclusion`` value), or not
    there yet ("pending"). It reads only what the sync recorded, the
    exclusions in force and the drivers' ``normalize()``, never a provider.
    """

    __slots__ = ("_setup", "_state")

    def __init__(self, setup: EdgeSetup, state: EdgeStateRepository) -> None:
        self._setup = setup
        self._state = state

    def for_rules(self, rules: Sequence[Rule], settings: Settings) -> dict[str, RuleEdge | None]:
        """By address: each ban's place at the edge; None for a rule never pushed, or no edge."""
        states: dict[str, RuleEdge | None] = {rule.ip: None for rule in rules}
        drivers = self._setup.drivers(settings)
        entries = {
            rule.ip: EdgeEntry.from_rule(rule)
            for rule in rules
            if drivers and rule.type is RuleType.DENY
        }

        if not entries:
            return states

        built, _ = self._setup.providers(settings)
        own: dict[str, dict[str, EdgeEntry | None]] = {}
        cidrs: list[str] = []

        for ip, entry in entries.items():
            own[ip] = {}

            for name in drivers:
                edge = built.get(name)
                normalized = entry if edge is None else edge.normalize(entry)
                own[ip][name] = normalized
                cidrs.append((normalized or entry).cidr)

        holders = self._state.holders(sorted(set(cidrs)))
        # The settings' schema has checked every range, so this builds.
        safety = EdgeSetup.safety(settings)

        for ip, by_driver in own.items():
            reason: str | None = None
            providers: dict[str, str] = {}

            for name, normalized in by_driver.items():
                held = normalized is not None and name in holders.get(normalized.cidr, [])
                why = _exclusion(normalized, safety)
                reason = reason if reason is not None else why
                providers[name] = "synced" if held else "excluded" if why is not None else "pending"

            synced = list(providers.values()).count("synced")
            states[ip] = {
                "state": (
                    "synced"
                    if synced == len(providers)
                    else "partial"
                    if synced > 0
                    else "excluded"
                    if "pending" not in providers.values()
                    else "pending"
                ),
                "reason": reason,
                "providers": providers,
            }

        return states


def _exclusion(entry: EdgeEntry | None, safety: EdgeSafety) -> str | None:
    if entry is None:
        return EdgeExclusion.UNSUPPORTED.value

    found = safety.exclusion(entry)

    return None if found is None else found.value
