"""A RuleRepository that counts the rules read through it."""

import builtins
from datetime import datetime
from typing import final

from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.rule_type import RuleType
from shieldon.rules.rule import Rule


@final
class ReadCountingRules:
    """A RuleRepository that counts the rules ``edge_bans()`` and ``list()`` hand out."""

    def __init__(self, inner: RuleRepository) -> None:
        self.read = 0
        self.listed = 0
        self._inner = inner

    def find(self, ip: str) -> Rule | None:
        return self._inner.find(ip)

    def save(self, rule: Rule) -> None:
        self._inner.save(rule)

    def delete(self, ip: str, *types: RuleType) -> bool:
        return self._inner.delete(ip, *types)

    def record_attempt(self, ip: str, within: int, reset_after: int) -> int:
        return self._inner.record_attempt(ip, within, reset_after)

    def escalate(self, ip: str) -> bool:
        return self._inner.escalate(ip)

    def lift(self, ip: str) -> bool:
        return self._inner.lift(ip)

    def list(
        self, type: RuleType | None = None, limit: int = 50, offset: int = 0
    ) -> builtins.list[Rule]:
        rules = self._inner.list(type, limit, offset)
        self.listed += len(rules)
        return rules

    def count(self, type: RuleType | None = None) -> int:
        return self._inner.count(type)

    def edge_bans(self, manual: bool, limit: int, after: Rule | None = None) -> builtins.list[Rule]:
        rules = self._inner.edge_bans(manual, limit, after)
        self.read += len(rules)
        return rules

    def count_edge_bans(self) -> int:
        return self._inner.count_edge_bans()

    def prune(self, cutoff: datetime) -> int:
        return self._inner.prune(cutoff)
