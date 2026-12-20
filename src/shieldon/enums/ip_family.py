"""The IP version of an address or range."""

from enum import StrEnum


class IpFamily(StrEnum):
    """The IP version of an address or range.

    Some edge firewalls keep the two apart (AWS WAF has one IP set per version).
    """

    V4 = "ipv4"
    V6 = "ipv6"
