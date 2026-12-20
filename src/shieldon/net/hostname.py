"""Helpers for comparing DNS hostnames."""

from typing import final

from shieldon import _php


@final
class Hostname:
    """Helpers for comparing DNS hostnames."""

    @staticmethod
    def normalize(hostname: str) -> str:
        """Lower-case a hostname and drop the trailing dot of a fully qualified name."""
        return _php.lower(_php.trim(hostname).rstrip("."))

    @staticmethod
    def is_within(hostname: str, domain: str) -> bool:
        """Whether ``hostname`` is ``domain`` or one of its subdomains.

        "crawl-66-249-66-1.googlebot.com" is within "googlebot.com" (a leading
        dot is allowed, ".googlebot.com"), but "evilgooglebot.com" is not.
        """
        hostname = Hostname.normalize(hostname)
        domain = Hostname.normalize(_php.trim(domain).lstrip("."))

        if not hostname or not domain:
            return False

        return hostname == domain or hostname.endswith("." + domain)
