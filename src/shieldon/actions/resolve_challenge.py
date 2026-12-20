"""A challenged visitor answers the CAPTCHA."""

from collections.abc import Mapping
from typing import final

from shieldon.captcha.captcha_interface import CaptchaInterface
from shieldon.contracts.event_dispatcher import EventDispatcherInterface
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.challenge_outcome import ChallengeOutcome
from shieldon.enums.rule_type import RuleType
from shieldon.events.captcha_passed import CaptchaPassed
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.visitor import Visitor


@final
class ResolveChallenge:
    """A challenged visitor answers the CAPTCHA (2.x: ``captchaResponse()`` and ``unban()``).

    When the CAPTCHA is solved, the visitor's temporary ban is lifted and
    every Resettable stage forgets what it counted for them, so the next
    request goes through instead of tripping the same filter window again.
    A permanent ban is never lifted: such a visitor gets DENIED without the
    CAPTCHA being checked, which also spares the provider a request.

    Cost: one rule lookup, the CAPTCHA check, and on success one conditional
    delete and one counter delete per reset window.
    """

    __slots__ = ("_events", "_pipeline", "_rules")

    def __init__(
        self,
        rules: RuleRepository,
        pipeline: InspectionPipeline,
        events: EventDispatcherInterface | None = None,
    ) -> None:
        self._rules = rules
        self._pipeline = pipeline
        self._events = events

    def __call__(
        self, visitor: Visitor, captcha: CaptchaInterface, input: Mapping[str, object]
    ) -> ChallengeOutcome:
        """Check ``input``, the parsed request body of the challenge form, with ``captcha``."""
        rule = self._rules.find(visitor.ip)
        if rule is not None and rule.type is RuleType.DENY:
            return ChallengeOutcome.DENIED

        if not captcha.verify(visitor, input):
            return ChallengeOutcome.FAILED

        # lift() only deletes a temporary ban that is still stored: a ban
        # escalated since find() stays, and the next request is denied.
        lifted = self._rules.lift(visitor.ip)
        self._pipeline.reset(visitor)
        if self._events is not None:
            self._events.dispatch(CaptchaPassed(visitor, lifted))

        return ChallengeOutcome.PASSED
