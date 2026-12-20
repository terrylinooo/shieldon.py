"""Stored allow and deny decisions, one per IP address."""

import builtins
from datetime import datetime
from typing import Protocol

from shieldon.enums.rule_type import RuleType
from shieldon.rules.rule import Rule


class RuleRepository(Protocol):
    """Stored allow and deny decisions, one per IP address (2.x rule table).

    IP addresses are passed in canonical form (``IpAddress.canonical()``, as
    ``Visitor.ip`` and ``Rule.ip`` hold them). A rule whose expiry has passed
    is treated as missing by every method except ``prune()``, which deletes
    it. Implementations read the current time from their Clock.
    """

    def find(self, ip: str) -> Rule | None:
        """The active rule for an IP address, or None when there is none."""

    def save(self, rule: Rule) -> None:
        """Store a rule, replacing any rule for the same IP address."""

    def delete(self, ip: str, *types: RuleType) -> bool:
        """Delete the rule for an IP address, active or expired. Return whether there was one.

        Given ``types``, the rule is deleted only when it is of one of them,
        in the same write: an action that read a ban never deletes an allow
        saved since, and the other way round.
        """

    def record_attempt(self, ip: str, within: int, reset_after: int) -> int:
        """Count one more request from a visitor covered by an active rule, atomically.

        Returns the new attempt count. The count goes up by one when the
        previous attempt (or, before the first, the rule's creation) was at
        most ``within`` seconds ago, drops to zero when it was more than
        ``reset_after`` seconds ago, and stays the same in between. Either
        way the attempt time becomes now. Returns zero and changes nothing
        when there is no active rule.
        """

    def escalate(self, ip: str) -> bool:
        """Turn the active temporary ban of an IP address into a permanent one.

        ``Rule.escalated()`` at the current time, in one conditional write.
        Returns False and changes nothing when the address has no active
        temporary ban, for instance because it was lifted or replaced since
        it was read: a rule saved meanwhile is never overwritten.
        """

    def lift(self, ip: str) -> bool:
        """Delete the active temporary ban of an IP address, as passing a challenge does.

        In one conditional write. Returns False and changes nothing when the
        address has no active temporary ban: a permanent ban or an allow
        saved since the ban was read is never deleted.
        """

    def list(
        self, type: RuleType | None = None, limit: int = 50, offset: int = 0
    ) -> builtins.list[Rule]:
        """Active rules, newest first, optionally of one type."""

    def count(self, type: RuleType | None = None) -> int:
        """The number of active rules, optionally of one type."""

    def edge_bans(self, manual: bool, limit: int, after: Rule | None = None) -> builtins.list[Rule]:
        """Active bans the edge firewalls get, newest first (as ``list()``).

        With ``manual``, the DENY rules with ``Reason.MANUAL_BAN``, whatever
        their expiry; without, the other DENY rules that never expire. A ban
        a stage asked for with an expiry is in neither, so reading these
        scales with what is pushed, not with every automatic ban. Pages go
        by key: ``after`` is the last rule of the previous page, so rules
        saved or deleted meanwhile neither repeat nor skip one.
        """

    def count_edge_bans(self) -> int:
        """The number of rules ``edge_bans()`` gives, both kinds."""

    def prune(self, cutoff: datetime) -> int:
        """Delete every rule that expired at or before ``cutoff``, usually the current time.

        Returns how many were deleted. Meant for a scheduled clean-up, not
        the request path.
        """
