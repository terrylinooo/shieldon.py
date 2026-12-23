"""A ComponentRepository that lives in the current process."""

import hashlib
import json
import threading
from collections.abc import Mapping, Sequence
from typing import final

from shieldon import _php
from shieldon.clock.timestamp import reject_bool
from shieldon.components.component import Component
from shieldon.components.invalid_component import InvalidComponent


@final
class InMemoryComponentRepository:
    """A ``ComponentRepository`` that lives in the current process. Meant for tests.

    Each component is kept as the row a database would hold (its
    ``to_dict()``), and built again from it when read, so it reads back
    as a stored one would. ``put()`` stores a row as given, one that does
    not fit included, as a row edited by hand. Every method holds a lock,
    so the threads of one process can share it.
    """

    __slots__ = ("_lock", "_next", "_rows")

    def __init__(self) -> None:
        # Rows by id, in the order of their ids.
        self._rows: dict[int, dict[str, object]] = {}
        self._next = 1
        self._lock = threading.Lock()

    def all(self) -> list[Component]:
        with self._lock:
            rows = dict(self._rows)

        return [_built(id, row) for id, row in rows.items()]

    def only(self, ids: Sequence[int]) -> list[Component]:
        _php_ids(ids)

        with self._lock:
            rows = {id: self._rows[id] for id in sorted(set(ids)) if id in self._rows}

        return [_built(id, row) for id, row in rows.items()]

    def survey(self) -> tuple[list[Component], dict[int, str]]:
        with self._lock:
            rows = dict(self._rows)

        components: list[Component] = []
        broken: dict[int, str] = {}

        for id, row in rows.items():
            try:
                components.append(_built(id, row))
            except InvalidComponent as error:
                broken[id] = str(error)

        return components, broken

    def find(self, id: int) -> Component | None:
        found = self.only([id])

        return found[0] if found else None

    def add(self, component: Component) -> Component:
        with self._lock:
            id = self._next
            self._next += 1
            self._rows[id] = dict(component.to_dict())

        return component.with_id(id)

    def update(self, component: Component) -> bool:
        if component.id is None:
            return False

        with self._lock:
            if component.id not in self._rows:
                return False

            self._rows[component.id] = dict(component.to_dict())

        return True

    def delete(self, id: int) -> bool:
        reject_bool(id)

        with self._lock:
            return self._rows.pop(id, None) is not None

    def count(self) -> int:
        with self._lock:
            return len(self._rows)

    def version(self) -> str:
        with self._lock:
            rows = {str(id): row for id, row in self._rows.items()}

        text = json.dumps(rows, sort_keys=True, ensure_ascii=False, default=repr)

        return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:32]

    def put(self, id: int, row: Mapping[str, object]) -> None:
        """Store ``row`` under ``id`` as given, as a database row edited by hand would be.

        The next component added takes the id after the highest stored.
        """
        reject_bool(id)

        with self._lock:
            self._rows[id] = dict(row)
            self._rows = dict(sorted(self._rows.items()))
            self._next = max(self._next, id + 1)


def _php_ids(ids: Sequence[int]) -> None:
    """TypeError for one string or a bool id, as PHP's strict types refuse them."""
    _php.refuse_one_string(ids, "The ids")

    for id in ids:
        reject_bool(id)


def _built(id: int, row: Mapping[str, object]) -> Component:
    """The component a row holds; InvalidComponent, naming it, when it does not fit."""
    try:
        return Component.from_dict(row, id)
    except InvalidComponent as error:
        msg = f"Component {id} in the components store does not fit: {error}"
        raise InvalidComponent(msg, error.field) from error
