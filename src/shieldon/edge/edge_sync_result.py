"""How one provider's sync went, or would go in a dry run."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import final

from shieldon.edge.edge_entry import EdgeEntry


@final
@dataclass(frozen=True, slots=True, init=False)
class EdgeSyncResult:
    """How one provider's sync went, or would go in a dry run.

    ``to_add`` and ``to_remove`` are the difference found between what the
    provider should hold and what it held, and ``duplicates`` the items it
    held twice for one entry, which are removed too; ``added`` and
    ``removed`` (duplicates included) count what was applied, in batches,
    before any failure. ``error`` is safe to log and to show
    (``EdgeLog.describe()``); a provider that failed is left as the applied
    batches made it, and the next run carries on from there.

    Once the cap is reached the older bans are not examined, so ``excluded``
    counts only the bans examined, and ``over_cap`` is an upper bound: some
    of those bans would have been left out anyway (reserved, allowed, ...).

    ``held`` is what the provider holds after the run as far as the sync
    knows (canonical CIDRs, ``EdgeEntry.cidr``): what it read, with the
    batches that went through applied (a dry run applies none). It is None
    when the list could not be read.

    - ``name``: the provider's name in EdgeSync ("cloudflare").
    - ``provider``: the service ("Cloudflare").
    - ``unchanged``: entries the provider held already and keeps.
    - ``excluded``: bans left out, by EdgeExclusion value.
    """

    name: str
    provider: str
    dry_run: bool
    to_add: tuple[EdgeEntry, ...]
    to_remove: tuple[EdgeEntry, ...]
    added: int
    removed: int
    unchanged: int
    excluded: dict[str, int]
    over_cap: int
    duplicates: int
    error: str | None
    held: tuple[str, ...] | None

    def __init__(
        self,
        name: str,
        provider: str,
        dry_run: bool,
        to_add: Iterable[EdgeEntry] = (),
        to_remove: Iterable[EdgeEntry] = (),
        added: int = 0,
        removed: int = 0,
        unchanged: int = 0,
        excluded: Mapping[str, int] | None = None,
        over_cap: int = 0,
        duplicates: int = 0,
        error: str | None = None,
        held: Iterable[str] | None = None,
    ) -> None:
        fields = {
            "name": name,
            "provider": provider,
            "dry_run": dry_run,
            "to_add": tuple(to_add),
            "to_remove": tuple(to_remove),
            "added": added,
            "removed": removed,
            "unchanged": unchanged,
            "excluded": dict(excluded or {}),
            "over_cap": over_cap,
            "duplicates": duplicates,
            "error": error,
            "held": None if held is None else tuple(held),
        }
        for key, value in fields.items():
            object.__setattr__(self, key, value)

    def succeeded(self) -> bool:
        return self.error is None

    def summary(self) -> str:
        """One line for a log or a console.

        "cloudflare (Cloudflare): 2 added, 1 removed, 40 unchanged; 2
        duplicate items; left out: 1 reserved; at most 3 over the cap".
        """
        if self.dry_run:
            counts = (
                f"dry run, would add {len(self.to_add)} and remove {len(self.to_remove)}, "
                f"{self.unchanged} unchanged"
            )
        else:
            counts = f"{self.added} added, {self.removed} removed, {self.unchanged} unchanged"

        if self.duplicates > 0:
            counts += f"; {self.duplicates} duplicate items"

        if self.excluded:
            counts += "; left out: " + ", ".join(
                f"{count} {why}" for why, count in self.excluded.items()
            )

        if self.over_cap > 0:
            counts += f"; at most {self.over_cap} over the cap"

        if self.error is not None:
            counts += f"; failed: {self.error}"

        return f"{self.name} ({self.provider}): {counts}"
