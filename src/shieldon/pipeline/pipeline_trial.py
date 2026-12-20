"""A dry run of the pipeline for a sample request."""

from collections.abc import Callable
from typing import TypedDict, final

from shieldon.enums.stage_cost import StageCost
from shieldon.enums.trial_outcome import TrialOutcome
from shieldon.inspection.stage import Stage
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.trial_step import TrialStep


class TrialResult(TypedDict):
    """What a dry run found (``PipelineTrial.run()``).

    The step of every stage in order, the verdict, the stage that gave it
    (None when every stage passed), and the stages skipped before it.
    """

    steps: list[TrialStep]
    verdict: Verdict
    stage: str | None
    skipped: list[str]


@final
class PipelineTrial:
    """A dry run of the pipeline for a sample request, for the Components page's tester.

    Which stage would decide, and why.

    Only the stages checked in memory run (``StageCost.MEMORY``: the IP,
    user agent and header rules, the components built in the panel, and an
    app's stage that says so), since they read the request alone and keep
    nothing. Every other stage is skipped rather than run: it would count
    the sample as a request, store a ban, or look up DNS. The result says
    which were skipped before the decision, as a real request could have
    been decided there.
    """

    __slots__ = ("_build",)

    def __init__(self, build: Callable[[PipelineEntry], Stage]) -> None:
        """``build`` builds the stage of an entry that may run."""
        self._build = build

    def run(self, layout: PipelineLayout, visitor: Visitor) -> TrialResult:
        steps: list[TrialStep] = []
        verdict: Verdict | None = None
        decided_by: str | None = None
        skipped: list[str] = []

        for entry in layout.entries:
            id = entry.id()

            if verdict is not None:
                outcome = TrialOutcome.NOT_REACHED if entry.enabled else TrialOutcome.OFF
                steps.append(TrialStep(id, outcome))
            elif not entry.enabled:
                steps.append(TrialStep(id, TrialOutcome.OFF))
            elif entry.stage.cost is not StageCost.MEMORY:
                steps.append(TrialStep(id, TrialOutcome.SKIPPED))
                skipped.append(id)
            else:
                verdict = self._build(entry).inspect(visitor)

                if verdict is None:
                    steps.append(TrialStep(id, TrialOutcome.PASSED))
                else:
                    steps.append(TrialStep(id, TrialOutcome.DECIDED, verdict))
                    decided_by = id

        return {
            "steps": steps,
            "verdict": Verdict.undecided_allow() if verdict is None else verdict,
            "stage": decided_by,
            "skipped": skipped,
        }
