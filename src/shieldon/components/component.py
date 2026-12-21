"""A component built in the panel without code."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import ClassVar, Final, Self, TypedDict, final

from shieldon import _php
from shieldon.clock.timestamp import reject_bool
from shieldon.components.condition import Condition, ConditionData
from shieldon.components.invalid_component import InvalidComponent
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.visitor import Visitor

_CONTROL: Final = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_CONTROL_LINE: Final = re.compile(r"[\x00-\x1f\x7f]")
_ID: Final = re.compile(r"[1-9][0-9]{0,17}")


class ComponentData(TypedDict):
    """A component as it is stored, without its id (``Component.to_dict()``)."""

    name: str
    description: str
    match: str
    action: str
    conditions: list[ConditionData]


@final
@dataclass(frozen=True, slots=True, init=False)
class Component:
    """A component built in the panel without code.

    Conditions on the request, whether all or any of them must hold, and
    what to do with a request that matches (allow, deny or challenge).
    ComponentStage runs it as a stage of its own, at its own place in the
    pipeline, as "component:<id>".

    The name and the description are plain text, shown escaped; neither may
    hold control characters (the description may hold line breaks and tabs).
    """

    MAX_NAME: ClassVar[int] = 100
    MAX_DESCRIPTION: ClassVar[int] = 500
    MAX_CONDITIONS: ClassVar[int] = 20
    # How many components a site may build.
    MAX_COMPONENTS: ClassVar[int] = 100
    ID_PREFIX: ClassVar[str] = "component:"

    id: int | None
    name: str
    description: str
    match: ComponentMatch
    action: ComponentAction
    conditions: tuple[Condition, ...]

    def __init__(
        self,
        id: int | None,
        name: str,
        description: str,
        match: ComponentMatch,
        action: ComponentAction,
        conditions: Iterable[Condition],
    ) -> None:
        """Raise InvalidComponent when a field does not fit.

        Raise TypeError when ``id`` is a bool or ``conditions`` one string,
        as PHP's strict types do.
        """
        if id is not None:
            reject_bool(id)

        _php.refuse_one_string(conditions, "The conditions")
        conditions = tuple(conditions)

        if (
            _php.trim(name) == ""
            or len(name) > self.MAX_NAME
            or _CONTROL_LINE.search(name) is not None
        ):
            msg = f"The name must be 1 to {self.MAX_NAME} characters on one line."
            raise InvalidComponent(msg, "name")

        if len(description) > self.MAX_DESCRIPTION or _CONTROL.search(description) is not None:
            msg = f"The description must be at most {self.MAX_DESCRIPTION} characters."
            raise InvalidComponent(msg, "description")

        if not conditions or len(conditions) > self.MAX_CONDITIONS:
            msg = f"A component needs 1 to {self.MAX_CONDITIONS} conditions."
            raise InvalidComponent(msg, "conditions")

        if id is not None and id < 1:
            msg = "A component id is a positive number."
            raise InvalidComponent(msg, "id")

        object.__setattr__(self, "id", id)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "description", description)
        object.__setattr__(self, "match", match)
        object.__setattr__(self, "action", action)
        object.__setattr__(self, "conditions", conditions)

    @classmethod
    def from_dict(cls, data: Mapping[str, object], id: int | None = None) -> Self:
        """Read ``{name, description?, match, action, conditions: [{field, operator, ...}]}``.

        Raise InvalidComponent when it does not fit, naming the field at
        fault ("conditions.2.value").
        """
        name = data.get("name")
        description = data.get("description")
        description = "" if description is None else description
        match = _php.try_from(ComponentMatch, data.get("match"))
        action = _php.try_from(ComponentAction, data.get("action"))
        conditions = data.get("conditions")

        if not isinstance(name, str):
            msg = "The name must be text."
            raise InvalidComponent(msg, "name")

        if not isinstance(description, str):
            msg = "The description must be text."
            raise InvalidComponent(msg, "description")

        if match is None:
            msg = "Choose whether all conditions must hold, or any."
            raise InvalidComponent(msg, "match")

        if action is None:
            msg = "Choose what to do: allow, deny or challenge."
            raise InvalidComponent(msg, "action")

        if not isinstance(conditions, list | tuple) or len(conditions) > cls.MAX_CONDITIONS:
            msg = f"A component needs 1 to {cls.MAX_CONDITIONS} conditions."
            raise InvalidComponent(msg, "conditions")

        parsed: list[Condition] = []

        for index, condition in enumerate(conditions):
            try:
                parsed.append(
                    Condition.from_dict(condition if isinstance(condition, Mapping) else {})
                )
            except InvalidComponent as e:
                raise e.under(f"conditions.{index}") from e

        return cls(id, _php.trim(name), _php.trim(description), match, action, parsed)

    def to_dict(self) -> ComponentData:
        """The definition without the id, as it is stored."""
        return {
            "name": self.name,
            "description": self.description,
            "match": self.match.value,
            "action": self.action.value,
            "conditions": [condition.to_dict() for condition in self.conditions],
        }

    def with_id(self, id: int) -> "Component":
        return Component(id, self.name, self.description, self.match, self.action, self.conditions)

    def stage_id(self) -> str:
        """Its id in the pipeline, "component:<id>".

        Raise RuntimeError when it has no id yet (it is not stored).
        """
        if self.id is None:
            msg = "A component has no stage id before it is stored."
            raise RuntimeError(msg)

        return f"{self.ID_PREFIX}{self.id}"

    @classmethod
    def id_of(cls, stage_id: str) -> int | None:
        """The component id a stage id names, or None when it names no component."""
        if not stage_id.startswith(cls.ID_PREFIX):
            return None

        id = stage_id[len(cls.ID_PREFIX) :]

        return int(id) if _ID.fullmatch(id) is not None else None

    def describe(self) -> StageDescription:
        """How the pipeline shows and judges it.

        Checking a component reads the request alone, in memory.
        """
        return StageDescription(
            id=self.stage_id(),
            name=self.name,
            description=self.description,
            kind=StageKind.CUSTOM,
            verdicts=[self.action.verdict()],
            cost=StageCost.MEMORY,
        )

    def matches(self, visitor: Visitor) -> bool:
        """Whether a request meets the conditions, read the safe way for what the component does.

        A path with "//", "." or ".." inside reads two ways (RequestPath):
        the router may send "/x/../webhooks" to a route of its own, while
        the resolved path is "/webhooks". So:

        - a component that allows lets a request through only when its
          conditions hold on both readings, so "/x/../webhooks" cannot
          borrow an allow written for "/webhooks";
        - one that denies or challenges blocks it when they hold on either,
          so "/x/../admin" is still blocked by a deny on "/admin".

        A negated path condition follows: a deny on "POST and not /api/*"
        blocks "POST /login/../api/x", which reads "/login/../api/x" to the
        router. A path that reads one way is checked once.
        """
        resolved = self._meets(visitor, visitor.normalized_path)

        if visitor.router_path == visitor.normalized_path:
            return resolved

        if self.action is ComponentAction.ALLOW:
            return resolved and self._meets(visitor, visitor.router_path)

        return resolved or self._meets(visitor, visitor.router_path)

    def _meets(self, visitor: Visitor, path: str) -> bool:
        for condition in self.conditions:
            holds = condition.matches(visitor, path)

            if self.match is ComponentMatch.ANY and holds:
                return True

            if self.match is ComponentMatch.ALL and not holds:
                return False

        return self.match is ComponentMatch.ALL
