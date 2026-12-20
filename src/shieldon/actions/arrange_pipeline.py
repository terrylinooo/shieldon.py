"""An administrator puts the stages of the pipeline in another order or switches some on or off."""

from collections.abc import Sequence
from typing import final

from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.order_finding import OrderFinding
from shieldon.pipeline.order_judge import OrderJudge
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.pipeline_refused import PipelineRefused


@final
class ArrangePipeline:
    """An administrator rearranges the pipeline (the panel's Rule components page).

    The new layout is judged first (OrderJudge): an order with an error is
    refused and nothing is stored. Otherwise only what differs from the
    configuration is stored, through UpdateSettings
    (``PipelineLayout.to_settings()``: the order when it moved, the stages
    switched on or off against the configuration), so every server reads it
    from the next request on and the configuration still decides everything
    else.
    """

    __slots__ = ("_judge", "_settings")

    def __init__(self, settings: UpdateSettings, judge: OrderJudge | None = None) -> None:
        self._settings = settings
        self._judge = judge if judge is not None else OrderJudge()

    def __call__(
        self,
        current: PipelineLayout,
        order: Sequence[object],
        disabled: Sequence[object],
        temporary_bans: bool = False,
    ) -> tuple[PipelineLayout, list[OrderFinding]]:
        """The layout now in force, and the judge's warnings.

        ``order`` holds every stage id, once, in the new order; ``disabled``
        the ids of the stages to switch off; ``temporary_bans`` whether
        temporary bans are on (for ``OrderProblem.STORED_RULES_OFF``).
        Raises PipelineRefused when the judge finds an error, ValueError when
        the order does not name every stage once or a setting cannot be
        stored.
        """
        layout = current.rearranged(order, disabled)
        findings = self._judge.judge(layout, temporary_bans)

        if any(finding.is_error() for finding in findings):
            raise PipelineRefused(findings)

        settings = layout.to_settings()
        self._settings(settings["values"], settings["forget"])

        return layout, findings
