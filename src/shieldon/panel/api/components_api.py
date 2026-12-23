"""The Rule components page: the pipeline, its changes, the components, the tester, the probes."""

import hmac
import re
from collections.abc import Callable, Sequence
from typing import Final, final

from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.components.invalid_component import InvalidComponent
from shieldon.contracts.clock import Clock
from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.condition_field import ConditionField
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress
from shieldon.panel.api import answers
from shieldon.panel.api.validation import Invalid, body, validate
from shieldon.panel.audit.audit_record import AuditActor
from shieldon.panel.audit.auditor import Auditor
from shieldon.panel.auth.panel_auth import PanelAuth
from shieldon.panel.call import PanelCall
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.firewall.pipeline_changes import KEYS, PipelineChanges
from shieldon.panel.response import PanelResponse
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.order_finding import OrderFinding
from shieldon.pipeline.order_judge import OrderJudge
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.pipeline.pipeline_refused import PipelineRefused
from shieldon.pipeline.pipeline_trial import PipelineTrial
from shieldon.pipeline.stage_factory import StageFactory
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans
from shieldon.settings.settings import Settings
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

# The most ids an order or its switches may name.
MAX_IDS: Final = 500
# A method as a probe test takes it.
_METHOD: Final = re.compile(r"[A-Za-z]{1,16}")
# The leading integer of a path's id, as PHP's (int) cast reads it.
_ID: Final = re.compile(r"\s*([+-]?\d+)")


@final
class ComponentsApi:
    """``/api/components``: the pipeline and its changes, the components, the tester, the probes.

    PHP: ComponentController, ProbeController. A new order and switches
    go through Core's ArrangePipeline, the reset and a deleted
    component's place through UpdateSettings, the components to the
    firewall's ComponentRepository: all of it is what the firewall's
    RunningPipeline reads on its next request. Every change runs holding
    the pipeline's lock, judged against the state read inside it; one
    that loosens the firewall (``OrderProblem.needs_confirmation()``)
    needs sudo mode (423); one made against a version someone has
    changed since answers 409. The audit log records each.

    Nothing is stored by the check (an order judged without saving it),
    the trial (a sample request through the stages checked in memory) or
    the probe test (what the probes stage makes of a path).
    """

    __slots__ = ("_audit", "_auth", "_bans", "_changes", "_firewall", "_judge")

    def __init__(
        self, firewall: PanelFirewall, clock: Clock, auth: PanelAuth, audit: Auditor
    ) -> None:
        self._firewall = firewall
        self._auth = auth
        self._audit = audit
        # Asked only whether a verdict asks for a ban it would store: it
        # stores nothing here.
        self._bans = RequestedBans(InMemoryRuleRepository(clock), clock)
        self._changes = PipelineChanges(firewall.catalog, firewall.settings)
        self._judge = OrderJudge()

    def pipeline(self, call: PanelCall) -> PanelResponse:
        """Every stage in order, the components, what the judge finds, and the version."""
        return self._state()

    def arrange(self, call: PanelCall) -> PanelResponse:
        """``PUT /api/components/pipeline {order, disabled, version?}``: stored, or 422 refused."""
        data = body(call.request)
        order, disabled = _arrangement(data)

        def work() -> PanelResponse:
            settings, current, _ = self._changes.current()

            if self._stale(data, settings):
                return _conflict()

            bans = PipelineChanges.temporary_bans(settings)
            preview = self._judge.judge(_rearranged(current, order, disabled), bans)

            if _opens_up(self._judge.judge(current, bans), preview) and not self._confirmed(call):
                return answers.confirm()

            try:
                after, _ = ArrangePipeline(self._firewall.update_settings(), self._judge)(
                    current, order, disabled, bans
                )
            except PipelineRefused as error:
                return _refused(error)
            except ValueError as error:
                raise Invalid.one(_key(error, "order"), str(error)) from error

            before_values = PipelineChanges.audited(current)
            after_values = PipelineChanges.audited(after)

            if before_values != after_values:
                self._record(
                    call,
                    AuditEvent.PIPELINE_ARRANGED,
                    "pipeline",
                    before=before_values,
                    after=after_values,
                )

            return self._state()

        return self._exclusively(work)

    def reset(self, call: PanelCall) -> PanelResponse:
        """``DELETE /api/components/pipeline {version?}``: back to the configuration alone.

        Every component switched on here goes off, which may leave the
        stored rules off while bans are on: judged like an order.
        """
        data = body(call.request)

        def work() -> PanelResponse:
            settings, current, _ = self._changes.current()

            if self._stale(data, settings):
                return _conflict()

            bans = PipelineChanges.temporary_bans(settings)
            loosens = _opens_up(
                self._judge.judge(current, bans), self._judge.judge(current.reset(), bans)
            )

            if loosens and not self._confirmed(call):
                return answers.confirm()

            before, after = self._changes.reset(self._firewall.update_settings())

            if before.stored:
                self._record(
                    call,
                    AuditEvent.PIPELINE_RESET,
                    "pipeline",
                    before=PipelineChanges.audited(before),
                    after=PipelineChanges.audited(after),
                )

            return self._state()

        return self._exclusively(work)

    def create(self, call: PanelCall) -> PanelResponse:
        """``POST /api/components``: a new component, switched off so it can be tried first."""
        component = _component_of(body(call.request), None)

        def work() -> PanelResponse:
            components = self._firewall.components

            if components.count() >= Component.MAX_COMPONENTS:
                raise Invalid.one(
                    "name",
                    f"A site may build at most {Component.MAX_COMPONENTS} components; "
                    "delete one first.",
                )

            added = components.add(component)
            self._record(call, AuditEvent.COMPONENT_CREATED, added.name, after=_audited(added))

            return PanelResponse.json(201, {"data": _component(added, False)})

        return self._exclusively(work)

    def update(self, call: PanelCall) -> PanelResponse:
        """``PUT /api/components/{id}``: a component changed; one that is on is judged first."""
        id = _id(call.params["id"])

        if id < 1:
            return answers.not_found()

        data = body(call.request)
        component = _component_of(data, id)

        def work() -> PanelResponse:
            settings, current, broken = self._changes.current()
            stage_id = component.stage_id()

            if self._stale(data, settings):
                return _conflict()

            if id in broken:
                raise Invalid.one(
                    "name",
                    "This component's stored row does not fit, so it cannot be changed; "
                    "delete it and build it again.",
                )

            entry = current.find(stage_id)
            before = None if entry is None else entry.component

            if before is None:
                return answers.not_found()

            enabled = current.is_enabled(stage_id)

            if enabled:
                # Judged as it would stand: a component that is on and now
                # allows before the stored rules is refused like such an order.
                others = [
                    other.component
                    for other in current.entries
                    if other.component is not None and other.component.id != id
                ]
                bans = PipelineChanges.temporary_bans(settings)
                findings = self._judge.judge(
                    self._firewall.catalog.layout(settings, [*others, component]), bans
                )
                mine = [
                    finding
                    for finding in findings
                    if finding.is_error() and stage_id in (finding.stage, finding.other)
                ]

                if mine:
                    return _refused(PipelineRefused(mine))

                # A deny turned into an allow above the stored rules lets in
                # what the bans kept out: confirmed like such an order.
                if _opens_up(self._judge.judge(current, bans), findings) and not self._confirmed(
                    call
                ):
                    return answers.confirm()

            if not self._firewall.components.update(component):
                return answers.not_found()

            self._record(
                call,
                AuditEvent.COMPONENT_UPDATED,
                component.name,
                before=_audited(before),
                after=_audited(component),
            )

            return PanelResponse.json(200, {"data": _component(component, enabled)})

        return self._exclusively(work)

    def delete(self, call: PanelCall) -> PanelResponse:
        """``DELETE /api/components/{id}``: the component and its place in the stored order.

        One whose stored row does not fit included; the stored order and
        switches then name no stage that is gone.
        """
        id = _id(call.params["id"])
        data = body(call.request)

        def work() -> PanelResponse:
            settings, current, broken = self._changes.current()

            if self._stale(data, settings):
                return _conflict()

            stage_id = f"{Component.ID_PREFIX}{id}"
            entry = current.find(stage_id)
            deleted = None if entry is None else entry.component
            problem = broken.get(id)

            if (deleted is None and problem is None) or not self._firewall.components.delete(id):
                return answers.not_found()

            update = self._firewall.update_settings()
            values: dict[str, object] = {}
            forget: list[str] = []

            for key in KEYS:
                ids = settings.strings(key)

                if settings.is_stored(key) and stage_id in ids:
                    left = [other for other in ids if other != stage_id]

                    if left:
                        values[key] = left
                    else:
                        forget.append(key)

            if values or forget:
                update(values, forget)

            # Without it, the stored order may be the default again: then it
            # is forgotten, so the configuration decides it once more.
            left_settings, layout, _ = self._changes.current()

            if left_settings.is_stored("pipeline.order") and not layout.moved():
                update({}, ["pipeline.order"])

            self._record(
                call,
                AuditEvent.COMPONENT_DELETED,
                stage_id if deleted is None else deleted.name,
                before=({"id": id, "broken": problem} if deleted is None else _audited(deleted)),
            )

            return PanelResponse(204, (), b"")

        return self._exclusively(work)

    def _state(self) -> PanelResponse:
        """The pipeline as it stands now, read afresh, with the findings and the version."""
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

    def _stale(self, data: dict[str, object], settings: Settings) -> bool:
        """Whether the change was made against a version someone has changed since."""
        version = validate(data, {"version": ("string", "max:64")}).get("version")

        return isinstance(version, str) and not hmac.compare_digest(
            self._changes.version(settings).encode(), version.encode("utf-8", "surrogateescape")
        )

    def _confirmed(self, call: PanelCall) -> bool:
        return self._auth.confirmed(call.session)

    def _exclusively(self, work: Callable[[], PanelResponse]) -> PanelResponse:
        """Run a change holding the pipeline's lock, one at a time."""
        with self._firewall.lock:
            return work()

    def _record(
        self,
        call: PanelCall,
        event: AuditEvent,
        target: str,
        *,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
    ) -> None:
        self._audit.record(
            call, event, AuditActor.account(call.account()), target, before=before, after=after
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
        # The stages built as the firewall builds them, in the layout tried.
        pipeline = self._firewall.pipeline
        trial = PipelineTrial(lambda entry: pipeline.build(entry, settings, layout))
        result = trial.run(layout, visitor)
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
        stages = StageFactory(self._firewall.pipeline.context(settings, layout))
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
        context = self._firewall.pipeline.context(settings, layout)
        match = StageFactory(context).probe_catalogue().find(visitor.normalized_path)
        routes = context.routes
        route = None if match is None or routes is None else routes.answering(visitor)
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


def _conflict() -> PanelResponse:
    return PanelResponse.json(
        409,
        {
            "message": "Someone else changed the pipeline meanwhile. Reload it and try again.",
            "stale": True,
        },
    )


def _refused(error: PipelineRefused) -> PanelResponse:
    """422 with the judge's findings: an order, or a component, the judge refuses."""
    message = str(error)

    return PanelResponse.json(
        422,
        {
            "message": message,
            "errors": {"order": [message]},
            "findings": [_finding(finding) for finding in error.findings],
        },
    )


def _opens_up(before: Sequence[OrderFinding], after: Sequence[OrderFinding]) -> bool:
    """Whether ``after`` brings in a finding that loosens the firewall that ``before`` lacks."""
    had = {(finding.problem, finding.stage, finding.other) for finding in before}

    return any(
        finding.problem.needs_confirmation()
        and (finding.problem, finding.stage, finding.other) not in had
        for finding in after
    )


def _key(error: ValueError, default: str) -> str:
    key = getattr(error, "key", None)

    return key if isinstance(key, str) else default


def _id(value: str) -> int:
    """A path's id as PHP's (int) cast reads it: its leading integer, else 0."""
    found = _ID.match(value)

    return 0 if found is None else int(found[1])


def _component_of(data: dict[str, object], id: int | None) -> Component:
    """The component in the request, checked by Component itself; 422 under the field at fault."""
    values = validate(
        data,
        {
            "name": ("required", "string", f"max:{Component.MAX_NAME}"),
            "description": ("string", f"max:{Component.MAX_DESCRIPTION}"),
            "match": ("required", "string"),
            "action": ("required", "string"),
            "conditions": ("required", "array", f"max:{Component.MAX_CONDITIONS}"),
        },
    )
    conditions = values["conditions"]

    if not isinstance(conditions, list):
        raise Invalid.one("conditions", "The conditions field must be a list.")

    for index, condition in enumerate(conditions):
        if not isinstance(condition, dict):
            raise Invalid.one(
                f"conditions.{index}", f"The conditions.{index} field must be an array."
            )

    try:
        # Only the fields Component reads are passed on: nothing else in the
        # request can reach the store.
        return Component.from_dict(
            {
                "name": values["name"],
                "description": values.get("description", ""),
                "match": values["match"],
                "action": values["action"],
                "conditions": conditions,
            },
            id,
        )
    except InvalidComponent as error:
        raise Invalid.one(error.field or "name", str(error)) from error


def _audited(component: Component) -> dict[str, object]:
    return {"id": component.id, **component.to_dict()}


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
