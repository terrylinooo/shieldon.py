"""Denies user agents that contain a listed fragment."""

from collections.abc import Iterable
from typing import final

from shieldon import _php
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.rules.fragments import Fragments
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


@final
class UserAgentRule(DescribedStage):
    """Denies user agents that contain a listed fragment (case-insensitive).

    Fragments are plain text, not regular expressions, so a list entry can
    never break or slow down matching. With ``deny_empty``, a missing or
    blank User-Agent is denied too (2.x strict mode).
    """

    def __init__(self, deny: Iterable[object] = (), deny_empty: bool = False) -> None:
        """Raise ValueError when a fragment is blank."""
        self._deny = Fragments.of(deny, "user agent")
        self._deny_empty = deny_empty

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="user_agent",
            name="User agents",
            description=(
                "Denies requests whose User-Agent contains a listed fragment "
                "(case-insensitive), and an empty one when that is on. Checked in memory."
            ),
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["rules.user_agent."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        user_agent = _php.trim(visitor.user_agent)

        if user_agent == "":
            return (
                Verdict.deny(Reason.USER_AGENT_DENIED, "empty user agent")
                if self._deny_empty
                else None
            )

        match = Fragments.find(user_agent, self._deny)

        return None if match is None else Verdict.deny(Reason.USER_AGENT_DENIED, match)
