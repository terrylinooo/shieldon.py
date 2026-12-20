"""The SQL of the rule repositories' atomic writes."""

from typing import Final, final

from shieldon.enums.rule_type import RuleType


@final
class RuleSql:
    """The SQL of the rule repositories' atomic writes.

    Shared, as in PHP, so the SQL rule repository and any other built on
    ``Database`` cannot drift apart. Every value is a bound parameter; the
    table name comes already quoted (and prefixed) from the caller.

    Internal to Shieldon: not covered by semantic versioning. An
    architecture test keeps every caller outside ``shieldon.storage.sql``
    out.
    """

    # The condition for a rule that has not expired; binds the current time.
    ACTIVE: Final = "(expires_at IS NULL OR expires_at > ?)"

    @staticmethod
    def record_attempt(table: str) -> str:
        """``RuleRepository.record_attempt()`` in one statement.

        It decides from the stored values so concurrent attempts each count.
        MySQL evaluates SET left to right, so attempts must come before
        last_attempt_at changes. Bind ``record_attempt_params()``.
        """
        # The table name is a quoted identifier from Database.table(); values are bound.
        return f"""UPDATE {table} SET
                attempts = CASE
                    WHEN ? - COALESCE(last_attempt_at, created_at) <= ? THEN attempts + 1
                    WHEN ? - COALESCE(last_attempt_at, created_at) > ? THEN 0
                    ELSE attempts
                END,
                last_attempt_at = ?
            WHERE ip = ? AND {RuleSql.ACTIVE}"""

    @staticmethod
    def record_attempt_params(
        ip: str, now: int, within: int, reset_after: int
    ) -> tuple[int | str, ...]:
        return (now, within, now, reset_after, now, ip, now)

    @staticmethod
    def escalate(table: str) -> str:
        """``RuleRepository.escalate()``: the active temporary ban becomes ``Rule.escalated()``.

        Nothing else changes, in one conditional statement. Bind
        ``escalate_params()``.
        """
        return (
            f"UPDATE {table} SET type = ?, expires_at = NULL, created_at = ?, attempts = 0, "
            f"last_attempt_at = ?\n            WHERE ip = ? AND type = ? AND {RuleSql.ACTIVE}"
        )

    @staticmethod
    def escalate_params(ip: str, now: int) -> tuple[int | str, ...]:
        return (RuleType.DENY.value, now, now, ip, RuleType.TEMPORARY_DENY.value, now)
