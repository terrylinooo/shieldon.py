"""Sends one request to an edge firewall's API, for the edge drivers."""

from collections.abc import Mapping
from typing import Protocol

from shieldon.edge.edge_response import EdgeResponse


class EdgeHttp(Protocol):
    """Sends one request to an edge firewall's API, for the edge drivers.

    Core ships ``UrllibEdgeHttp`` for any ``HttpClient``; a framework layer
    may send through its own HTTP client and reuse the drivers as they are.
    An implementation bounds the request with a timeout, never follows
    redirects (they would carry the credentials to another host), and never
    lets the headers or the body, which hold the credentials, into what it
    raises: build failures with EdgeSyncFailed's named constructors.
    """

    def send(
        self,
        provider: str,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: str = "",
    ) -> EdgeResponse:
        """Send one request and return the answer, whatever its status.

        ``provider`` is the service, for error messages, such as
        "Cloudflare". ``headers`` hold the credentials, and ``body`` may hold
        some too (a sign-in): both are secrets. Raises EdgeSyncFailed when the
        request cannot be built or sent.
        """
