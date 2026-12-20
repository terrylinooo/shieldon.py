"""A RuleRepository that lives in the current process."""

import builtins
import threading
from datetime import datetime
from typing import final

from shieldon.clock.system_clock import SystemClock
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.rules.rule import Rule
from shieldon.storage.paging import Paging


@final
class InMemoryRuleRepository:
    """A ``RuleRepository`` that lives in the current process.

    Meant for tests; rules are lost when the process ends. Every method
    holds a lock, so the threads of one process can share it and
    ``record_attempt()`` and ``escalate()`` stay atomic.
    """

    def __init__(self, clock: Clock | None = None) -> None:
        self._clock: Clock = clock if clock is not None else SystemClock()
        self._rules: dict[str, Rule] = {}
        # Reentrant: record_attempt(), escalate() and lift() call find().
        self._lock = threading.RLock()

    def find(self, ip: str) -> Rule | None:
        with self._lock:
            rule = self._rules.get(ip)

            return rule if rule is not None and rule.is_active_at(self._clock.now()) else None

    def save(self, rule: Rule) -> None:
        with self._lock:
            self._rules[rule.ip] = rule

    def delete(self, ip: str, *types: RuleType) -> bool:
        with self._lock:
            rule = self._rules.get(ip)

            if rule is None or (types and rule.type not in types):
                return False

            del self._rules[ip]

            return True

    def record_attempt(self, ip: str, within: int, reset_after: int) -> int:
        with self._lock:
            rule = self.find(ip)

            if rule is None:
                return 0

            rule = rule.after_attempt(self._clock.now(), within, reset_after)
            self._rules[ip] = rule

            return rule.attempts

    def escalate(self, ip: str) -> bool:
        with self._lock:
            rule = self.find(ip)

            if rule is None or rule.type is not RuleType.TEMPORARY_DENY:
                return False

            self._rules[ip] = rule.escalated(self._clock.now())

            return True

    def lift(self, ip: str) -> bool:
        with self._lock:
            rule = self.find(ip)

            if rule is None or rule.type is not RuleType.TEMPORARY_DENY:
                return False

            del self._rules[ip]

            return True

    def list(
        self, type: RuleType | None = None, limit: int = 50, offset: int = 0
    ) -> builtins.list[Rule]:
        with self._lock:
            Paging.check(limit, offset)

            return _newest_first(self._active(type))[offset : offset + limit]

    def count(self, type: RuleType | None = None) -> int:
        with self._lock:
            return len(self._active(type))

    def edge_bans(self, manual: bool, limit: int, after: Rule | None = None) -> builtins.list[Rule]:
        with self._lock:
            Paging.check(limit, 0)

            rules = [
                rule
                for rule in self._active(RuleType.DENY)
                if (rule.reason is Reason.MANUAL_BAN) == manual
                and (manual or rule.expires_at is None)
                and (after is None or _key(after, rule.ip) > _key(rule, after.ip))
            ]

            return _newest_first(rules)[:limit]

    def count_edge_bans(self) -> int:
        with self._lock:
            return sum(
                1
                for rule in self._active(RuleType.DENY)
                if rule.reason is Reason.MANUAL_BAN or rule.expires_at is None
            )

    def prune(self, cutoff: datetime) -> int:
        with self._lock:
            before = len(self._rules)
            self._rules = {
                ip: rule for ip, rule in self._rules.items() if rule.is_active_at(cutoff)
            }

            return before - len(self._rules)

    def _active(self, type: RuleType | None) -> builtins.list[Rule]:
        now = self._clock.now()

        return [
            rule
            for rule in self._rules.values()
            if rule.is_active_at(now) and (type is None or rule.type is type)
        ]


def _key(rule: Rule, ip: str) -> tuple[int, str]:
    return Timestamp.of(rule.created_at), ip


def _newest_first(rules: list[Rule]) -> list[Rule]:
    """Newest first, then by address, as every store orders them."""
    return sorted(rules, key=lambda rule: (-Timestamp.of(rule.created_at), rule.ip))
