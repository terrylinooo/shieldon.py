"""A DB-API connection that answers from a script, for the SQL of other dialects."""

from collections.abc import Callable, Sequence
from typing import final

from shieldon.contracts.sql_connection import SqlParams

type Answer = list[dict[str, object]] | int
type Responder = Callable[[str, SqlParams], Answer]


def _nothing(sql: str, params: SqlParams) -> Answer:
    return 0


@final
class ScriptedCursor:
    def __init__(self, connection: "ScriptedConnection") -> None:
        self._connection = connection
        self._rows: list[tuple[object, ...]] = []
        self.description: Sequence[Sequence[object]] | None = None
        self.rowcount = -1

    def execute(self, operation: str, parameters: SqlParams, /) -> object:
        self._connection.executed.append((operation, parameters))
        answer = self._connection.respond(operation, parameters)

        if isinstance(answer, int):
            self.rowcount = answer
            return self

        names = list(answer[0]) if answer else []
        self.description = [(name, None, None, None, None, None, None) for name in names]
        self._rows = [tuple(row[name] for name in names) for row in answer]
        self.rowcount = len(answer)

        return self

    def fetchall(self) -> list[tuple[object, ...]]:
        return self._rows

    def close(self) -> None:
        self._connection.closed_cursors += 1


class ScriptedConnection:
    """Records each statement, and answers it with ``respond(sql, params)``.

    An answer is a list of rows, each a dict by column name, or a row
    count. Commits and rollbacks are counted.
    """

    def __init__(self, respond: Responder = _nothing) -> None:
        self.respond = respond
        self.executed: list[tuple[str, SqlParams]] = []
        self.commits = 0
        self.rollbacks = 0
        self.closed_cursors = 0

    def cursor(self) -> ScriptedCursor:
        return ScriptedCursor(self)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def statements(self) -> list[str]:
        return [sql for sql, _ in self.executed]
