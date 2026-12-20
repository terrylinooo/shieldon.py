"""The forward half of forward-confirmed reverse DNS (FCrDNS)."""

from typing import final

from shieldon.contracts.hostname_resolver import HostnameResolver
from shieldon.net.ip_address import IpAddress


@final
class ForwardConfirmation:
    """The forward half of forward-confirmed reverse DNS (FCrDNS).

    A PTR record is chosen by whoever controls the address's reverse zone,
    so on its own it proves nothing. The hostname's A and AAAA records are
    chosen by the owner of the domain; when they point back to the address,
    the domain owner vouches for it.
    """

    @staticmethod
    def points_back(resolver: HostnameResolver, hostname: str, ip: str) -> bool:
        """Whether ``hostname`` resolves to ``ip``."""
        return any(IpAddress.equals(address, ip) for address in resolver.addresses(hostname))
