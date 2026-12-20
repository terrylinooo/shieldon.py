"""Helpers for comparing IP addresses in their binary form."""

import ipaddress
from typing import Final, final

V4_MAPPED_PREFIX: Final = b"\0" * 10 + b"\xff\xff"


def inet_pton(ip: str) -> bytes | None:
    """The binary form of an IP address (4 or 16 bytes), or None when it is not one.

    It accepts what PHP's ``filter_var(FILTER_VALIDATE_IP)`` accepts: dotted
    IPv4 without leading zeros and IPv6 with an optional trailing IPv4 part,
    never a zone id (``fe80::1%eth0``), whitespace or a range. Unlike
    ``IpAddress.pack()`` it keeps IPv4-mapped IPv6 addresses as 16 bytes.
    """
    if "%" in ip or not ip.isascii():
        return None
    try:
        return ipaddress.ip_address(ip).packed
    except ValueError:
        return None


def inet_ntop(packed: bytes) -> str:
    """The text form of a 4- or 16-byte address, as glibc's inet_ntop() writes it.

    IPv6 is lower case with the longest run of two or more zero groups (the
    first on a tie) compressed; an address whose first 96 bits are zero, or
    an IPv4-mapped one, ends in dotted IPv4 (``::ffff:192.0.2.1``), as PHP
    on glibc prints them.
    """
    if len(packed) == 4:
        return ".".join(str(byte) for byte in packed)

    words = [int.from_bytes(packed[i : i + 2]) for i in range(0, 16, 2)]
    best_base, best_len = -1, 0
    base, length = -1, 0
    for i, word in enumerate(words):
        if word == 0:
            base, length = (i, 1) if base == -1 else (base, length + 1)
            if length > best_len:
                best_base, best_len = base, length
        else:
            base, length = -1, 0
    if best_len < 2:
        best_base, best_len = -1, 0

    out = ""
    for i, word in enumerate(words):
        if best_base != -1 and best_base <= i < best_base + best_len:
            if i == best_base:
                out += ":"
            continue
        if i != 0:
            out += ":"
        if i == 6 and best_base == 0 and (best_len == 6 or (best_len == 5 and words[5] == 0xFFFF)):
            out += inet_ntop(packed[12:])
            break
        out += f"{word:x}"
    if best_base != -1 and best_base + best_len == 8:
        out += ":"
    return out


@final
class IpAddress:
    """Helpers for comparing IP addresses in their binary form."""

    V4_MAPPED_PREFIX: Final = V4_MAPPED_PREFIX

    @staticmethod
    def pack(ip: str) -> bytes | None:
        """The canonical binary form of an IP address, or None when it is not one.

        IPv4-mapped IPv6 addresses (::ffff:192.0.2.1) collapse to their IPv4
        form, so a dual-stack server and an IPv4 list agree.
        """
        packed = inet_pton(ip)
        if packed is None:
            return None
        if len(packed) == 16 and packed.startswith(V4_MAPPED_PREFIX):
            return packed[12:]
        return packed

    @staticmethod
    def canonical(ip: str) -> str | None:
        """The canonical text form of an IP address, or None when it is not one.

        Lower case, IPv6 compressed, IPv4-mapped addresses as plain IPv4.
        """
        packed = IpAddress.pack(ip)
        return None if packed is None else inet_ntop(packed)

    @staticmethod
    def equals(a: str, b: str) -> bool:
        packed = IpAddress.pack(a)
        return packed is not None and packed == IpAddress.pack(b)

    @staticmethod
    def assert_ipv6_prefix(prefix: int) -> None:
        """Raise ValueError when the prefix is not between 1 and 128."""
        if prefix < 1 or prefix > 128:
            msg = f"An IPv6 prefix must be between 1 and 128, {prefix} given."
            raise ValueError(msg)

    @staticmethod
    def client_key(ip: str, ipv6_prefix: int = 64) -> str:
        """A stable key for per-client counters.

        IPv4 addresses are kept whole. IPv6 addresses are cut to their first
        ``ipv6_prefix`` bits, because one subscriber usually owns a whole /64
        and could otherwise rotate addresses to dodge every limit.
        """
        packed = IpAddress.pack(ip)
        if packed is None:
            return ip
        if len(packed) == 4:
            return inet_ntop(packed)

        network = mask(packed, ipv6_prefix)
        return inet_ntop(network) + (f"/{ipv6_prefix}" if ipv6_prefix < 128 else "")


def mask(packed: bytes, prefix: int) -> bytes:
    """The network part of a binary address: its first ``prefix`` bits, the rest zeroed."""
    bits = len(packed) * 8
    prefix = max(0, min(prefix, bits))
    netmask = ((1 << bits) - 1) ^ ((1 << (bits - prefix)) - 1)
    return (int.from_bytes(packed) & netmask).to_bytes(len(packed))
