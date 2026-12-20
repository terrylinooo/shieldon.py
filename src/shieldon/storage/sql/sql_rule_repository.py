"""A RuleRepository in a SQL database."""

import builtins
from collections.abc import Mapping
from datetime import datetime
from typing import Final, final

from shieldon.clock.system_clock import SystemClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.enums.dialect import Dialect
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.rules.rule import Rule
from shieldon.storage.paging import Paging
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.rule_sql import RuleSql

_COLUMNS: Final = (
    "ip",
    "type",
    "reason",
    "created_at",
    "expires_at",
    "attempts",
    "last_attempt_at",
)
_SELECT: Final = ", ".join(_COLUMNS)


@final
class SqlRuleRepository:
    """A ``RuleRepository`` in a SQL database (PHP: PdoRuleRepository).

    ``find()`` is one primary key lookup.
    """

    __slots__ = ("_clock", "_db")

    def __init__(self, db: Database, clock: Clock | None = None) -> None:
        self._db = db
        self._clock: Clock = clock if clock is not None else SystemClock()

    def find(self, ip: str) -> Rule | None:
        rows = self._db.rows(
            f"SELECT {_SELECT} FROM {self._table()} WHERE ip = ? AND {RuleSql.ACTIVE}",
            (ip, self._now()),
        )

        return _rule(rows[0]) if rows else None

    def save(self, rule: Rule) -> None:
        self._db.run(
            self._db.dialect.upsert(self._table(), _COLUMNS, ["ip"], _COLUMNS[1:]),
            (
                rule.ip,
                rule.type.value,
                rule.reason.value,
                Timestamp.of(rule.created_at),
                None if rule.expires_at is None else Timestamp.of(rule.expires_at),
                rule.attempts,
                None if rule.last_attempt_at is None else Timestamp.of(rule.last_attempt_at),
            ),
        )

    def delete(self, ip: str, *types: RuleType) -> bool:
        sql = f"DELETE FROM {self._table()} WHERE ip = ?"
        params: list[str] = [ip]

        if types:
            sql += f" AND type IN ({', '.join('?' for _ in types)})"
            params += [rule_type.value for rule_type in types]

        return self._db.run(sql, params) > 0

    def record_attempt(self, ip: str, within: int, reset_after: int) -> int:
        now = self._now()
        update = RuleSql.record_attempt(self._table())
        params = RuleSql.record_attempt_params(ip, now, within, reset_after)

        if self._db.dialect is Dialect.POSTGRE_SQL:
            return Database.int_of(self._db.value(update + " RETURNING attempts", params))

        def update_and_read() -> object:
            self._db.run(update, params)

            # The update holds the row lock until commit, so this reads its result.
            return self._db.value(
                f"SELECT attempts FROM {self._table()} WHERE ip = ? AND {RuleSql.ACTIVE}",
                (ip, now),
            )

        return Database.int_of(self._db.atomically(update_and_read))

    def escalate(self, ip: str) -> bool:
        return (
            self._db.run(RuleSql.escalate(self._table()), RuleSql.escalate_params(ip, self._now()))
            > 0
        )

    def lift(self, ip: str) -> bool:
        return (
            self._db.run(
                f"DELETE FROM {self._table()} WHERE ip = ? AND type = ? AND {RuleSql.ACTIVE}",
                (ip, RuleType.TEMPORARY_DENY.value, self._now()),
            )
            > 0
        )

    def list(
        self, type: RuleType | None = None, limit: int = 50, offset: int = 0
    ) -> builtins.list[Rule]:
        Paging.check(limit, offset)
        where, params = self._filter(type)

        rows = self._db.rows(
            f"SELECT {_SELECT} FROM {self._table()} WHERE {where}"
            f" ORDER BY created_at DESC, ip ASC LIMIT {int(limit)} OFFSET {int(offset)}",
            params,
        )

        return [_rule(row) for row in rows]

    def count(self, type: RuleType | None = None) -> int:
        where, params = self._filter(type)

        return Database.int_of(
            self._db.value(f"SELECT COUNT(*) FROM {self._table()} WHERE {where}", params)
        )

    def edge_bans(self, manual: bool, limit: int, after: Rule | None = None) -> builtins.list[Rule]:
        Paging.check(limit, 0)
        where, params = self._filter(RuleType.DENY)
        where += " AND reason = ?" if manual else " AND reason <> ? AND expires_at IS NULL"
        params.append(Reason.MANUAL_BAN.value)

        if after is not None:
            where += " AND (created_at < ? OR (created_at = ? AND ip > ?))"
            at = Timestamp.of(after.created_at)
            params += [at, at, after.ip]

        rows = self._db.rows(
            f"SELECT {_SELECT} FROM {self._table()} WHERE {where}"
            f" ORDER BY created_at DESC, ip ASC LIMIT {int(limit)}",
            params,
        )

        return [_rule(row) for row in rows]

    def count_edge_bans(self) -> int:
        where, params = self._filter(RuleType.DENY)
        params.append(Reason.MANUAL_BAN.value)

        return Database.int_of(
            self._db.value(
                f"SELECT COUNT(*) FROM {self._table()} WHERE {where}"
                " AND (reason = ? OR expires_at IS NULL)",
                params,
            )
        )

    def prune(self, cutoff: datetime) -> int:
        return self._db.run(
            f"DELETE FROM {self._table()} WHERE expires_at IS NOT NULL AND expires_at <= ?",
            (Timestamp.of(cutoff),),
        )

    def _filter(self, type: RuleType | None) -> tuple[str, builtins.list[int | str]]:
        if type is None:
            return RuleSql.ACTIVE, [self._now()]

        return f"{RuleSql.ACTIVE} AND type = ?", [self._now(), type.value]

    def _table(self) -> str:
        return self._db.table("rules")

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())


def _rule(row: Mapping[str, object]) -> Rule:
    return Rule(
        _text(row["ip"]),
        RuleType(_text(row["type"])),
        Reason(_text(row["reason"])),
        Timestamp.at(Database.int_of(row["created_at"])),
        _time(row["expires_at"]),
        Database.int_of(row["attempts"]),
        _time(row["last_attempt_at"]),
    )


def _text(value: object) -> str:
    return value if isinstance(value, str) else "" if value is None else str(value)


def _time(value: object) -> datetime | None:
    return None if value is None else Timestamp.at(Database.int_of(value))
