"""An edge network the site sits behind, for reading the real client IP."""

from enum import StrEnum
from typing import Self

from shieldon import _php


class TrustedEdge(StrEnum):
    """An edge network the site sits behind, for reading the real client IP.

    ``VisitorFactory.for_edge()`` trusts its published ranges (EdgeRanges) as
    proxies and reads the client's address from its header.

    - Cloudflare sends CF-Connecting-IP
      (https://developers.cloudflare.com/fundamentals/reference/http-headers/).
    - Amazon CloudFront appends the viewer to X-Forwarded-For; an Application
      Load Balancer behind it appends CloudFront's address, so add the load
      balancer's subnet to the proxies
      (https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/RequestAndResponseBehaviorCustomOrigin.html).
    - Google's external Application Load Balancer appends "client, load
      balancer" to X-Forwarded-For, so one entry after the client is skipped
      (https://docs.cloud.google.com/load-balancing/docs/https).
    - Azure Front Door sends X-Azure-SocketIP, the address that connected to
      it, which its SocketAddr WAF rules compare too; X-Azure-ClientIP can be
      written by the client
      (https://learn.microsoft.com/en-us/azure/frontdoor/front-door-http-headers-protocol).
    """

    CLOUDFLARE = "cloudflare"
    AWS = "aws"
    GOOGLE = "google"
    AZURE = "azure"

    @classmethod
    def from_name(cls, name: str) -> Self:
        """The edge named ``name``, case-insensitive; "gcp" is Google.

        Raises ValueError for any other name.
        """
        name = _php.lower(_php.trim(name))
        try:
            return cls("google" if name == "gcp" else name)
        except ValueError:
            msg = (
                "The trusted proxy preset must be cloudflare, aws, google (or gcp) or azure, "
                f'"{name}" given.'
            )
            raise ValueError(msg) from None

    def header(self) -> str:
        """The header that carries the client's address."""
        match self:
            case TrustedEdge.CLOUDFLARE:
                return "CF-Connecting-IP"
            case TrustedEdge.AZURE:
                return "X-Azure-SocketIP"
            case TrustedEdge.AWS | TrustedEdge.GOOGLE:
                return "X-Forwarded-For"

    def trailing_hops(self) -> int:
        """Entries the edge appends to X-Forwarded-For after the client's address.

        Google's load balancer adds its own.
        """
        return 1 if self is TrustedEdge.GOOGLE else 0

    def label(self) -> str:
        """The network's name, for messages."""
        match self:
            case TrustedEdge.CLOUDFLARE:
                return "Cloudflare"
            case TrustedEdge.AWS:
                return "Amazon CloudFront"
            case TrustedEdge.GOOGLE:
                return "Google Cloud Load Balancing"
            case TrustedEdge.AZURE:
                return "Azure Front Door"
