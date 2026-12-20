"""The outcome of an inspection."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import ClassVar, final

from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.ban_request import BanRequest

type Context = Mapping[str, int | str]


@final
@dataclass(frozen=True, slots=True, init=False)
class Verdict:
    """The outcome of an inspection.

    ``detail`` is a short, human-readable note for logs (the matched
    pattern, the bot name). ``context`` carries machine-readable facts a
    responder may use, such as ``retry_after`` (seconds) or a queue
    ``position``. Neither is meant to be shown to visitors as is: responders
    show only ``visible_context()``. ``ban`` is the ban a deny asks the
    Firewall to store (BanRequest), or None. ``undecided`` marks the allow
    of a pipeline no stage returned a verdict to (``undecided()``), as
    opposed to a stage's own allow, with or without a reason.

    Build one with the named constructors (``allow()``, ``deny()``, ...).
    """

    # The context keys a visitor may see: ``retry_after`` (seconds until the
    # block ends) and ``position`` (place in the queue). Every other key,
    # such as RuleListRule.STORED_RULE or a filter's ``limit``, stays internal.
    VISIBLE_CONTEXT: ClassVar[tuple[str, ...]] = ("retry_after", "position")

    action: Action
    reason: Reason | None
    detail: str | None
    context: Context
    ban: BanRequest | None
    undecided: bool

    # Compared by value but not hashable: its context is a mapping.
    __hash__ = None  # type: ignore[assignment]

    def __init__(
        self,
        action: Action,
        reason: Reason | None = None,
        detail: str | None = None,
        context: Context | None = None,
        ban: BanRequest | None = None,
        undecided: bool = False,
    ) -> None:
        """Raise ValueError when a verdict other than a deny asks for a ban."""
        if ban is not None and action is not Action.DENY:
            msg = f"Only a deny verdict asks for a ban, not {action.value}."
            raise ValueError(msg)

        object.__setattr__(self, "action", action)
        object.__setattr__(self, "reason", reason)
        object.__setattr__(self, "detail", detail)
        object.__setattr__(self, "context", MappingProxyType(dict(context or {})))
        object.__setattr__(self, "ban", ban)
        object.__setattr__(self, "undecided", undecided)

    @classmethod
    def undecided_allow(cls) -> "Verdict":
        """PHP's ``Verdict::undecided()``: the allow of a pipeline every stage passed.

        No stage decided, so a stage looking again later may.
        """
        return cls(Action.ALLOW, undecided=True)

    @classmethod
    def allow(cls, reason: Reason | None = None, detail: str | None = None) -> "Verdict":
        return cls(Action.ALLOW, reason, detail)

    @classmethod
    def deny(
        cls,
        reason: Reason,
        detail: str | None = None,
        context: Context | None = None,
        ban: BanRequest | None = None,
    ) -> "Verdict":
        """A deny; ``ban`` is the ban the Firewall should store for the visitor, if any."""
        return cls(Action.DENY, reason, detail, context, ban)

    @classmethod
    def challenge(
        cls, reason: Reason, detail: str | None = None, context: Context | None = None
    ) -> "Verdict":
        return cls(Action.CHALLENGE, reason, detail, context)

    @classmethod
    def queue(
        cls, reason: Reason = Reason.ONLINE_LIMIT_REACHED, context: Context | None = None
    ) -> "Verdict":
        return cls(Action.QUEUE, reason, None, context)

    def with_context(self, context: Context) -> "Verdict":
        """This verdict with ``context`` merged over its own."""
        merged = {**context, **{k: v for k, v in self.context.items() if k not in context}}

        return Verdict(self.action, self.reason, self.detail, merged, self.ban, self.undecided)

    def visible_context(self) -> dict[str, int | str]:
        """The part of the context a responder may show to the visitor."""
        return {key: value for key, value in self.context.items() if key in self.VISIBLE_CONTEXT}

    def is_allowed(self) -> bool:
        return self.action is Action.ALLOW
