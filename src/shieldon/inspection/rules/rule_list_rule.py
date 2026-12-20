"""Applies the rules stored in a RuleRepository."""

from typing import ClassVar, final

from shieldon.contracts.clock import Clock
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.rules.escalation import Escalation
from shieldon.rules.rule import Rule


@final
class RuleListRule(DescribedStage):
    """Applies the rules stored in a RuleRepository (2.x rule table).

    Manual allows and bans, and the temporary bans of challenged visitors.
    An allowed IP skips every later stage. A banned IP is denied. A
    temporarily banned IP is challenged; with an Escalation, each request it
    sends while banned counts as an attempt, and enough attempts in quick
    succession turn the ban permanent (2.x "failed attempts in a row").
    Without one, the default as in 2.x, a temporary ban never escalates.

    Cost: one primary key lookup per request, plus one write per request
    from a temporarily banned visitor when escalation is on. Context:
    ``retry_after`` (seconds) for bans that expire, and STORED_RULE on every
    deny and challenge, so TemporaryBans knows the visitor already has a
    rule without looking it up again.
    """

    # The context key holding the RuleType value of the stored rule that
    # gave the verdict. Internal: not meant to be shown to visitors. Only
    # this stage sets it. TemporaryBans skips any verdict carrying it, on the
    # promise that the visitor already has a rule, so a stage that sets it
    # without one would let its visitors go unbanned.
    STORED_RULE: ClassVar[str] = "stored_rule"

    # The context key holding the attempt count on the verdict of a request
    # that turned a temporary ban permanent, so the Firewall can announce the
    # escalation. Internal, like STORED_RULE.
    ESCALATED: ClassVar[str] = "escalated_after"

    def __init__(
        self, rules: RuleRepository, clock: Clock, escalation: Escalation | None = None
    ) -> None:
        self._rules = rules
        self._clock = clock
        self._escalation = escalation

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="rule_list",
            name="Stored rules",
            description=(
                "Applies the allows and bans stored in the database: those made on the Rules "
                "page, with the API or the ban command, and the temporary bans of challenged "
                "visitors. An allowed address skips every later stage, a banned one is denied, "
                "and a temporarily banned one is challenged until the ban ends or it passes the "
                "CAPTCHA. One database lookup per request."
            ),
            kind=StageKind.RULE,
            verdicts=[Action.ALLOW, Action.DENY, Action.CHALLENGE],
            cost=StageCost.DATABASE,
            settings=["bans."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        rule = self._rules.find(visitor.ip)

        if rule is None:
            return None

        match rule.type:
            case RuleType.ALLOW:
                return Verdict.allow(Reason.IP_ALLOWED, "rule list")
            case RuleType.DENY:
                return Verdict.deny(rule.reason, "rule list", self._context(rule))
            case RuleType.TEMPORARY_DENY:
                return self._temporary_deny(rule)

    def _temporary_deny(self, rule: Rule) -> Verdict:
        if self._escalation is not None:
            attempts = self._rules.record_attempt(
                rule.ip, self._escalation.within, self._escalation.reset_after
            )

            # escalate() only turns a temporary ban that is still stored into
            # a permanent one: a rule lifted or replaced since find() stays as
            # it is, and this request is only challenged.
            if attempts >= self._escalation.attempts and self._rules.escalate(rule.ip):
                return Verdict.deny(
                    rule.reason,
                    f"rule list, escalated after {attempts} attempts",
                    {self.STORED_RULE: RuleType.DENY.value, self.ESCALATED: attempts},
                )

        return Verdict.challenge(rule.reason, "rule list", self._context(rule))

    def _context(self, rule: Rule) -> dict[str, int | str]:
        seconds = rule.seconds_left(self._clock.now())
        context: dict[str, int | str] = {} if seconds is None else {"retry_after": seconds}
        context[self.STORED_RULE] = rule.type.value

        return context
