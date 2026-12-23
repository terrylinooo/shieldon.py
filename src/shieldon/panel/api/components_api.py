"""The panel's read-only pages of the pipeline: its stages, the findings, the tester, the probes."""

import re
from collections.abc import Callable
from typing import Final, final

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.contracts.app_routes import AppRoutes
from shieldon.contracts.clock import Clock
from shieldon.enums.condition_field import ConditionField
from shieldon.inspection.stage import Stage
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress
from shieldon.panel.api.validation import Invalid, body, validate
from shieldon.panel.call import PanelCall
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.firewall.pipeline_changes import PipelineChanges
from shieldon.panel.firewall.stage_factory import StageFactory
from shieldon.panel.response import PanelResponse
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.order_finding import OrderFinding
from shieldon.pipeline.order_judge import OrderJudge
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.pipeline_trial import PipelineTrial
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

# The most ids an order or its switches may name.
MAX_IDS: Final = 500
# A method as a probe test takes it.
_METHOD: Final = re.compile(r"[A-Za-z]{1,16}")


@final
class ComponentsApi:
    """``GET /api/components``, the pipeline's check and trial, ``/api/components/probes``.

    PHP: ComponentController's index, check and trial, ProbeController.
    Nothing is stored: the check judges an order without saving it, the
    trial runs a sample request through the stages checked in memory and
    keeps nothing, and the probe test says what the probes stage makes of
    a path.
    """

    __slots__ = ("_bans", "_build_app_stage", "_changes", "_firewall", "_judge", "_routes")

    def __init__(
        self,
        firewall: PanelFirewall,
        clock: Clock,
        routes: AppRoutes | None = None,
        build_app_stage: Callable[[type], Stage] | None = None,
    ) -> None:
        self._firewall = firewall
        # Asked only whether a verdict asks for a ban it would store: it
        # stores nothing here.
        self._bans = RequestedBans(InMemoryRuleRepository(clock), clock)
        self._changes = PipelineChanges(firewall.catalog, firewall.settings)
        self._judge = OrderJudge()
        self._routes = routes
        self._build_app_stage = build_app_stage

    def pipeline(self, call: PanelCall) -> PanelResponse:
        """Every stage in order, the components, what the judge finds, and the version."""
        settings, layout, broken = self._changes.current()
        findings = self._judge.judge(layout, PipelineChanges.temporary_bans(settings))
        keys = list(self._firewall.settings.schema.all())
        on = set(self._firewall.catalog.components_on(settings))
        broken_ids = {f"{Component.ID_PREFIX}{id}" for id in broken}

        return PanelResponse.json(
            200,
            {
                "stages": [_stage(entry, keys) for entry in layout.entries],
                "components": [
                    _component(entry.component, layout.is_enabled(entry.id()))
                    for entry in layout.entries
                    if entry.component is not None
                ],
                "findings": [_finding(finding) for finding in findings],
                "stored": layout.stored,
                "differs": layout.differs_from_default(),
                "moved": layout.moved(),
                "overrides": layout.overrides(),
                "unknown": [id for id in layout.unknown if id not in broken_ids],
                "broken": [
                    {
                        "id": id,
                        "stage": f"{Component.ID_PREFIX}{id}",
                        "message": message,
                        "enabled": id in on,
                    }
                    for id, message in broken.items()
                ],
                "conditions": _condition_rules(),
                "version": self._changes.version(settings),
            },
        )

    def check(self, call: PanelCall) -> PanelResponse:
        """The findings for an order and its switches, without storing them."""
        order, disabled = _arrangement(body(call.request))
        settings, current, _ = self._changes.current()
        layout = _rearranged(current, order, disabled)
        findings = self._judge.judge(layout, PipelineChanges.temporary_bans(settings))

        return PanelResponse.json(200, {"findings": [_finding(finding) for finding in findings]})

    def trial(self, call: PanelCall) -> PanelResponse:
        """Which stage would decide a request like this, and why; nothing is counted or stored.

        With ``order`` (and ``disabled``), the order being edited is tried
        instead of the stored one.
        """
        data = body(call.request)
        values = validate(
            data,
            {
                "ip": ("required", "string", "max:45"),
                "method": ("string", "in:" + ",".join(Condition.METHODS)),
                "path": ("string", "max:2048", "starts_with:/"),
                "user_agent": ("string", "max:1024"),
                "headers": ("array", "max:30"),
                "order": ("array", "max:500"),
                "disabled": ("array", "max:500"),
            },
        )
        _strings_of(values, "headers", 1024)
        _strings_of(values, "order")
        _strings_of(values, "disabled")
        given = str(values["ip"])
        ip = IpAddress.canonical(given)

        if ip is None:
            raise Invalid.one("ip", f'"{given}" is not a valid IP address.')

        headers: dict[str, str] = {}
        listed = values.get("headers", {})
        pairs: list[tuple[object, object]] = (
            list(listed.items())
            if isinstance(listed, dict)
            else list(enumerate(listed))
            if isinstance(listed, list)
            else []
        )

        for name, value in pairs:
            if not isinstance(name, str) or Condition.HEADER_NAME.fullmatch(name) is None:
                raise Invalid.one(
                    "headers", 'Header names are letters, digits and "-" (at most 64).'
                )

            headers[name.lower()] = str(value)

        # One user agent, as a request has: the field wins over a User-Agent
        # header, and either fills the other.
        user_agent = str(values.get("user_agent", ""))

        if user_agent != "":
            headers["user-agent"] = user_agent
        else:
            user_agent = headers.get("user-agent", "")

        settings, layout, _ = self._changes.current()

        if "order" in data and data["order"] is not None:
            order, disabled = values.get("order", []), values.get("disabled", [])
            layout = _rearranged(
                layout,
                order if isinstance(order, list) else [],
                disabled if isinstance(disabled, list) else [],
            )

        visitor = Visitor(
            ip,
            user_agent,
            headers,
            None,
            str(values.get("method", "GET")),
            str(values.get("path", "/")),
        )
        stages = StageFactory(settings, self._routes, self._build_app_stage)
        result = PipelineTrial(lambda entry: stages.build(entry, layout)).run(layout, visitor)
        verdict = result["verdict"]
        ban = verdict.ban
        asks = ban is not None and self._bans.asks(visitor, verdict)

        return PanelResponse.json(
            200,
            {
                "verdict": {
                    "action": verdict.action.value,
                    "reason": None if verdict.reason is None else verdict.reason.value,
                    "detail": verdict.detail,
                    # The ban the deciding stage would ask for; the trial stores
                    # none. None where the firewall would not store it.
                    "ban": (
                        {"seconds": ban.seconds, "after": ban.after, "within": ban.within}
                        if ban is not None and asks
                        else None
                    ),
                },
                "stage": result["stage"],
                "skipped": result["skipped"],
                "steps": [
                    {
                        "stage": step.stage,
                        "outcome": step.outcome.value,
                        "action": None if step.verdict is None else step.verdict.action.value,
                        "reason": (
                            None
                            if step.verdict is None or step.verdict.reason is None
                            else step.verdict.reason.value
                        ),
                        "detail": None if step.verdict is None else step.verdict.detail,
                    }
                    for step in result["steps"]
                ],
            },
        )

    def probes(self, call: PanelCall) -> PanelResponse:
        """Whether the probes stage is on, every group with its patterns, and the site's own."""
        settings, layout, _ = self._changes.current()
        stages = StageFactory(settings, self._routes)
        off = stages.off_probe_groups()

        return PanelResponse.json(
            200,
            {
                "enabled": layout.is_enabled(BuiltinStages.PROBES),
                "groups": [
                    {
                        "name": name,
                        "patterns": [pattern.lower() for pattern in patterns],
                        "enabled": name not in off,
                    }
                    for name, patterns in stages.probe_groups().items()
                ],
                "custom": settings.strings("probes.patterns"),
                "exceptions": settings.strings("probes.exceptions"),
            },
        )

    def test_probe(self, call: PanelCall) -> PanelResponse:
        """What the probes stage makes of a path, with the settings in force; nothing is counted.

        The path as it compares it, the group and pattern it matches, the
        exception that lets it pass, the app's route that answers it (which
        wins), and whether the stage is on, which it must be to deny anything.
        The path is read as a request sends it, still percent-encoded.
        """
        values = validate(
            body(call.request),
            {
                "path": ("required", "string", f"max:{ProbeCatalogue.MAX_PATH}", "starts_with:/"),
                "method": ("string",),
            },
        )
        method = values.get("method")

        if isinstance(method, str) and _METHOD.fullmatch(method) is None:
            raise Invalid.one("method", "The method field format is invalid.")

        host = (call.request.header("host") or "").rsplit(":", 1)[0] or None
        visitor = Visitor(
            "192.0.2.1",
            headers={} if host is None else {"host": host},
            method=str(method or "GET").upper(),
            path=str(values["path"]),
            host=host,
        )
        settings, layout, _ = self._changes.current()
        match = StageFactory(settings, self._routes).probe_catalogue().find(visitor.normalized_path)
        route = None if match is None or self._routes is None else self._routes.answering(visitor)
        segments = ProbeCatalogue.segments(visitor.normalized_path) or []

        return PanelResponse.json(
            200,
            {
                "path": "/" + "/".join(segments) if match is None else match.path,
                "match": (
                    None if match is None else {"group": match.group, "pattern": match.pattern}
                ),
                "exception": None if match is None else match.exception,
                "route": route,
                # This port's AppRoutes does not say a route looks a path up.
                "lookup": False,
                "probe": match is not None and match.is_probe() and route is None,
                "enabled": layout.is_enabled(BuiltinStages.PROBES),
            },
        )


def _arrangement(data: dict[str, object]) -> tuple[list[object], list[object]]:
    values = validate(
        data,
        {
            "order": ("present", "array", f"max:{MAX_IDS}"),
            "disabled": ("present", "array", f"max:{MAX_IDS}"),
        },
    )
    _strings_of(values, "order")
    _strings_of(values, "disabled")
    order, disabled = values.get("order", []), values.get("disabled", [])

    return (order if isinstance(order, list) else []), (
        disabled if isinstance(disabled, list) else []
    )


def _strings_of(values: dict[str, object], name: str, max: int | None = None) -> None:
    """Invalid naming the first item of the list ``name`` that is not a string, or too long."""
    listed = values.get(name)
    items: list[tuple[object, object]] = (
        list(listed.items())
        if isinstance(listed, dict)
        else list(enumerate(listed))
        if isinstance(listed, list)
        else []
    )

    for key, item in items:
        if not isinstance(item, str):
            raise Invalid.one(f"{name}.{key}", f"The {name}.{key} field must be a string.")

        if max is not None and len(item) > max:
            raise Invalid.one(
                f"{name}.{key}",
                f"The {name}.{key} field must not be greater than {max} characters.",
            )


def _rearranged(
    layout: PipelineLayout, order: list[object], disabled: list[object]
) -> PipelineLayout:
    try:
        return layout.rearranged(order, disabled)
    except ValueError as error:
        raise Invalid.one("order", str(error)) from error


def _stage(entry: PipelineEntry, keys: list[str]) -> dict[str, object]:
    stage = entry.stage
    cls = entry.stage_class

    return {
        "id": stage.id,
        "name": stage.name,
        "description": stage.description,
        "kind": stage.kind.value,
        "source": entry.source.value,
        "class": None if cls is None else f"{cls.__module__}.{cls.__qualname__}",
        "component": None if entry.component is None else entry.component.id,
        "enabled": entry.enabled,
        "described": stage.described,
        "verdicts": [verdict.value for verdict in stage.verdicts],
        "cost": None if stage.cost is None else stage.cost.value,
        # The settings that are this stage's options, for its card.
        "settings": [
            key for key in keys if any(key.startswith(prefix) for prefix in stage.settings)
        ],
        "translations": {locale: dict(text) for locale, text in stage.translations.items()},
    }


def _component(component: Component, enabled: bool) -> dict[str, object]:
    return {
        "id": component.id,
        "stage": component.stage_id(),
        **component.to_dict(),
        "enabled": enabled,
    }


def _finding(finding: OrderFinding) -> dict[str, object]:
    return {
        "problem": finding.problem.value,
        "severity": finding.severity().value,
        "stage": finding.stage,
        "other": finding.other,
    }


def _condition_rules() -> dict[str, object]:
    """What a form needs to build conditions: each field's operators, the methods, the limits."""
    return {
        "fields": {
            field.value: [operator.value for operator in field.operators()]
            for field in ConditionField
        },
        "methods": list(Condition.METHODS),
        "limits": {
            "name": Component.MAX_NAME,
            "description": Component.MAX_DESCRIPTION,
            "conditions": Component.MAX_CONDITIONS,
            "value": Condition.MAX_VALUE,
            "stars": Condition.MAX_STARS,
            "components": Component.MAX_COMPONENTS,
        },
    }
