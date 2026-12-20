"""What one edge firewall should hold, as DesiredBlocklist worked it out."""

from dataclasses import dataclass, field
from typing import final

from shieldon.edge.edge_entry import EdgeEntry


@final
@dataclass(frozen=True, slots=True)
class DesiredSet:
    """What one edge firewall should hold, as DesiredBlocklist worked it out.

    - ``entries``: most recent bans first, as the provider stores them, at
      most the cap.
    - ``excluded``: bans left out, counted by EdgeExclusion value; once the
      cap is reached, of the bans examined only.
    - ``over_cap``: the oldest bans, past the cap and not examined: an upper
      bound of those left out for the cap, as some would have been excluded
      anyway.
    """

    entries: tuple[EdgeEntry, ...]
    excluded: dict[str, int] = field(default_factory=dict)
    over_cap: int = 0
