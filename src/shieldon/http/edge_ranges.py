"""The published address ranges of the edge networks."""

import contextlib
import json
import os
import re
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from importlib import resources
from typing import Final, final

from shieldon import _php
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.proxy_ranges import ProxyRanges
from shieldon.net.ip_address import inet_pton
from shieldon.net.ip_range import IpRange

# PCRE's \s without the u flag.
_SPACE: Final = re.compile(r"[ \t\n\x0b\f\r]+")


@final
class EdgeRanges:
    """The published address ranges of the edge networks.

    ``VisitorFactory.for_edge()`` trusts them as proxies.

    Shieldon ships them as data (``shieldon/http/ranges/<edge>.json``) and
    never fetches them on a request. They change from time to time, so a
    site refreshes them into a directory of its own (``load()`` prefers a
    file there), or into a store every server shares (``to_dict()`` and
    ``from_dict()``), from:

    - Cloudflare: https://api.cloudflare.com/client/v4/ips
      (https://developers.cloudflare.com/api/resources/ips/methods/list/);
    - AWS: the CLOUDFRONT_ORIGIN_FACING ranges of
      https://ip-ranges.amazonaws.com/ip-ranges.json, the servers CloudFront
      reaches origins from
      (https://docs.aws.amazon.com/vpc/latest/userguide/aws-ip-syntax.html);
    - Azure: the AzureFrontDoor.Backend service tag of the weekly "Azure IP
      Ranges and Service Tags" file, whose URL changes every week, so it is
      downloaded by hand
      (https://www.microsoft.com/download/details.aspx?id=56519,
      https://learn.microsoft.com/en-us/azure/frontdoor/origin-security);
    - Google publishes no feed: its load balancers connect from the ranges
      its documentation names (130.211.0.0/22, 35.191.0.0/16 and
      2600:2d00:1:1::/64, https://docs.cloud.google.com/load-balancing/docs/https),
      shipped as they are.

    The files are JSON (``export()``), read as data, never run.
    """

    # Where the published ranges are fetched from, for the edges that publish
    # them at a fixed address.
    SOURCES: Final = {
        "cloudflare": "https://api.cloudflare.com/client/v4/ips",
        "aws": "https://ip-ranges.amazonaws.com/ip-ranges.json",
    }

    # The page the Azure file is downloaded from.
    AZURE_DOWNLOAD: Final = "https://www.microsoft.com/download/details.aspx?id=56519"

    # The most ranges one edge may have: far above any provider's list, so a
    # wrong file is refused rather than trusted.
    MAX_RANGES: Final = 10_000

    @staticmethod
    def load(edge: TrustedEdge, directory: str | None = None) -> ProxyRanges:
        """The ranges for ``edge``.

        Those refreshed into ``directory`` when it has a readable file for
        it, the shipped ones otherwise (with the problem when a file there
        could not be used).
        """
        problem = None

        if directory:
            file = EdgeRanges.file(edge, directory)

            if os.path.isfile(file):
                try:
                    return _read(edge, _read_file(file), refreshed=True)
                except Exception as e:  # any failure falls back to the shipped list
                    problem = (
                        f"{file} could not be used ({e}); "
                        "the ranges Shieldon ships are used instead"
                    )

        return EdgeRanges.shipped(edge, problem)

    @staticmethod
    def shipped(edge: TrustedEdge, problem: str | None = None) -> ProxyRanges:
        """The ranges Shieldon ships for ``edge``.

        With ``problem`` saying why a refreshed copy was not used, when there
        is one.
        """
        text = resources.files("shieldon.http").joinpath("ranges", f"{edge.value}.json")
        shipped = _read(edge, _decode(text.read_text(encoding="utf-8")), refreshed=False)

        return ProxyRanges(edge, shipped.ranges, shipped.updated, shipped.source, False, problem)

    @staticmethod
    def from_dict(edge: TrustedEdge, data: object) -> ProxyRanges:
        """Refreshed ranges kept as ``to_dict()`` gave them, checked again as they are read.

        In a database row or a cache entry, say. Raises ValueError when
        ``data`` is not such a dict, or holds an invalid range.
        """
        if (
            not isinstance(data, Mapping)
            or not isinstance(data.get("updated"), str)
            or not isinstance(data.get("source"), str)
        ):
            msg = "not a list of ranges written by Shieldon"
            raise ValueError(msg)

        edited = data.get("edited")

        return ProxyRanges(
            edge,
            tuple(_canonical(edge, _strings(data.get("ranges")))),
            data["updated"],
            data["source"],
            True,
            edited=edited if isinstance(edited, str) else None,
        )

    @staticmethod
    def to_dict(
        edge: TrustedEdge,
        ranges: Sequence[str],
        updated: str,
        source: str,
        edited: str | None = None,
    ) -> dict[str, object]:
        """``ranges`` for ``from_dict()``, canonical and sorted.

        ``edited`` is when an administrator last changed them by hand, if
        ever. Raises ValueError when there is no range, too many, or an
        invalid one.
        """
        data: dict[str, object] = {
            "updated": updated,
            "source": source,
            "ranges": _canonical(edge, ranges),
        }
        if edited is not None:
            data["edited"] = edited
        return data

    @staticmethod
    def manual(edge: TrustedEdge, range: str) -> str:
        """A range an administrator adds to ``edge``'s list by hand, in canonical form.

        Held to more than a provider's list is: besides the width
        ``parse()`` refuses, a private, loopback, documentation or other
        special-purpose range (``EdgeSafety.RESERVED``) is refused, since no
        edge network connects from one; a load balancer of your own belongs
        in ``build(edge_proxies=...)`` instead.

        Raises ValueError when ``range`` is not a valid, public range an
        edge could connect from.
        """
        [cidr] = _canonical(edge, [range])
        parsed = IpRange.parse(cidr)

        for reserved in EdgeSafety.RESERVED:
            if parsed.overlaps(IpRange.parse(reserved)):
                msg = (
                    f'"{_php.trim(range)}" is a private or special-purpose range ({reserved}), '
                    f"not an address {edge.label()} connects from; list a load balancer of "
                    "your own in build(edge_proxies=...) instead."
                )
                raise ValueError(msg)

        return cidr

    @staticmethod
    def parse(edge: TrustedEdge, body: str) -> list[str]:
        """The ranges in a file the provider publishes, canonical and sorted.

        Cloudflare's API answer (or its plain list, one range a line), AWS's
        ip-ranges.json, Azure's service tags file. Raises ValueError when the
        file is not what ``edge`` publishes, holds no range or an invalid
        one, or Google is asked for.
        """
        document = _decode(body)
        data: object = document if isinstance(document, dict | list) else {}

        match edge:
            case TrustedEdge.CLOUDFLARE:
                if not data:
                    ranges = [r for r in _SPACE.split(_php.trim(body)) if r]
                else:
                    result = _get(data, "result")
                    ranges = _strings(_get(result, "ipv4_cidrs")) + _strings(
                        _get(result, "ipv6_cidrs")
                    )
            case TrustedEdge.AWS:
                ranges = _aws(data)
            case TrustedEdge.AZURE:
                ranges = _azure(data)
            case TrustedEdge.GOOGLE:
                msg = (
                    "Google publishes no list of its load balancers' ranges; "
                    "the ones in its documentation are shipped."
                )
                raise ValueError(msg)

        return _canonical(edge, ranges)

    @staticmethod
    def write(
        edge: TrustedEdge,
        ranges: Sequence[str],
        updated: str,
        source: str,
        directory: str,
        edited: str | None = None,
    ) -> str:
        """Write ``ranges`` as ``edge``'s file in ``directory``, atomically.

        A temporary file renamed over the old one, readable by its owner and
        group only (0640). ``edited`` is when an administrator last changed
        them by hand, if ever (the admin panel's edits). Returns the file's
        path. Raises ValueError when a range is invalid, RuntimeError when
        the file cannot be written.
        """
        contents = EdgeRanges.export(edge, _canonical(edge, ranges), updated, source, edited)
        file = EdgeRanges.file(edge, directory)

        if not os.path.isdir(directory):
            try:
                if os.path.exists(directory):
                    raise FileExistsError(directory)
                os.makedirs(directory, 0o755, exist_ok=True)
            except OSError:
                msg = f"The directory {directory} could not be created."
                raise RuntimeError(msg) from None

        temporary = None
        try:
            if os.path.isdir(file):
                raise IsADirectoryError(file)
            handle, temporary = tempfile.mkstemp(prefix=".edge-ranges-", dir=directory)
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(contents)
            os.chmod(temporary, 0o640)
            os.replace(temporary, file)
        except OSError:
            # Leave no temporary file behind.
            if temporary is not None:
                with contextlib.suppress(OSError):
                    os.unlink(temporary)
            msg = f"{file} could not be written."
            raise RuntimeError(msg) from None

        return file

    @staticmethod
    def export(
        edge: TrustedEdge,
        ranges: Sequence[str],
        updated: str,
        source: str,
        edited: str | None = None,
    ) -> str:
        """The JSON file that holds ``ranges``, as the shipped files are written.

        ``ranges`` are canonical and sorted (``parse()``); ``edited``, when
        given, is kept as ``from_dict()`` reads it.
        """
        document: dict[str, object] = {
            "_comment": (
                f"{edge.value}: written by shieldon.http.edge_ranges.EdgeRanges.export(); "
                "refresh it with EdgeRanges.parse() and EdgeRanges.write()."
            ),
            "updated": updated,
            "source": source,
            "ranges": list(ranges),
        }
        if edited is not None:
            document["edited"] = edited
        return json.dumps(document, indent=4, ensure_ascii=False) + "\n"

    @staticmethod
    def file(edge: TrustedEdge, directory: str) -> str:
        return directory.rstrip("/\\") + os.sep + edge.value + ".json"


def _read_file(file: str) -> object:
    try:
        with open(file, encoding="utf-8") as stream:
            return _decode(stream.read())
    except (OSError, UnicodeError):
        return None


def _decode(text: str) -> object:
    try:
        decoded: object = json.loads(text)
    except ValueError:
        return None
    return decoded


def _read(edge: TrustedEdge, data: object, refreshed: bool) -> ProxyRanges:
    """Raise ValueError when ``data`` does not hold a valid list."""
    ranges = EdgeRanges.from_dict(edge, data)

    if refreshed:
        return ranges
    return ProxyRanges(edge, ranges.ranges, ranges.updated, ranges.source)


def _get(value: object, key: str) -> object:
    return value.get(key) if isinstance(value, dict) else None


def _items(value: object) -> Iterable[object]:
    if isinstance(value, dict):
        return value.values()
    if isinstance(value, list):
        return value
    return ()


def _strings(values: object) -> list[str]:
    return [value for value in _items(values) if isinstance(value, str)]


def _aws(data: object) -> list[str]:
    ranges: list[str] = []

    for name, key in (("prefixes", "ip_prefix"), ("ipv6_prefixes", "ipv6_prefix")):
        for prefix in _items(_get(data, name)):
            entry = _get(prefix, key)
            if _get(prefix, "service") == "CLOUDFRONT_ORIGIN_FACING" and isinstance(entry, str):
                ranges.append(entry)

    return ranges


def _azure(data: object) -> list[str]:
    for tag in _items(_get(data, "values")):
        if _get(tag, "name") == "AzureFrontDoor.Backend":
            return _strings(_get(_get(tag, "properties"), "addressPrefixes"))

    return []


def _canonical(edge: TrustedEdge, ranges: Sequence[str]) -> list[str]:
    """``ranges`` in canonical CIDR form, without repeats, sorted.

    By address version, address and prefix. Raises ValueError when there is
    none, too many, or an invalid or too wide one.
    """
    if not ranges:
        msg = f"No {edge.label()} range was found."
        raise ValueError(msg)

    if len(ranges) > EdgeRanges.MAX_RANGES:
        msg = f"More than {EdgeRanges.MAX_RANGES} {edge.label()} ranges were given."
        raise ValueError(msg)

    parsed: dict[str, IpRange] = {}

    for entry in ranges:
        ip = IpRange.parse(_php.trim(entry))

        # A provider's range is never this wide; trusting one would let a
        # large part of the internet name its own address.
        if ip.prefix() < (8 if ip.is_ipv4() else 16):
            msg = f'"{entry}" is wider than any {edge.label()} range.'
            raise ValueError(msg)

        parsed[ip.cidr()] = ip

    def order(cidr: str) -> tuple[int, bytes, int]:
        ip = parsed[cidr]
        return (0 if ip.is_ipv4() else 1, inet_pton(cidr.split("/", 1)[0]) or b"", ip.prefix())

    return sorted(parsed, key=order)
