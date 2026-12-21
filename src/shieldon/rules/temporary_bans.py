"""Bans challenged visitors for a while."""

from typing import final

from shieldon import _php
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.action import Action
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.rules.rule import Rule


@final
class TemporaryBans:
    """Bans challenged visitors for a while, as 2.x did when a filter tripped.

    Without it a challenge lasts only as long as the filter window that
    tripped (a second, a minute). With it the visitor stays challenged until
    the ban expires or they pass the challenge, and RuleListRule can
    escalate the ban when they keep hammering.

    A visitor that already has an active rule keeps it: a temporarily banned
    visitor is challenged by RuleListRule itself, and its ban must not be
    extended or its attempt count reset by being saved again.

    The lookup and the save are two statements, not one atomic insert. Two
    challenged requests from the same visitor at the same moment may both
    save a ban, the later one restarting it; and a rule stored for the
    visitor in between (an admin's allow, say) can be replaced by the ban.
    Both need a challenge and a rule change within the same instant, and
    cost at most one ban too many or a rule to store again.
    """

    __slots__ = ("_clock", "_rules", "_seconds")

    def __init__(self, rules: RuleRepository, clock: Clock, seconds: int = 3600) -> None:
        """Raise ValueError when ``seconds`` is below one."""
        if seconds < 1:
            msg = f"A temporary ban must last at least one second, {seconds} given."
            raise ValueError(msg)

        self._rules = rules
        self._clock = clock
        self._seconds = seconds

    def ban(self, visitor: Visitor, verdict: Verdict) -> Rule | None:
        """Ban the visitor when the verdict challenges them.

        Return the new ban, or None when none was stored. A challenge from a
        stored rule (RuleListRule) costs nothing; any other costs one
        lookup, and one write for a visitor not banned yet.
        """
        if verdict.action is not Action.CHALLENGE or verdict.reason is None:
            return None

        if RuleListRule.STORED_RULE in verdict.context or self._rules.find(visitor.ip) is not None:
            return None

        now = self._clock.now()
        ban = Rule.temporary_deny(
            visitor.ip, verdict.reason, now, Timestamp.plus(now, self._seconds)
        )
        self._rules.save(ban)

        return ban

    def announce(self, verdict: Verdict, ban: Rule) -> Verdict:
        """The verdict for a visitor just banned.

        The ban outlasts the filter window that tripped, so ``retry_after``
        becomes the ban's length (or stays the window's, when that is
        longer): the visitor and a client honouring Retry-After learn when
        the challenge really ends.
        """
        window = verdict.context.get("retry_after", 0)
        left = ban.seconds_left(self._clock.now())

        return verdict.with_context(
            {
                "retry_after": max(
                    window if _php.is_int(window) else 0,
                    self._seconds if left is None else left,
                )
            }
        )
