"""An administrator keeps addresses off the edge firewalls."""

from collections.abc import Sequence
from typing import Final, final

from shieldon.actions.update_settings import UpdateSettings
from shieldon.edge.edge_entry import EdgeEntry


@final
class KeepOffEdge:
    """An administrator keeps addresses off the edge firewalls while the firewall still bans them.

    They are added to the "edge.never_block" run-time setting (through
    UpdateSettings, so the change is stored, checked and announced like any
    other), and the next sync removes them from every provider.

    The list in force is kept, the configuration's included, so storing it
    never drops an address the static configuration gave.
    """

    SETTING: Final = "edge.never_block"

    __slots__ = ("_update",)

    def __init__(self, update: UpdateSettings) -> None:
        self._update = update

    def __call__(self, ranges: Sequence[str]) -> list[str]:
        """The list now in force, with ``ranges`` (addresses and CIDR ranges) added.

        Addresses it covers already are not added again; nothing is stored
        when none is new. Raises ValueError when an entry is not an address
        or range, or the settings refuse the list.
        """
        listed = _strings(self._update({}).get(self.SETTING))
        # The settings in force hold valid ranges only.
        known = {EdgeEntry(notation).cidr for notation in listed}
        new: list[str] = []

        for notation in ranges:
            entry = EdgeEntry(notation)

            if entry.cidr not in known:
                known.add(entry.cidr)
                new.append(entry.notation())

        if not new:
            return listed

        return _strings(self._update({self.SETTING: [*listed, *new]}).get(self.SETTING))


def _strings(value: object) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []
