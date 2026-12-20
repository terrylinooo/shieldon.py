"""Judges an order of the pipeline before it is stored."""

from collections.abc import Mapping, Sequence
from typing import final

from shieldon.enums.action import Action
from shieldon.enums.order_problem import OrderProblem
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.enums.stage_source import StageSource
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.order_finding import OrderFinding
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout

_IP = BuiltinStages.IP
_RULE_LIST = BuiltinStages.RULE_LIST


@final
class OrderJudge:
    """Judges an order of the pipeline before it is stored.

    So the Rule components page refuses an order that breaks a promise and
    warns of one that is merely questionable. Only the stages switched on
    count. A stage that does not describe itself is never judged: nothing
    is known of it.

    Generic rules, from what each stage says it does (its
    StageDescription: kind, verdicts, cost), whoever wrote it:

    - ALLOW_AFTER_FILTER (error) / CUSTOM_ALLOW_AFTER_FILTER (warning): a
      stage that can allow after a filter. An error for Shieldon's own
      stages, a warning for a component or an app stage, which may mean it.
    - DENY_AFTER_FILTER (warning): a stage that denies or challenges, not a
      filter and not one that allows, after a filter.
    - COSTLY_BEFORE_CHEAP (warning): a stage that looks up DNS and does not
      allow before a stage checked in memory that denies.
    - NOTHING_ENABLED (warning): every stage switched off.

    Rules on Shieldon's stages by id (BuiltinStages), each about what an
    administrator expects of them:

    - MANUAL_RULES_SHADOWED (error): rule_list after a stage that denies or
      challenges (not a filter), other than ip.
    - BANS_SKIPPED (error) / CUSTOM_BANS_SKIPPED (warning): a stage that can
      allow, other than ip, before rule_list: who it lets in skips the
      manual and temporary bans. An error for Shieldon's own (the trusted
      crawlers), a warning for a component or an app stage.
    - ALLOW_LIST_SHADOWED (error): ip after a stage that denies or
      challenges (not a filter), other than rule_list.
    - BANS_OVER_ALLOW_LIST (warning): rule_list before ip.
    - CUSTOM_ALLOW_BEFORE_IP (warning): a component or an app stage that can
      allow before ip: who it lets in skips the IP deny list.
    - CRAWLERS_BLOCKED (warning): a stage that denies or challenges (not a
      filter), other than ip, rule_list and a stage that asks for bans,
      before trusted_bots.
    - BAN_BEFORE_ALLOW (warning): a stage that asks for bans
      (``StageDescription.bans``, such as honeypot and probes) before a
      stage that can allow, other than ip and rule_list (which find
      ALLOW_LIST_SHADOWED and MANUAL_RULES_SHADOWED): who that stage lets in
      is banned instead. It stands for CRAWLERS_BLOCKED too.
    - SESSION_LIMIT_UNGUARDED (warning): session_limit without frequency
      before it.
    - STORED_RULES_OFF (warning): rule_list switched off while temporary
      bans are on.

    The warnings that loosen the firewall (CUSTOM_BANS_SKIPPED,
    CUSTOM_ALLOW_BEFORE_IP, STORED_RULES_OFF, NOTHING_ENABLED) are let
    through only with a recent password confirmation
    (``OrderProblem.needs_confirmation()``).
    """

    def judge(self, layout: PipelineLayout, temporary_bans: bool = False) -> list[OrderFinding]:
        """The findings: errors first, then warnings, each in pipeline order.

        ``temporary_bans``: whether challenged visitors are banned for a
        while (``bans.temporary_seconds`` is set).
        """
        enabled = layout.enabled()
        position = {entry.id(): index for index, entry in enumerate(enabled)}
        findings: list[OrderFinding] = (
            [] if enabled else [OrderFinding(OrderProblem.NOTHING_ENABLED)]
        )
        filter_id: str | None = None
        frequency = False

        for index, entry in enumerate(enabled):
            findings += _findings_at(enabled, position, index, filter_id, frequency)
            frequency = frequency or entry.id() == BuiltinStages.FREQUENCY

            if filter_id is None and entry.stage.kind is StageKind.FILTER:
                filter_id = entry.id()

        if (
            temporary_bans
            and layout.find(_RULE_LIST) is not None
            and not layout.is_enabled(_RULE_LIST)
        ):
            findings.append(OrderFinding(OrderProblem.STORED_RULES_OFF, _RULE_LIST))

        return [finding for finding in findings if finding.is_error()] + [
            finding for finding in findings if not finding.is_error()
        ]


def _findings_at(
    enabled: Sequence[PipelineEntry],
    position: Mapping[str, int],
    index: int,
    filter_id: str | None,
    frequency: bool,
) -> list[OrderFinding]:
    """What is wrong with the stage at ``index``, in the order the class lists the problems.

    ``filter_id`` is the first filter before it, ``frequency`` whether the
    frequency filter comes before it.
    """
    entry = enabled[index]
    stage = entry.stage
    id = entry.id()
    custom = entry.source is not StageSource.BUILTIN
    allows = stage.can(Action.ALLOW)
    blocker = stage.kind is not StageKind.FILTER and stage.blocks()
    allowing = _allow_after(enabled, index) if stage.bans else None
    shadow = (
        _blocker_before(enabled, index, _IP if id == _RULE_LIST else _RULE_LIST)
        if id in {_IP, _RULE_LIST}
        else None
    )
    cheaper = (
        _cheap_deny_after(enabled, index) if stage.cost is StageCost.DNS and not allows else None
    )

    def before(other: str) -> bool:
        return index < position.get(other, -1)

    candidates: list[tuple[bool, OrderProblem, str | None]] = [
        (
            filter_id is not None and allows,
            OrderProblem.CUSTOM_ALLOW_AFTER_FILTER if custom else OrderProblem.ALLOW_AFTER_FILTER,
            filter_id,
        ),
        (
            filter_id is not None and not allows and blocker,
            OrderProblem.DENY_AFTER_FILTER,
            filter_id,
        ),
        (
            allows and id != _IP and before(_RULE_LIST),
            OrderProblem.CUSTOM_BANS_SKIPPED if custom else OrderProblem.BANS_SKIPPED,
            _RULE_LIST,
        ),
        (allows and custom and before(_IP), OrderProblem.CUSTOM_ALLOW_BEFORE_IP, _IP),
        (
            blocker
            and not allows
            and not stage.bans
            and id not in {_IP, _RULE_LIST}
            and before(BuiltinStages.TRUSTED_BOTS),
            OrderProblem.CRAWLERS_BLOCKED,
            BuiltinStages.TRUSTED_BOTS,
        ),
        (allowing is not None, OrderProblem.BAN_BEFORE_ALLOW, allowing),
        (
            id == _RULE_LIST and shadow is not None,
            OrderProblem.MANUAL_RULES_SHADOWED,
            shadow,
        ),
        (id == _RULE_LIST and before(_IP), OrderProblem.BANS_OVER_ALLOW_LIST, _IP),
        (id == _IP and shadow is not None, OrderProblem.ALLOW_LIST_SHADOWED, shadow),
        (cheaper is not None, OrderProblem.COSTLY_BEFORE_CHEAP, cheaper),
        (
            id == BuiltinStages.SESSION_LIMIT and not frequency,
            OrderProblem.SESSION_LIMIT_UNGUARDED,
            BuiltinStages.FREQUENCY,
        ),
    ]

    return [OrderFinding(problem, id, other) for found, problem, other in candidates if found]


def _blocker_before(enabled: Sequence[PipelineEntry], index: int, exception: str) -> str | None:
    """The first stage before ``index`` that denies or challenges and is not a filter.

    Filters are left to ALLOW_AFTER_FILTER. Other than ``exception``, and,
    when that is ip, other than a stage that can allow (left to
    BANS_SKIPPED).
    """
    for entry in enabled[:index]:
        if (
            entry.id() != exception
            and entry.stage.kind is not StageKind.FILTER
            and entry.stage.blocks()
            and not (exception == _IP and entry.stage.can(Action.ALLOW))
        ):
            return entry.id()

    return None


def _allow_after(enabled: Sequence[PipelineEntry], index: int) -> str | None:
    """The first stage after ``index`` that can allow, other than ip and rule_list."""
    for entry in enabled[index + 1 :]:
        if entry.stage.can(Action.ALLOW) and entry.id() not in {_IP, _RULE_LIST}:
            return entry.id()

    return None


def _cheap_deny_after(enabled: Sequence[PipelineEntry], index: int) -> str | None:
    """The first stage after ``index`` that is checked in memory and denies."""
    for entry in enabled[index + 1 :]:
        if (
            entry.stage.cost is StageCost.MEMORY
            and entry.stage.kind is not StageKind.FILTER
            and entry.stage.can(Action.DENY)
        ):
            return entry.id()

    return None
