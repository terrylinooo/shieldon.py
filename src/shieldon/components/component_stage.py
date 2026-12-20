"""Runs a component built in the panel as a stage of the pipeline."""

from typing import final

from shieldon.components.component import Component
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.reason import Reason
from shieldon.inspection.stage import Stage
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


@final
class ComponentStage(Stage):
    """Runs a component built in the panel as a stage of the pipeline.

    A request that matches it gets the component's action, with the reason
    ``Reason.CUSTOM_RULE`` and the component's name as the detail, so the
    logs say which component decided. Anything else goes on to the next
    stage.

    Its conditions were checked and their ranges parsed when the Component
    was made, so inspecting costs only the comparisons.
    """

    __slots__ = ("_component",)

    def __init__(self, component: Component) -> None:
        self._component = component

    @property
    def component(self) -> Component:
        return self._component

    def inspect(self, visitor: Visitor) -> Verdict | None:
        if not self._component.matches(visitor):
            return None

        name = self._component.name

        match self._component.action:
            case ComponentAction.ALLOW:
                return Verdict.allow(Reason.CUSTOM_RULE, name)
            case ComponentAction.DENY:
                return Verdict.deny(Reason.CUSTOM_RULE, name)
            case ComponentAction.CHALLENGE:
                return Verdict.challenge(Reason.CUSTOM_RULE, name)
