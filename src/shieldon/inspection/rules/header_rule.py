"""Denies requests by their headers."""

from collections.abc import Iterable, Mapping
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
class HeaderRule(DescribedStage):
    """Denies requests by their headers.

    - ``deny`` maps a header name to fragments (or one fragment); a header
      containing one of them (case-insensitive) is denied.
    - ``require`` lists headers every browser sends, such as Accept,
      Accept-Language and Accept-Encoding (2.x strict mode); a request that
      lacks one of them, or sends it blank, is denied.
    """

    def __init__(
        self,
        deny: Mapping[object, str | Iterable[object]] | None = None,
        require: Iterable[object] = (),
    ) -> None:
        """Raise ValueError when a header name or fragment is blank."""
        # Lower-cased header name => fragments.
        self._deny: dict[str, tuple[str, ...]] = {
            _name(name): Fragments.of(
                [fragments] if isinstance(fragments, str) else fragments, "header"
            )
            for name, fragments in (deny or {}).items()
        }
        # Lower-cased header names.
        self._require = tuple(_name(name) for name in require)

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="header",
            name="Headers",
            description=(
                "Denies a request when a header on the deny list contains one of its strings, "
                "or a required header is missing or blank. Header names and strings are "
                "compared without regard to letter case, and a string matches anywhere in the "
                "value, as plain text. Both lists are empty by default. Checked in memory."
            ),
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["rules.header."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        for name, fragments in self._deny.items():
            value = visitor.header(name)

            if value is not None and Fragments.find(value, fragments) is not None:
                return Verdict.deny(Reason.HEADER_DENIED, name)

        for name in self._require:
            if _php.trim(visitor.header(name) or "") == "":
                return Verdict.deny(Reason.HEADER_DENIED, "missing " + name)

        return None


def _name(name: object) -> str:
    if not isinstance(name, str) or _php.trim(name) == "":
        msg = "Header names must be non-blank strings."
        raise ValueError(msg)

    return _php.lower(_php.trim(name))
