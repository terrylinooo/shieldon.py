"""What a stage of the inspection pipeline is."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import ClassVar, Final, Self, final

from shieldon import _php
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind

_ID: Final = re.compile(r"[a-z][a-z0-9_.-]{0,63}")
_ANY_ID: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_.:\\-]{0,190}")
_NOT_IN_ID: Final = re.compile(r"[^A-Za-z0-9_.:\\-]")


@final
@dataclass(frozen=True, slots=True, init=False)
class StageDescription:
    """What a stage of the inspection pipeline is.

    Its id, its name and an explanation for people, and what the order
    judge needs to know about it (its kind, the verdicts it can return and
    its cost). A stage that does not describe itself (a plain Stage) gets
    ``for_class()``: its class name as id and name, and nothing known about
    what it does.

    - ``verdicts``: the verdicts the stage can return, each once.
    - ``settings``: the settings the stage reads, as prefixes of their keys
      ("rules.ip."); the panel shows them on the stage's card.
    - ``translations``: the name and description in other languages, by
      locale ("zh_TW"): ``{"zh_TW": {"name": ..., "description": ...}}``.
    - ``described``: False for a plain Stage: nothing is known about its
      verdicts and cost.
    - ``bans``: whether its denies may ask the Firewall to ban the visitor
      (``Verdict.deny(ban=...)``), which the order check warns about below
      a stage that can allow.
    """

    # The id a DescribedStage may take: lower case letters, digits, "_",
    # "." and "-", starting with a letter. Class names and "component:" ids
    # stay apart from it.
    ID: ClassVar[re.Pattern[str]] = _ID
    # Any id of the pipeline: a DescribedStage's, a class name, or "component:<n>".
    ANY_ID: ClassVar[re.Pattern[str]] = _ANY_ID
    MAX_NAME: ClassVar[int] = 100
    MAX_DESCRIPTION: ClassVar[int] = 2000

    id: str
    name: str
    description: str
    kind: StageKind
    verdicts: tuple[Action, ...]
    cost: StageCost | None
    settings: tuple[str, ...]
    translations: Mapping[str, Mapping[str, str]]
    described: bool
    bans: bool

    # Compared by value but not hashable: its translations are a mapping.
    __hash__ = None  # type: ignore[assignment]

    def __init__(
        self,
        id: str,
        name: str,
        description: str = "",
        kind: StageKind = StageKind.CUSTOM,
        verdicts: Iterable[Action] = (),
        cost: StageCost | None = None,
        settings: Iterable[str] = (),
        translations: Mapping[str, Mapping[str, str]] | None = None,
        described: bool = True,
        bans: bool = False,
    ) -> None:
        """Raise ValueError when the id, the name or the description does not fit."""
        if _ANY_ID.fullmatch(id) is None:
            msg = f'"{id}" is not a stage id: use letters, digits, "_", ".", ":", "\\" and "-".'
            raise ValueError(msg)

        if (
            _php.trim(name) == ""
            or len(name) > self.MAX_NAME
            or len(description) > self.MAX_DESCRIPTION
        ):
            msg = (
                f'Stage "{id}" needs a name of at most {self.MAX_NAME} characters and a '
                f"description of at most {self.MAX_DESCRIPTION}."
            )
            raise ValueError(msg)

        unique: list[Action] = []

        for verdict in verdicts:
            if verdict not in unique:
                unique.append(verdict)

        fields = {
            "id": id,
            "name": name,
            "description": description,
            "kind": kind,
            "verdicts": tuple(unique),
            "cost": cost,
            "settings": tuple(settings),
            "translations": MappingProxyType(
                {locale: MappingProxyType(dict(t)) for locale, t in (translations or {}).items()}
            ),
            "described": described,
            "bans": bans,
        }
        for field, value in fields.items():
            object.__setattr__(self, field, value)

    @classmethod
    def for_class(cls, stage: type | str) -> Self:
        """What is known of a plain Stage: its class name.

        A class is named by its module and qualified name
        ("app.stages.CountryRule"). A class defined in a function has
        "<locals>" in its qualified name, which no stage id may hold: every
        such character becomes "_" ("app.make._locals_.CountryRule").
        """
        if isinstance(stage, str):
            name = stage
        else:
            name = _NOT_IN_ID.sub("_", f"{stage.__module__}.{stage.__qualname__}")

        return cls(name, cls.short_name(name), described=False)

    @staticmethod
    def short_name(name: str) -> str:
        """The class name without its module (or a PHP class name without its namespace)."""
        return re.split(r"[.\\]", name)[-1]

    def can(self, action: Action) -> bool:
        return action in self.verdicts

    def blocks(self) -> bool:
        """Whether it can deny, challenge or queue a visitor."""
        return self.can(Action.DENY) or self.can(Action.CHALLENGE) or self.can(Action.QUEUE)

    def localized(self, locale: str) -> dict[str, str]:
        """The name and the description in ``locale``, falling back to their own."""
        translation = self.translations.get(locale, {})

        return {
            "name": translation.get("name", self.name),
            "description": translation.get("description", self.description),
        }
