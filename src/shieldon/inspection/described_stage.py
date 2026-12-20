"""A stage that says what it is."""

from typing import Protocol

from shieldon.inspection.stage import Stage
from shieldon.inspection.stage_description import StageDescription


class DescribedStage(Stage, Protocol):
    """A stage that says what it is.

    So the panel's Rule components page can show it with a name and an
    explanation, and the order judge (OrderJudge) can check where it
    stands. Optional: a plain Stage still runs and shows, under its class
    name, but the judge knows nothing about it.

    ``describe()`` is a classmethod on purpose: the page describes a stage
    that is switched off without building it, so a stage that is off never
    runs its constructor, and a stage whose options are broken cannot break
    the page. The id is how the stored order and the switch remember the
    stage, so keep it once released: a new id is a new stage, placed where
    the configuration puts it and switched on.

    What the description promises is relied on:

    - verdicts: every action ``inspect()`` can return. The judge reads them
      (a stage that can allow is held to coming before the filters and
      after the stored rules), so leaving one out hides a problem.
    - cost: ``StageCost.MEMORY`` promises that ``inspect()`` reads the
      request only and has no side effect (no store, no counter, no
      network), because the panel's dry run then runs it on a made-up
      request. Say DATABASE, COUNTERS or DNS for anything else; the dry run
      skips it.
    - translations: Shieldon's own stages are translated in the panel's
      language files; a stage of an app's or a package's gives its name and
      description in other languages here, by locale ("zh_TW"), and the
      page falls back to name and description.

    ::

        @final
        class CountryRule(DescribedStage):
            @classmethod
            def describe(cls) -> StageDescription:
                return StageDescription(
                    id="country",
                    name="Countries",
                    description="Denies requests from the countries listed in the settings.",
                    kind=StageKind.RULE,
                    verdicts=[Action.DENY],
                    cost=StageCost.MEMORY,
                )

            def inspect(self, visitor: Visitor) -> Verdict | None: ...
    """

    @classmethod
    def describe(cls) -> StageDescription: ...
