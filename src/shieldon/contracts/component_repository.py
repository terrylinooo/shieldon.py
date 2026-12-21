"""Where the components built in the panel are kept."""

from collections.abc import Sequence
from typing import Protocol

from shieldon.components.component import Component


class ComponentRepository(Protocol):
    """Where the components built in the panel are kept.

    The firewall reads ``only()`` on every request that runs a component,
    so an implementation should serve it from a cache shared by every
    server, refresh that cache on every change, and build only the
    components asked for. A method that reads a stored component that
    does not fit (a row edited by hand) raises InvalidComponent.

    Ids are ints, as in PHP, whose strict types refuse anything else: an
    implementation should refuse a bool id (Python takes True as 1) and one
    string for ``only()`` (Python would read it digit by digit) with
    TypeError, as ``Component`` refuses a bool id.
    """

    def all(self) -> list[Component]:
        """Every component, by id. Raise InvalidComponent when a stored one does not fit."""

    def only(self, ids: Sequence[int]) -> list[Component]:
        """The stored components among ``ids``, by id; an id with none is left out.

        Raise InvalidComponent when one of them does not fit.
        """

    def survey(self) -> tuple[list[Component], dict[int, str]]:
        """Every stored component that fits, and why each other one does not, by its id.

        What the panel and the doctor list, so a broken one can be found and
        deleted.
        """

    def find(self, id: int) -> Component | None:
        """Raise InvalidComponent when the stored component does not fit."""

    def add(self, component: Component) -> Component:
        """Store a new component and return it with its id."""

    def update(self, component: Component) -> bool:
        """Replace a stored component (by its id); False when there is none."""

    def delete(self, id: int) -> bool:
        """Delete a component, one that does not fit included; False when there was none."""

    def count(self) -> int:
        """How many components are stored, those that do not fit included."""

    def version(self) -> str:
        """A hash of every stored component as it stands.

        It changes with any add, update or delete: the panel sends it back
        with a change, so a change made meanwhile by someone else is noticed
        (409).
        """
