"""The Edge firewalls page: a provider's test, the sync, its blocklist, the edges' ranges."""

import logging
import re
from collections.abc import Callable
from datetime import UTC
from typing import Final, final

from shieldon.actions.ban_ip import BanIp
from shieldon.actions.keep_off_edge import KeepOffEdge
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.unban_ip import UnbanIp
from shieldon.contracts.clock import Clock
from shieldon.enums.audit_event import AuditEvent
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.proxy_ranges import ProxyRanges
from shieldon.net.ip_address import IpAddress
from shieldon.net.ip_range import IpRange
from shieldon.panel.api import answers
from shieldon.panel.api.query import MAX_PAGE, Field, checked, paging
from shieldon.panel.api.rules_api import audited
from shieldon.panel.api.validation import Invalid, body, items, validate
from shieldon.panel.audit.audit_record import AuditActor
from shieldon.panel.audit.auditor import Auditor
from shieldon.panel.call import PanelCall
from shieldon.panel.firewall.edge_blocklist_view import VIEWS, EdgeBlocklistView
from shieldon.panel.firewall.edge_setup import DRIVERS, describe
from shieldon.panel.firewall.edge_syncs import EdgeSyncs
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.response import PanelResponse
from shieldon.settings.invalid_setting import InvalidSetting

# The most entries a page of a blocklist holds, and of an edge's ranges.
MAX_BLOCKLIST_PAGE: Final = 100
MAX_RANGES_PAGE: Final = 200
# What a blocklist's search may hold: an address or a part of one.
_SEARCH: Final = re.compile(r"[0-9A-Fa-f:./ ]*")
# The most addresses one change of a blocklist takes, and ranges one of an edge's.
MAX_BATCH: Final = 100
MAX_RANGES_BATCH: Final = 1000
LOGGER: Final = logging.getLogger("shieldon.panel")


@final
class EdgeApi:
    """``/api/edge/test``, ``/api/edge/sync``, ``/api/edge/blocklist``, ``/api/edge/ranges``.

    PHP: EdgeController's test and sync, EdgeBlocklistController,
    EdgeRangesController. The test reads the provider's list and changes
    nothing. A sync runs Core's SyncEdge now, in the request. The site's
    permanent bans are the one source of what is pushed, so a change to a
    blocklist is a change to them, through the Rules page's actions: an
    address added is a permanent ban (BanIp); one removed has its ban
    lifted (UnbanIp, its filter counts started over), or keeps it and goes
    into ``edge.never_block`` (KeepOffEdge). Each change goes into the
    audit log.
    """

    __slots__ = ("_audit", "_blocklist", "_clock", "_firewall", "_syncs")

    def __init__(
        self,
        firewall: PanelFirewall,
        blocklist: EdgeBlocklistView,
        clock: Clock,
        audit: Auditor,
        syncs: EdgeSyncs,
    ) -> None:
        self._firewall = firewall
        self._syncs = syncs
        self._blocklist = blocklist
        self._clock = clock
        self._audit = audit

    def sync(self, call: PanelCall) -> PanelResponse:
        """``POST /api/edge/sync``: push the bans to every provider switched on, now.

        PHP queues the sync (on its "sync" queue connection it runs before
        the answer, as here, ``EdgeSyncs``); ``queued`` is true once it
        ran. The dry run applies. 422 when no provider is switched on; 500
        when the sync could not run.
        """
        try:
            dry_run, _ = self._syncs.run()
        except ValueError as error:
            return PanelResponse.json(422, {"message": str(error)})
        except Exception as error:
            LOGGER.error("Shieldon's panel could not sync the edge: %s", type(error).__name__)

            return PanelResponse.json(
                500, {"message": f"The sync could not be queued: {describe(error)}"}
            )

        result: dict[str, object] = {"queued": True, "dry_run": dry_run}
        self._record(call, AuditEvent.EDGE_SYNC, None, after=result)

        return PanelResponse.json(200, result)

    def add_to_blocklist(self, call: PanelCall) -> PanelResponse:
        """``POST /api/edge/blocklist {ip}``: ban an address for good, which a sync pushes.

        A ban is for one address (the rules hold no ranges); 409 when the
        address has a rule already.
        """
        values = validate(body(call.request), {"ip": ("required", "string", "max:64")})
        given = str(values["ip"]).strip()

        if "/" in given:
            raise Invalid.one(
                "ip",
                f'"{given}" is a range. Bans are kept for one address each, so add the '
                "addresses one by one; a range can be kept off the edge with never_block, "
                "but not banned.",
            )

        ip = IpAddress.canonical(given)

        if ip is None:
            raise Invalid.one("ip", f'"{given}" is not a valid IP address.')

        rules = self._firewall.rules

        if rules.find(ip) is not None:
            return PanelResponse.json(
                409, {"message": f"{ip} already has a rule; change it on the Rules page."}
            )

        rule = BanIp(rules, self._clock, self._syncs)(ip)
        self._record(call, AuditEvent.BLOCKLIST_ADDED, ip, after=audited(rule))

        return PanelResponse.json(
            201,
            {"data": answers.rule(rule, self._clock.now()), "sync_on_change": self._on_change()},
        )

    def remove_from_blocklist(self, call: PanelCall) -> PanelResponse:
        """``POST /api/edge/blocklist/remove {addresses, keep_ban}``: off every edge at the sync.

        Without ``keep_ban`` the bans are lifted (and the filter counts
        start over); with it they stay and the addresses go into
        ``edge.never_block``.
        """
        data = body(call.request)
        validate(
            data,
            {"addresses": ("required", "array", f"max:{MAX_BATCH}"), "keep_ban": ("required",)},
        )
        keep = data["keep_ban"]

        if keep not in (True, False, 0, 1, "0", "1") or isinstance(keep, float):
            raise Invalid.one("keep_ban", "The keep ban field must be true or false.")

        addresses: list[str] = []
        listed = items(data["addresses"])

        for index, item in enumerate(listed):
            name = f"addresses.{index}"

            if not isinstance(item, str) or item.strip() == "":
                raise Invalid.one(
                    name,
                    f"The {name} field is required."
                    if item is None or item == ""
                    else f"The {name} field must be a string.",
                )

            if len(item) > 64:
                raise Invalid.one(name, f"The {name} field must not be greater than 64 characters.")

            if listed.index(item) != index:
                raise Invalid.one(name, f"The {name} field has a duplicate value.")

            ip = IpAddress.canonical(item)

            if ip is None:
                raise Invalid.one(name, f'"{item}" is not a valid IP address.')

            addresses.append(ip)

        if keep in (True, 1, "1"):
            try:
                never_block = KeepOffEdge(self._firewall.update_settings(self._syncs))(addresses)
            except ValueError as error:
                key = error.key if isinstance(error, InvalidSetting) else None
                raise Invalid.one(key or "addresses", str(error)) from error

            self._record(
                call,
                AuditEvent.BLOCKLIST_REMOVED,
                ", ".join(addresses),
                after={"kept_off": addresses},
            )

            return PanelResponse.json(
                200,
                {
                    "kept_off": addresses,
                    "never_block": never_block,
                    "sync_on_change": self._on_change(),
                },
            )

        lifted: list[str] = []
        missing: list[str] = []
        unban = UnbanIp(self._firewall.rules, self._syncs)
        reset = ResetCounters(self._firewall.pipeline)

        for ip in addresses:
            if unban(ip) is None:
                missing.append(ip)
                continue

            reset(ip)
            lifted.append(ip)

        if lifted:
            self._record(
                call, AuditEvent.BLOCKLIST_REMOVED, ", ".join(lifted), after={"lifted": lifted}
            )

        return PanelResponse.json(
            200, {"lifted": lifted, "missing": missing, "sync_on_change": self._on_change()}
        )

    def add_ranges(self, call: PanelCall) -> PanelResponse:
        """``POST /api/edge/ranges/{edge} {ranges}``: ranges added by hand to those in force.

        Each held to ``EdgeRanges.manual()``: no private or special-purpose
        range, none wider than a provider has.
        """
        edge = TrustedEdge(call.params["edge"])
        given = _ranges(body(call.request))

        def change() -> PanelResponse:
            current = self._read(edge)
            new = [
                cidr
                for cidr in dict.fromkeys(EdgeRanges.manual(edge, entry) for entry in given)
                if cidr not in current.ranges
            ]
            now = current

            if new:
                now = self._firewall.edge_ranges.put(
                    edge, [*current.ranges, *new], current.updated, current.source, self._today()
                )

            self._record(
                call,
                AuditEvent.RANGES_ADDED,
                edge.value,
                after={"ranges": given, "added": len(new)},
            )

            return PanelResponse.json(200, {"added": len(new), "edge": self._summary(now)})

        return _ranges_change(change)

    def remove_ranges(self, call: PanelCall) -> PanelResponse:
        """``DELETE /api/edge/ranges/{edge} {ranges}``: ranges taken out; at least one stays."""
        edge = TrustedEdge(call.params["edge"])
        given = _ranges(body(call.request))

        def change() -> PanelResponse:
            current = self._read(edge)
            gone = {IpRange.parse(entry).cidr() for entry in given}
            left = [cidr for cidr in current.ranges if cidr not in gone]
            removed = len(current.ranges) - len(left)

            if removed == 0:
                msg = f"None of these ranges is in the {edge.label()} list."
                raise ValueError(msg)

            if not left:
                msg = (
                    f"At least one {edge.label()} range must stay; reset to the ranges "
                    "Shieldon ships instead."
                )
                raise ValueError(msg)

            now = self._firewall.edge_ranges.put(
                edge, left, current.updated, current.source, self._today()
            )
            self._record(
                call,
                AuditEvent.RANGES_REMOVED,
                edge.value,
                after={"ranges": given, "removed": removed},
            )

            return PanelResponse.json(200, {"removed": removed, "edge": self._summary(now)})

        return _ranges_change(change)

    def reset_ranges(self, call: PanelCall) -> PanelResponse:
        """``POST /api/edge/ranges/{edge}/reset``: back to the ranges Shieldon ships."""
        edge = TrustedEdge(call.params["edge"])

        return _ranges_change(
            lambda: self._replaced(
                call, AuditEvent.RANGES_RESET, edge, lambda: self._firewall.edge_ranges.forget(edge)
            )
        )

    def refresh_ranges(self, call: PanelCall) -> PanelResponse:
        """``POST /api/edge/ranges/{edge}/refresh``: the provider's published list, edits included.

        Cloudflare and AWS, fetched through ``PanelOptions.edge_http``;
        Azure's file moves every week and Google publishes none (422).
        """
        edge = TrustedEdge(call.params["edge"])

        def refresh() -> ProxyRanges:
            source = EdgeRanges.SOURCES.get(edge.value)

            if source is None:
                msg = (
                    "Google publishes no list of its load balancers' ranges: Shieldon ships "
                    "the ones its documentation names."
                    if edge is TrustedEdge.GOOGLE
                    else 'Download the "Azure IP Ranges and Service Tags" file from '
                    f"{EdgeRanges.AZURE_DOWNLOAD} and refresh it with EdgeRanges.parse() and "
                    "EdgeRanges.write()."
                )
                raise ValueError(msg)

            answer = self._firewall.edge.http.send(
                edge.label(), "GET", source, {"Accept": "application/json"}
            )

            if not answer.is_successful():
                msg = f"{source} answered with HTTP {answer.status}."
                raise RuntimeError(msg)

            ranges = EdgeRanges.parse(edge, answer.body)

            return self._firewall.edge_ranges.put(edge, ranges, self._today(), source)

        return _ranges_change(
            lambda: self._replaced(call, AuditEvent.RANGES_REFRESHED, edge, refresh)
        )

    def _replaced(
        self,
        call: PanelCall,
        event: AuditEvent,
        edge: TrustedEdge,
        replace: Callable[[], ProxyRanges],
    ) -> PanelResponse:
        """The edge's ranges replaced as a whole, how many there were recorded before and after."""
        before = self._read(edge)
        after = replace()
        self._record(call, event, edge.value, before=_counts(before), after=_counts(after))

        return PanelResponse.json(200, {"edge": self._summary(after)})

    def _today(self) -> str:
        return self._clock.now().astimezone(UTC).strftime("%Y-%m-%d")

    def _on_change(self) -> bool:
        return self._firewall.settings.load().boolean("edge.sync_on_change", True)

    def _record(
        self,
        call: PanelCall,
        event: AuditEvent,
        target: str | None,
        *,
        before: dict[str, object] | None = None,
        after: dict[str, object] | None = None,
    ) -> None:
        self._audit.record(
            call, event, AuditActor.account(call.account()), target, before=before, after=after
        )

    def test_provider(self, call: PanelCall) -> PanelResponse:
        """Build the provider from the settings in force, switched on or not, and read its list.

        A failure is a result, not an error: 200 with ``ok`` false and a
        safe message, never a credential.
        """
        name = call.params["provider"]

        try:
            edge = self._firewall.edge.provider(self._firewall.settings.load(), name)
            held = edge.read().count()
        except Exception as error:
            return PanelResponse.json(
                200, {"ok": False, "provider": DRIVERS[name], "message": describe(error)}
            )

        return PanelResponse.json(200, {"ok": True, "provider": edge.provider(), "held": held})

    def blocklist(self, call: PanelCall) -> PanelResponse:
        """One provider's blocklist, a page at a time; 404 for a provider not switched on."""
        values = checked(
            call.request.query,
            {
                "view": Field("choice", choices=VIEWS),
                "search": Field("string", max=64),
                "page": Field("integer", min=1, max=MAX_PAGE),
                "per_page": Field("integer", min=1, max=MAX_BLOCKLIST_PAGE),
            },
        )
        search = str(values.get("search", ""))

        if _SEARCH.fullmatch(search) is None:
            raise Invalid.one(
                "search",
                "Search by an address or a part of one: digits, a to f, dots, colons and a slash.",
            )

        name = call.params["provider"]
        settings = self._firewall.settings.load()

        if name not in self._firewall.edge.drivers(settings):
            return PanelResponse.json(404, {"message": ""})

        page, per_page = paging(values, 50)

        return PanelResponse.json(
            200,
            self._blocklist.page(
                name, str(values.get("view", "held")), search, page, per_page, settings
            ),
        )

    def ranges(self, call: PanelCall) -> PanelResponse:
        """Each edge network, its ranges counted."""
        trusted = self._firewall.trusted_edge

        return PanelResponse.json(
            200,
            {
                # The edge given to build(trusted_edge=...); None when the
                # site's own VisitorFactory decides the client's address.
                "preset": None if trusted is None else trusted.value,
                "edges": [self._summary(self._read(edge)) for edge in TrustedEdge],
            },
        )

    def edge_ranges(self, call: PanelCall) -> PanelResponse:
        """One edge network's ranges, a page at a time; ``search`` keeps those holding it."""
        values = checked(
            call.request.query,
            {
                "search": Field("string", max=64),
                "page": Field("integer", min=1, max=MAX_PAGE),
                "per_page": Field("integer", min=1, max=MAX_RANGES_PAGE),
            },
        )
        ranges = self._read(TrustedEdge(call.params["edge"]))
        search = str(values.get("search", "")).strip().lower()
        page, per_page = paging(values, 100)
        matching = [cidr for cidr in ranges.ranges if search in cidr]
        start = (page - 1) * per_page

        return PanelResponse.json(
            200,
            {
                "data": matching[start : start + per_page],
                "meta": {
                    **answers.paging(len(matching), page, per_page),
                    "edge": self._summary(ranges),
                },
            },
        )

    def check_range(self, call: PanelCall) -> PanelResponse:
        """Whether an address is inside the edge's ranges, and the range that holds it."""
        given = call.request.query.get("ip", "")

        if given == "":
            raise Invalid.one("ip", "The ip field is required.")

        values = checked(call.request.query, {"ip": Field("string", max=64)})
        ip = IpAddress.canonical(str(values["ip"]))

        if ip is None:
            raise Invalid.one("ip", f'"{given}" is not a valid IP address.')

        holder = next(
            (
                cidr
                for cidr in self._read(TrustedEdge(call.params["edge"])).ranges
                if IpRange.parse(cidr).contains(ip)
            ),
            None,
        )

        return PanelResponse.json(200, {"ip": ip, "inside": holder is not None, "range": holder})

    def _read(self, edge: TrustedEdge) -> ProxyRanges:
        return self._firewall.edge_ranges.ranges(edge)

    def _summary(self, ranges: ProxyRanges) -> dict[str, object]:
        edge = ranges.edge
        ipv4 = sum(1 for cidr in ranges.ranges if ":" not in cidr)

        return {
            "edge": edge.value,
            "label": edge.label(),
            "active": edge is self._firewall.trusted_edge,
            "refreshed": ranges.refreshed,
            "edited": ranges.edited,
            "updated": ranges.updated,
            "source": ranges.source,
            "problem": ranges.problem,
            "ipv4": ipv4,
            "ipv6": len(ranges.ranges) - ipv4,
            # Cloudflare and AWS publish their lists at a fixed address.
            "refreshable": edge.value in EdgeRanges.SOURCES,
            "published": EdgeRanges.SOURCES.get(edge.value)
            or (EdgeRanges.AZURE_DOWNLOAD if edge is TrustedEdge.AZURE else None),
        }


def _ranges(data: dict[str, object]) -> list[str]:
    """The ranges a change names: 1 to ``MAX_RANGES_BATCH`` strings of at most 64 characters."""
    validate(data, {"ranges": ("required", "array", f"max:{MAX_RANGES_BATCH}")})
    listed = items(data["ranges"])

    for index, item in enumerate(listed):
        name = f"ranges.{index}"

        if item is None or item == "":
            raise Invalid.one(name, f"The {name} field is required.")

        if not isinstance(item, str):
            raise Invalid.one(name, f"The {name} field must be a string.")

        if len(item) > 64:
            raise Invalid.one(name, f"The {name} field must not be greater than 64 characters.")

    return [str(item) for item in listed]


def _ranges_change(change: Callable[[], PanelResponse]) -> PanelResponse:
    """A change of an edge's ranges: a range refused is 422 under ``ranges``, a failure 502."""
    try:
        return change()
    except ValueError as error:
        raise Invalid.one("ranges", str(error)) from error
    except Exception as error:
        LOGGER.error("Shieldon's panel could not change the edge ranges: %s", type(error).__name__)

        return PanelResponse.json(502, {"message": str(error)})


def _counts(ranges: ProxyRanges) -> dict[str, object]:
    return {"source": ranges.source, "ranges": len(ranges.ranges)}
