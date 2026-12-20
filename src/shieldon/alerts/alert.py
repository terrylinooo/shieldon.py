"""A message to administrators, already worded, for any channel."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import final

from shieldon.enums.alert_kind import AlertKind


@final
@dataclass(frozen=True, slots=True)
class Alert:
    """A message to administrators, already worded, for any channel.

    ``AlertComposer`` writes them from the firewall's events; each
    ``AlertSender`` formats them for its channel.

    - ``kind``: the kind of ban it is about; None for a test or another
      message of your own.
    - ``subject``: one line that says what happened.
    - ``intro``: a sentence or two of explanation.
    - ``details``: labels and values, in order (a read-only copy of the
      mapping given).
    - ``ip``: the address the alert is about, if any.
    """

    kind: AlertKind | None
    subject: str
    intro: str
    details: Mapping[str, str] = field(default_factory=dict)
    ip: str | None = None

    # Compared by value but not hashable: its details are a mapping.
    __hash__ = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        object.__setattr__(self, "details", MappingProxyType(dict(self.details)))

    def text(self) -> str:
        """The alert as plain text.

        The subject, the intro, then one "label: value" line per detail.
        """
        return "\n".join([self.subject, self.intro, *self.detail_lines()])

    def detail_lines(self) -> list[str]:
        """One "label: value" line per detail, in order."""
        return [f"{label}: {value}" for label, value in self.details.items()]
