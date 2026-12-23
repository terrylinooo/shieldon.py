"""A ComponentRepository in a SQL database."""

import hashlib
import json
from collections.abc import Sequence
from typing import final

from shieldon import _php
from shieldon.clock.system_clock import SystemClock
from shieldon.clock.timestamp import Timestamp, reject_bool
from shieldon.components.component import Component
from shieldon.components.invalid_component import InvalidComponent
from shieldon.contracts.clock import Clock
from shieldon.storage.sql.database import Database


@final
class SqlComponentRepository:
    """A ``ComponentRepository`` in a SQL database: the ``components`` table, one row each.

    PHP: the Laravel package's ComponentStore, on the same table
    (``shieldon_components``: a name, a description, whether all or any
    condition must hold, the action, the conditions as JSON, and the times
    as Unix seconds). Where each runs in the pipeline, and whether it is
    on, are the settings ``pipeline.order`` and ``pipeline.disabled``.

    Every read reads the table, with no cache: the firewall reads the
    components switched on (``only()``, those rows alone) on each request
    while any is, so a change is in force on the next one. A row
    edited by hand that does not fit is refused, naming it, when it is
    asked for; ``survey()`` lists it instead, so the panel can delete it.
    """

    __slots__ = ("_clock", "_db")

    def __init__(self, db: Database, clock: Clock | None = None) -> None:
        self._db = db
        self._clock = clock if clock is not None else SystemClock()

    def all(self) -> list[Component]:
        return [_built(id, row) for id, row in self._read().items()]

    def only(self, ids: Sequence[int]) -> list[Component]:
        _php.refuse_one_string(ids, "The ids")

        for id in ids:
            reject_bool(id)

        wanted = sorted(set(ids))

        if not wanted:
            return []

        # Only the rows asked for: the firewall reads them on every request.
        rows = self._read(wanted if all(type(id) is int for id in wanted) else None)

        return [_built(id, rows[id]) for id in wanted if id in rows]

    def survey(self) -> tuple[list[Component], dict[int, str]]:
        components: list[Component] = []
        broken: dict[int, str] = {}

        for id, row in self._read().items():
            try:
                components.append(_built(id, row))
            except InvalidComponent as error:
                broken[id] = str(error)

        return components, broken

    def find(self, id: int) -> Component | None:
        found = self.only([id])

        return found[0] if found else None

    def add(self, component: Component) -> Component:
        now = Timestamp.of(self._clock.now())
        name, description, match, action, conditions = _columns(component)

        def write() -> int:
            self._db.run(
                f"INSERT INTO {self._table()} (name, description, {self._match()}, action, "
                "conditions, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, description, match, action, conditions, now, now),
            )

            return Database.int_of(self._db.value(f"SELECT MAX(id) FROM {self._table()}"))

        return component.with_id(self._db.atomically(write))

    def update(self, component: Component) -> bool:
        if component.id is None:
            return False

        name, description, match, action, conditions = _columns(component)
        changed = self._db.run(
            f"UPDATE {self._table()} SET name = ?, description = ?, {self._match()} = ?, "
            "action = ?, conditions = ?, updated_at = ? WHERE id = ?",
            (
                name,
                description,
                match,
                action,
                conditions,
                Timestamp.of(self._clock.now()),
                component.id,
            ),
        )

        return changed > 0

    def delete(self, id: int) -> bool:
        reject_bool(id)

        return self._db.run(f"DELETE FROM {self._table()} WHERE id = ?", (id,)) > 0

    def count(self) -> int:
        return Database.int_of(self._db.value(f"SELECT COUNT(*) FROM {self._table()}"))

    def version(self) -> str:
        rows = {str(id): row for id, row in self._read().items()}
        text = json.dumps(rows, sort_keys=True, ensure_ascii=False, default=repr)

        return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:32]

    def _read(self, ids: Sequence[int] | None = None) -> dict[int, dict[str, object]]:
        """The rows by id (those of ``ids``, or all), in the order of their ids, decoded."""
        rows: dict[int, dict[str, object]] = {}
        where = "" if ids is None else f" WHERE id IN ({', '.join('?' * len(ids))})"
        sql = (
            f"SELECT id, name, description, {self._match()} AS match_all, action, conditions "
            f"FROM {self._table()}{where} ORDER BY id"
        )

        for row in self._db.rows(sql, () if ids is None else ids):
            conditions = row["conditions"]

            try:
                decoded = json.loads(conditions) if isinstance(conditions, str) else None
            except ValueError:
                decoded = None

            rows[Database.int_of(row["id"])] = {
                "name": row["name"],
                "description": row["description"],
                "match": row["match_all"],
                "action": row["action"],
                "conditions": decoded,
            }

        return rows

    def _match(self) -> str:
        # MATCH is a reserved word in MySQL.
        return self._db.dialect.quote("match")

    def _table(self) -> str:
        return self._db.table("components")


def _columns(component: Component) -> tuple[str, str, str, str, str]:
    data = component.to_dict()
    conditions = json.dumps(data["conditions"], ensure_ascii=False, separators=(",", ":"))

    return data["name"], data["description"], data["match"], data["action"], conditions


def _built(id: int, row: dict[str, object]) -> Component:
    """The component a row holds; InvalidComponent, naming it, when it does not fit."""
    try:
        return Component.from_dict(row, id)
    except InvalidComponent as error:
        msg = f"Component {id} in the components table does not fit: {error}"
        raise InvalidComponent(msg, error.field) from error
