"""Checks and encodings the EdgeStateRepository implementations share."""

import json
import re
from collections.abc import Iterable, Mapping
from typing import Final, final

from shieldon import _php
from shieldon.net.ip_address import IpAddress

_SEARCH: Final = re.compile(r"[0-9a-f:./]*")
# A key PHP's json_decode() turns into an int: a decimal integer in range.
_PHP_INT_KEY: Final = re.compile(r"0|-?[1-9][0-9]*")
_INT_MIN: Final = -(2**63)
_INT_MAX: Final = 2**63 - 1


@final
class EdgeStateValues:
    """Checks and encodings the ``EdgeStateRepository`` implementations share.

    So every store keeps the same values. Internal to Shieldon.
    """

    # The longest provider name kept, in UTF-8 bytes.
    MAX_NAME: Final = 64
    # Rows read or written per statement.
    CHUNK: Final = 500

    @staticmethod
    def check_name(name: str) -> str:
        """PHP's ``assertName()``: ValueError when ``name`` is empty or longer than MAX_NAME."""
        if name == "" or len(name.encode("utf-8", "surrogatepass")) > EdgeStateValues.MAX_NAME:
            msg = (
                "An edge provider's name must be 1 to "
                f"{EdgeStateValues.MAX_NAME} bytes long to be recorded."
            )
            raise ValueError(msg)

        return name

    @staticmethod
    def search(search: str) -> str | None:
        """``search`` as ``entries()`` compares it.

        Lower case and trimmed, a whole address in its canonical form, or
        None when it holds a character no canonical CIDR has (so it matches
        nothing; LIKE wildcards never get through).
        """
        search = _php.lower(_php.trim(search))
        search = IpAddress.canonical(search) or search

        return search if _SEARCH.fullmatch(search) is not None else None

    @staticmethod
    def encode_excluded(excluded: Mapping[str, int]) -> str:
        """The exclusions as a JSON object sorted by key, written as PHP's ``json_encode()``."""
        ordered = dict(sorted(excluded.items()))
        # PHP escapes "/", which can only occur inside a JSON string.
        return json.dumps(ordered, separators=(",", ":")).replace("/", "\\/")

    @staticmethod
    def decode_excluded(text: str) -> dict[str, int]:
        """The counts by name of a stored exclusions object; anything else is dropped."""
        try:
            decoded: object = json.loads(text)
        except (ValueError, RecursionError):
            return {}

        if not isinstance(decoded, dict) or _php.nests_to(decoded, 4):
            return {}

        return {
            why: count
            for why, count in decoded.items()
            if not _php_int(why) and type(count) is int and _INT_MIN <= count <= _INT_MAX
        }

    @staticmethod
    def diff(stored: Iterable[str], held: Iterable[str]) -> tuple[list[str], list[str]]:
        """What to delete from and insert into ``stored`` to make it ``held``."""
        stored_keys = dict.fromkeys(stored)
        held_keys = dict.fromkeys(held)

        return (
            [cidr for cidr in stored_keys if cidr not in held_keys],
            [cidr for cidr in held_keys if cidr not in stored_keys],
        )

    @staticmethod
    def sorted(holders: Mapping[str, Iterable[str]]) -> dict[str, list[str]]:
        """``holders`` with each list sorted and the CIDRs sorted."""
        return {cidr: sorted(names) for cidr, names in sorted(holders.items())}


def _php_int(key: str) -> bool:
    """Whether PHP's ``json_decode()`` turns the object key ``key`` into an int."""
    return _PHP_INT_KEY.fullmatch(key) is not None and _INT_MIN <= int(key) <= _INT_MAX
