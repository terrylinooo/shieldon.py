"""DNS lookups used by the rDNS and trusted bot rules."""

from typing import Protocol


class HostnameResolver(Protocol):
    """DNS lookups used by the rDNS and trusted bot rules.

    Implementations must not raise on lookup failures: a failed lookup is
    reported as "no record".
    """

    def hostname(self, ip: str) -> str | None:
        """The PTR hostname of an IP address, lower-cased without a trailing dot.

        None when there is no record or the lookup fails.
        """

    def addresses(self, hostname: str) -> list[str]:
        """The A and AAAA addresses of a hostname.

        An empty list when there are none or the lookup fails.
        """
