"""The Rules page's changes: an allow or a ban stored, replaced or lifted."""

from typing import Final, final

from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp
from shieldon.contracts.clock import Clock
from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.rule_type import RuleType
from shieldon.net.ip_address import IpAddress
from shieldon.panel.api import answers
from shieldon.panel.api.validation import Invalid, body, validate
from shieldon.panel.audit.audit_record import AuditActor
from shieldon.panel.audit.auditor import Auditor
from shieldon.panel.call import PanelCall
from shieldon.panel.firewall.edge_syncs import EdgeSyncs
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.response import PanelResponse
from shieldon.rules.rule import Rule

# The types an administrator stores: temporary bans are the firewall's own.
TYPES: Final = (RuleType.ALLOW.value, RuleType.DENY.value)
# What Laravel's boolean() reads as true.
_TRUE: Final = frozenset({"1", "true", "on", "yes"})


@final
class RulesApi:
    """``POST /api/rules``, ``PUT /api/rules/{ip}``, ``DELETE /api/rules/{ip}``.

    PHP: RuleController's store, update and destroy. Through the same
    actions as code: AllowIp and BanIp (for good, or for a number of
    seconds), UnbanIp and RevokeAllow, ResetCounters on the firewall's
    pipeline; on the firewall's RuleRepository, so its next request
    applies them. A change the edge should see runs a sync
    (``EdgeSyncs``, when ``edge.sync_on_change`` is on). Each change goes
    into the audit log, with the rule before and after.
    """

    __slots__ = ("_audit", "_clock", "_firewall", "_syncs")

    def __init__(
        self, firewall: PanelFirewall, clock: Clock, audit: Auditor, syncs: EdgeSyncs
    ) -> None:
        self._firewall = firewall
        self._syncs = syncs
        self._clock = clock
        self._audit = audit

    def create(self, call: PanelCall) -> PanelResponse:
        """A new rule; 409 when the address has one already (change it with PUT instead)."""
        given, kind, seconds = _input(body(call.request), with_ip=True)
        ip = IpAddress.canonical(given)

        if ip is None:
            raise Invalid.one("ip", f'"{given}" is not a valid IP address.')

        # Not atomic: two requests at once can both find no rule, and the
        # later save wins; both are an administrator's choice for the address.
        if self._firewall.rules.find(ip) is not None:
            return PanelResponse.json(409, {"message": f"{ip} already has a rule."})

        rule = self._save(ip, kind, seconds)
        self._record(call, AuditEvent.RULE_CREATED, ip, after=audited(rule))

        return PanelResponse.json(201, {"data": answers.rule(rule, self._clock.now())})

    def update(self, call: PanelCall) -> PanelResponse:
        """Store a rule for the address, replacing any it has; 404 for what is not an address."""
        ip = IpAddress.canonical(call.params["ip"])

        if ip is None:
            return answers.not_found()

        _, kind, seconds = _input(body(call.request), with_ip=False)
        before = self._firewall.rules.find(ip)
        rule = self._save(ip, kind, seconds)
        self._record(
            call,
            AuditEvent.RULE_CREATED if before is None else AuditEvent.RULE_UPDATED,
            ip,
            before=None if before is None else audited(before),
            after=audited(rule),
        )

        return PanelResponse.json(200, {"data": answers.rule(rule, self._clock.now())})

    def delete(self, call: PanelCall) -> PanelResponse:
        """Lift a ban or take an allow back; a ban's filter counts start over unless asked not to.

        ``reset_counters`` (true by default), in the query or the body.
        """
        ip = IpAddress.canonical(call.params["ip"])
        found = None if ip is None else self._firewall.rules.find(ip)

        if found is None:
            return answers.not_found()

        data = body(call.request)
        reset = _boolean(data.get("reset_counters", call.request.query.get("reset_counters")))
        rules = self._firewall.rules
        deleted = (
            RevokeAllow(rules, self._syncs)(found.ip)
            if found.type is RuleType.ALLOW
            else UnbanIp(rules, self._syncs)(found.ip)
        )

        if deleted is None:
            # Replaced or lifted meanwhile.
            return answers.not_found()

        counted = deleted.type is not RuleType.ALLOW and reset

        if counted:
            ResetCounters(self._firewall.pipeline)(deleted.ip)

        self._record(
            call,
            AuditEvent.RULE_DELETED,
            deleted.ip,
            before=audited(deleted),
            after={"reset_counters": counted},
        )

        return PanelResponse(204)

    def _save(self, ip: str, kind: str, seconds: int | None) -> Rule:
        # The address is canonical and _input() holds the seconds to the
        # range both actions take, so neither raises.
        if kind == RuleType.ALLOW.value:
            return AllowIp(self._firewall.rules, self._clock, self._syncs)(ip, seconds)

        return BanIp(self._firewall.rules, self._clock, self._syncs)(ip, seconds)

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


def audited(rule: Rule) -> dict[str, object]:
    """What the audit log keeps of a rule (PHP: AuditedValues::rule)."""
    return {
        "type": rule.type.value,
        "reason": rule.reason.value,
        "expires_at": answers.time(rule.expires_at),
    }


def _input(data: dict[str, object], *, with_ip: bool) -> tuple[str, str, int | None]:
    """The address (when asked for), the type and the seconds; Invalid as Laravel words it."""
    errors: dict[str, list[str]] = {}

    if with_ip:
        try:
            validate(data, {"ip": ("required", "string")})
        except Invalid as error:
            errors |= error.errors
    elif "ip" in data:
        errors["ip"] = ["The ip field is prohibited."]

    try:
        validate(data, {"type": ("required", "in:" + ",".join(TYPES))})
    except Invalid as error:
        errors |= error.errors

    seconds = _seconds(data.get("seconds"), errors)

    if errors:
        raise Invalid(errors)

    return str(data.get("ip", "")), str(data["type"]), seconds


def _seconds(value: object, errors: dict[str, list[str]]) -> int | None:
    """``seconds``: nullable, an integer from 1 to BanIp.MAX_SECONDS."""
    if value is None or value == "":
        return None

    number: int | None = None

    if isinstance(value, int) and not isinstance(value, bool):
        number = value
    elif isinstance(value, float) and value.is_integer():
        number = int(value)
    elif isinstance(value, str) and value.strip().lstrip("+-").isdigit():
        number = int(value.strip())

    if number is None:
        errors["seconds"] = ["The seconds field must be an integer."]
    elif number < 1:
        errors["seconds"] = ["The seconds field must be at least 1."]
    elif number > BanIp.MAX_SECONDS:
        errors["seconds"] = [f"The seconds field must not be greater than {BanIp.MAX_SECONDS}."]

    return number


def _boolean(value: object) -> bool:
    """Laravel's ``$request->boolean()``, true when not given."""
    if value is None:
        return True

    if isinstance(value, bool):
        return value

    return str(value).strip().lower() in _TRUE
