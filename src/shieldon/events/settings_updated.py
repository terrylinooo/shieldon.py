"""Dispatched after stored settings changed (UpdateSettings)."""

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class SettingsUpdated:
    """Dispatched after stored settings changed (UpdateSettings).

    Listeners drop cached copies of the settings.

    - ``stored``: Keys whose values were stored.
    - ``forgotten``: Keys removed, so their static value applies again.
    """

    stored: tuple[str, ...]
    forgotten: tuple[str, ...]
