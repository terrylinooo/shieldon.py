"""An AccountStore in a SQL database."""

import json
from typing import Final, final

from shieldon.access.permissions import Permissions
from shieldon.contracts.sql_connection import SqlValue
from shieldon.enums.role import Role
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.new_account import NewAccount
from shieldon.panel.accounts.two_factor_record import TwoFactorRecord
from shieldon.panel.storage.panel_schema import PANEL_TABLES
from shieldon.storage.sql.database import Database

_COLUMNS: Final = (
    "id, username, name, role, permissions, two_factor_confirmed_at, "
    "last_login_at, last_login_ip, created_at"
)


@final
class SqlAccountStore:
    """An ``AccountStore`` in a SQL database: the ``panel_users`` table of ``PanelSchema``.

    On ``sqlite3.connect(path)`` it is the file-backed store. Permissions
    and recovery-code hashes are JSON lists.
    """

    __slots__ = ("_db",)

    def __init__(self, db: Database) -> None:
        self._db = db

    def find(self, account_id: int) -> Account | None:
        return self._first(f"SELECT {_COLUMNS} FROM {self._table()} WHERE id = ?", (account_id,))

    def find_by_username(self, username: str) -> Account | None:
        return self._first(
            f"SELECT {_COLUMNS} FROM {self._table()} WHERE username = ?", (username.lower(),)
        )

    def all(self) -> list[Account]:
        rows = self._db.rows(f"SELECT {_COLUMNS} FROM {self._table()} ORDER BY username")

        return [_account(row) for row in rows]

    def owners(self) -> int:
        return Database.int_of(
            self._db.value(
                f"SELECT COUNT(*) FROM {self._table()} WHERE role = ?", (Role.OWNER.value,)
            )
        )

    def insert(self, account: NewAccount, now: int) -> int:
        username = account.username.lower()

        def write() -> int:
            if self._db.value(f"SELECT id FROM {self._table()} WHERE username = ?", (username,)):
                msg = f'The username "{username}" is taken.'
                raise ValueError(msg)

            self._db.run(
                f"INSERT INTO {self._table()} (username, name, password, role, permissions, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    username,
                    account.name,
                    account.password,
                    account.role.value,
                    _json(account.permissions.to_list()),
                    now,
                    now,
                ),
            )

            return Database.int_of(
                self._db.value(f"SELECT id FROM {self._table()} WHERE username = ?", (username,))
            )

        return self._db.atomically(write)

    def update(
        self, account_id: int, name: str, role: Role, permissions: Permissions, now: int
    ) -> None:
        self._db.run(
            f"UPDATE {self._table()} SET name = ?, role = ?, permissions = ?, updated_at = ? "
            "WHERE id = ?",
            (name, role.value, _json(permissions.to_list()), now, account_id),
        )

    def delete(self, account_id: int) -> None:
        self._db.run(f"DELETE FROM {self._table()} WHERE id = ?", (account_id,))

    def password(self, account_id: int) -> str | None:
        value = self._db.value(f"SELECT password FROM {self._table()} WHERE id = ?", (account_id,))

        return value if isinstance(value, str) else None

    def set_password(self, account_id: int, hashed: str, now: int) -> None:
        self._db.run(
            f"UPDATE {self._table()} SET password = ?, updated_at = ? WHERE id = ?",
            (hashed, now, account_id),
        )

    def two_factor(self, account_id: int) -> TwoFactorRecord:
        rows = self._db.rows(
            "SELECT two_factor_secret, two_factor_confirmed_at, two_factor_recovery_codes, "
            f"two_factor_last_step FROM {self._table()} WHERE id = ?",
            (account_id,),
        )

        if not rows:
            return TwoFactorRecord()

        row = rows[0]
        secret = row["two_factor_secret"]

        return TwoFactorRecord(
            secret=secret if isinstance(secret, str) else None,
            confirmed_at=_nullable_int(row["two_factor_confirmed_at"]),
            recovery=_strings(row["two_factor_recovery_codes"]),
            last_step=_nullable_int(row["two_factor_last_step"]),
        )

    def set_two_factor(self, account_id: int, record: TwoFactorRecord, now: int) -> None:
        self._db.run(
            f"UPDATE {self._table()} SET two_factor_secret = ?, two_factor_confirmed_at = ?, "
            "two_factor_recovery_codes = ?, two_factor_last_step = ?, updated_at = ? "
            "WHERE id = ?",
            (
                record.secret,
                record.confirmed_at,
                _codes(record.recovery),
                record.last_step,
                now,
                account_id,
            ),
        )

    def use_step(self, account_id: int, step: int) -> bool:
        changed = self._db.run(
            f"UPDATE {self._table()} SET two_factor_last_step = ? WHERE id = ? "
            "AND (two_factor_last_step IS NULL OR two_factor_last_step < ?)",
            (step, account_id, step),
        )

        return changed == 1

    def swap_recovery(
        self, account_id: int, before: tuple[str, ...], after: tuple[str, ...]
    ) -> bool:
        table = self._table()
        sql = f"UPDATE {table} SET two_factor_recovery_codes = ? WHERE id = ? AND "

        def swap() -> bool:
            # The stored hashes are compared as a list, not as text: another
            # port writes the same list in its own JSON spacing. The update
            # still requires the text read here, so a code used meanwhile
            # (by another request or server) makes it change nothing.
            stored = self._db.value(
                f"SELECT two_factor_recovery_codes FROM {table} WHERE id = ?", (account_id,)
            )

            if _strings(stored) != before:
                return False

            if isinstance(stored, str):
                changed = self._db.run(
                    sql + "two_factor_recovery_codes = ?", (_codes(after), account_id, stored)
                )
            else:
                changed = self._db.run(
                    sql + "two_factor_recovery_codes IS NULL", (_codes(after), account_id)
                )

            return changed == 1

        return self._db.atomically(swap)

    def record_login(self, account_id: int, now: int, ip: str | None) -> None:
        self._db.run(
            f"UPDATE {self._table()} SET last_login_at = ?, last_login_ip = ? WHERE id = ?",
            (now, ip, account_id),
        )

    def _first(self, sql: str, params: tuple[SqlValue, ...]) -> Account | None:
        rows = self._db.rows(sql, params)

        return _account(rows[0]) if rows else None

    def _table(self) -> str:
        return self._db.table("panel_users", PANEL_TABLES)


def _account(row: dict[str, object]) -> Account:
    role = Role(str(row["role"])) if str(row["role"]) in Role else Role.VIEWER
    permissions = json.loads(str(row["permissions"]))

    return Account(
        id=Database.int_of(row["id"]),
        username=str(row["username"]),
        name=str(row["name"]),
        role=role,
        permissions=role.grant(
            Permissions.lenient(permissions if isinstance(permissions, list) else [])
        ),
        two_factor=row["two_factor_confirmed_at"] is not None,
        last_login_at=_nullable_int(row["last_login_at"]),
        last_login_ip=None if row["last_login_ip"] is None else str(row["last_login_ip"]),
        created_at=Database.int_of(row["created_at"]),
    )


def _codes(codes: tuple[str, ...]) -> str | None:
    """The recovery codes' hashes as stored: a JSON list, or NULL for none."""
    return _json(list(codes)) if codes else None


def _json(value: list[str]) -> str:
    """Compact JSON, as the TypeScript and Go ports write it."""
    return json.dumps(value, separators=(",", ":"))


def _nullable_int(value: object) -> int | None:
    return None if value is None else Database.int_of(value)


def _strings(value: object) -> tuple[str, ...]:
    decoded = json.loads(value) if isinstance(value, str) else []

    return (
        tuple(item for item in decoded if isinstance(item, str))
        if isinstance(decoded, list)
        else ()
    )
