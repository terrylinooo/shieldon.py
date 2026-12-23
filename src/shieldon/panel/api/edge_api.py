"""The panel's read-only pages of the edge: a provider's test, its blocklist, the edges' ranges."""

import re
from typing import Final, final

from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.proxy_ranges import ProxyRanges
from shieldon.net.ip_address import IpAddress
from shieldon.net.ip_range import IpRange
from shieldon.panel.api import answers
from shieldon.panel.api.query import MAX_PAGE, Field, checked, paging
from shieldon.panel.api.validation import Invalid
from shieldon.panel.call import PanelCall
from shieldon.panel.firewall.edge_blocklist_view import VIEWS, EdgeBlocklistView
from shieldon.panel.firewall.edge_setup import DRIVERS, describe
from shieldon.panel.firewall.panel_firewall import PanelFirewall
from shieldon.panel.response import PanelResponse

# The most entries a page of a blocklist holds, and of an edge's ranges.
MAX_BLOCKLIST_PAGE: Final = 100
MAX_RANGES_PAGE: Final = 200
# What a blocklist's search may hold: an address or a part of one.
_SEARCH: Final = re.compile(r"[0-9A-Fa-f:./ ]*")


@final
class EdgeApi:
    """``POST /api/edge/test/{provider}``, ``GET /api/edge/blocklist/{provider}``, the ranges.

    PHP: EdgeController::test, EdgeBlocklistController::show and
    EdgeRangesController's index, show and check. Nothing is changed:
    the test reads the provider's list, the rest reads what the sync
    recorded, the bans and the ranges every server trusts.
    """

    __slots__ = ("_blocklist", "_firewall")

    def __init__(self, firewall: PanelFirewall, blocklist: EdgeBlocklistView) -> None:
        self._firewall = firewall
        self._blocklist = blocklist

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
        return PanelResponse.json(
            200,
            {
                # This port has no trusted proxy preset: the VisitorFactory
                # the site gives decides the client's address.
                "preset": None,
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

    @staticmethod
    def _summary(ranges: ProxyRanges) -> dict[str, object]:
        edge = ranges.edge
        ipv4 = sum(1 for cidr in ranges.ranges if ":" not in cidr)

        return {
            "edge": edge.value,
            "label": edge.label(),
            "active": False,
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
