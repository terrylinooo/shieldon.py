"""The panel's reads of the firewall: the dashboard, the edge, the rules and the log."""

from datetime import datetime
from typing import Final, final

from shieldon.contracts.clock import Clock
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.logs.log_query import LogQuery
from shieldon.net.ip_address import IpAddress
from shieldon.panel.api import answers
from shieldon.panel.api.query import MAX_PAGE, Field, checked, paging
from shieldon.panel.api.validation import Invalid
from shieldon.panel.call import PanelCall
from shieldon.panel.firewall.edge_setup import describe
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.response import PanelResponse
from shieldon.pipeline.pipeline_catalog import stage_name
from shieldon.queries.dashboard import Dashboard
from shieldon.rules.rule import Rule

# The most entries a page of the rules or the log holds.
MAX_PER_PAGE: Final = 100


@final
class FirewallApi:
    """``GET /api/dashboard``, ``/api/edge``, ``/api/rules``, ``/api/rules/{ip}``, ``/api/logs``.

    PHP: DashboardController, EdgeController::show, RuleController's
    index and show, LogController. Everything is read from the firewall's
    stores at each request; nothing is changed.
    """

    __slots__ = ("_clock", "_firewall")

    def __init__(self, firewall: PanelFirewall, clock: Clock) -> None:
        self._firewall = firewall
        self._clock = clock

    def dashboard(self, call: PanelCall) -> PanelResponse:
        """The figures of the Dashboard query and how the firewall is set up."""
        firewall = self._firewall
        settings = firewall.settings.load()
        static = firewall.settings.static()
        logs = static.get("logs")
        stats = Dashboard(firewall.rules, firewall.logs, self._clock)()

        return PanelResponse.json(
            200,
            {
                "stats": answers.dashboard(stats),
                "status": {
                    "enabled": static.get("enabled", True) is not False,
                    # The stages the firewall runs under these settings.
                    "stages": [
                        stage_name(entry) for entry in firewall.pipeline.layout(settings).enabled()
                    ],
                    "captcha_driver": settings.get("captcha.driver"),
                    "temporary_ban_seconds": settings.get("bans.temporary_seconds"),
                    "escalation": settings.get("bans.escalation.enabled"),
                    "logs": not (isinstance(logs, dict) and logs.get("enabled") is False),
                },
            },
        )

    def edge(self, call: PanelCall) -> PanelResponse:
        """How the edge firewalls are set up and what the last sync of each did."""
        firewall = self._firewall
        problems: dict[str, str] = {}
        drivers: list[str] = []
        dry_run = False
        cap = 1000

        try:
            settings = firewall.settings.load()
            problems = firewall.edge.providers(settings)[1]
            drivers = firewall.edge.drivers(settings)
            dry_run = settings.boolean("edge.dry_run", False)
            cap = settings.integer("edge.max_entries", 1000)
        except Exception as error:
            problems = {"edge": describe(error)}

        try:
            syncs: list[dict[str, object]] | None = [
                answers.edge_sync(record) for record in firewall.edge_state.syncs()
            ]
        except Exception:
            # The table is missing (migrate) or the database is down: the
            # panel still shows the setup.
            syncs = None

        edge = firewall.trusted_edge

        return PanelResponse.json(
            200,
            {
                "drivers": drivers,
                "dry_run": dry_run,
                "max_entries": cap,
                "problems": problems,
                "syncs": syncs,
                # The edge given to build(trusted_edge=...), whose ranges
                # Setup.visitors() trusts; None when the site's own
                # VisitorFactory decides the client's address.
                "trusted_proxy": None if edge is None else edge.value,
            },
        )

    def rules(self, call: PanelCall) -> PanelResponse:
        """The stored rules, newest first, or the rule of one address (``ip``)."""
        values = checked(
            call.request.query,
            {
                "ip": Field("string"),
                "type": Field("choice", choices=[member.value for member in RuleType]),
                "page": Field("integer", min=1, max=MAX_PAGE),
                "per_page": Field("integer", min=1, max=MAX_PER_PAGE),
            },
        )
        page, per_page = paging(values)
        kind = RuleType(str(values["type"])) if "type" in values else None
        now = self._clock.now()
        store = self._firewall.rules

        if "ip" in values:
            ip = _address(str(values["ip"]))
            found = store.find(ip)
            rules = (
                [] if found is None or (kind is not None and found.type is not kind) else [found]
            )

            return PanelResponse.json(
                200,
                {
                    "data": self._with_edge(rules, now),
                    "meta": answers.paging(len(rules), 1, per_page),
                },
            )

        return PanelResponse.json(
            200,
            {
                "data": self._with_edge(store.list(kind, per_page, (page - 1) * per_page), now),
                "meta": answers.paging(store.count(kind), page, per_page),
            },
        )

    def rule(self, call: PanelCall) -> PanelResponse:
        """One stored rule, by its address; 404 when it has none."""
        ip = IpAddress.canonical(call.params["ip"])
        found = None if ip is None else self._firewall.rules.find(ip)

        if found is None:
            return PanelResponse.json(404, {"message": "This address has no rule."})

        return PanelResponse.json(200, {"data": answers.rule(found, self._clock.now())})

    def logs(self, call: PanelCall) -> PanelResponse:
        """The firewall's log, newest first; ``since`` inclusive and ``until`` exclusive."""
        values = checked(
            call.request.query,
            {
                "ip": Field("string"),
                "action": Field("choice", choices=[member.value for member in Action]),
                "reason": Field("choice", choices=[member.value for member in Reason]),
                "since": Field("date"),
                "until": Field("date"),
                "page": Field("integer", min=1, max=MAX_PAGE),
                "per_page": Field("integer", min=1, max=MAX_PER_PAGE),
            },
        )
        page, per_page = paging(values)
        since = values.get("since")
        until = values.get("until")
        query = LogQuery(
            ip=_address(str(values["ip"])) if "ip" in values else None,
            action=Action(str(values["action"])) if "action" in values else None,
            reason=Reason(str(values["reason"])) if "reason" in values else None,
            since=since if isinstance(since, datetime) else None,
            until=until if isinstance(until, datetime) else None,
            limit=per_page,
            offset=(page - 1) * per_page,
        )
        store = self._firewall.logs

        return PanelResponse.json(
            200,
            {
                "data": [answers.log(entry) for entry in store.query(query)],
                "meta": answers.paging(store.count(query), page, per_page),
            },
        )

    def _with_edge(self, rules: list[Rule], now: datetime) -> list[dict[str, object]]:
        """The rules, each with where it stands at the edge; every ``edge`` null when unreadable."""
        try:
            edge = self._firewall.edge_status.for_rules(rules, self._firewall.settings.load())
        except Exception:
            edge = {}

        return [{**answers.rule(rule, now), "edge": edge.get(rule.ip)} for rule in rules]


def _address(ip: str) -> str:
    """The canonical form of ``ip``; Invalid (422 on ``ip``) for anything that is not an address."""
    canonical = IpAddress.canonical(ip)

    if canonical is None:
        raise Invalid.one("ip", f'"{ip}" is not a valid IP address.')

    return canonical
