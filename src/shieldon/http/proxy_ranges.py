"""The address ranges an edge network connects to the site from."""

from dataclasses import dataclass
from typing import final

from shieldon.enums.trusted_edge import TrustedEdge


@final
@dataclass(frozen=True, slots=True)
class ProxyRanges:
    """The address ranges an edge network connects to the site from, as EdgeRanges loaded them.

    - ``ranges``: canonical CIDR ranges.
    - ``updated``: when the provider published them, as a date ("2026-12-11").
    - ``source``: where they were taken from: a URL.
    - ``refreshed``: whether they come from a refreshed file rather than the
      ones Shieldon ships.
    - ``problem``: why a refreshed file was not used, when there is one that
      could not be read.
    - ``edited``: when an administrator last changed the ranges by hand, as a
      date; None when they are the provider's list as it was taken.
    """

    edge: TrustedEdge
    ranges: tuple[str, ...]
    updated: str
    source: str
    refreshed: bool = False
    problem: str | None = None
    edited: str | None = None
