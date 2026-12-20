"""The decoy URLs of one site, as the trap file holds them."""

import json
import re
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import ClassVar, Final, final

from shieldon import _php
from shieldon.honeypot.invalid_trap_file import InvalidTrapFile
from shieldon.honeypot.trap import Trap
from shieldon.inspection.visitor import Visitor

_GENERATED_AT: Final = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})"
)
# PHP's json_decode() messages, so problem() reads alike on both sides.
_SYNTAX_ERROR: Final = "Syntax error"
_DEPTH_ERROR: Final = "Maximum stack depth exceeded"
_UTF8_ERROR: Final = "Malformed UTF-8 characters, possibly incorrectly encoded"


@final
class TrapSet:
    """The decoy URLs of one site, as the trap file holds them (TrapFile).

    ::

        {
            "version": 1,
            "generated_at": "2026-12-13T08:00:00+00:00",
            "traps": [
                {"path": "/api/v2/payments/apple-pay/validate-merchant/7f3a9c2e",
                 "family": "apple-pay", "name": "paymentsApplePayValidateMerchant"}
            ]
        }

    The server matches requests against it (``match()``), and the front-end
    build puts the same paths in the site's scripts, so the file is
    committed with the app and both read the same one.

    A request matches a trap when either reading of its path (the router's
    or the resolved one, see RequestPath) is the trap's path, without regard
    to letter case, whatever the method. Both readings have the query string
    and a trailing "/" dropped and are decoded once, so
    "/API/V2/Payments%2Fapple-pay/.../?x=1" matches too. Each request costs
    two dictionary lookups.

    ``generated_at`` keeps the offset it was written with.
    """

    VERSION: ClassVar[int] = 1
    MAX_TRAPS: ClassVar[int] = 500
    # How deep the JSON may nest, as PHP's json_decode() counts (a value
    # inside the innermost array is a level too): the file needs 4.
    MAX_DEPTH: ClassVar[int] = 8
    # "generated_at": an ISO 8601 date and time with its offset, as
    # to_json() writes it. Relative words ("now") are refused, as the Vite
    # plugin refuses them.
    GENERATED_AT: ClassVar[re.Pattern[str]] = _GENERATED_AT

    def __init__(self, traps: Iterable[Trap], generated_at: datetime) -> None:
        """Raise InvalidTrapFile when there is no trap, too many, or two with the same path.

        Raise ValueError when ``generated_at`` is naive.
        """
        if generated_at.utcoffset() is None:
            msg = "The time a trap set was generated at needs a time zone."
            raise ValueError(msg)

        by_key: dict[str, Trap] = {}

        for trap in traps:
            if trap.key() in by_key:
                msg = f'The trap "{trap.path}" is listed twice.'
                raise InvalidTrapFile(msg)

            by_key[trap.key()] = trap

        if not by_key or len(by_key) > self.MAX_TRAPS:
            msg = f"A trap file holds from 1 to {self.MAX_TRAPS} traps, {len(by_key)} given."
            raise InvalidTrapFile(msg)

        self._by_key = by_key
        self.traps: tuple[Trap, ...] = tuple(by_key.values())
        self.generated_at = generated_at

    def match(self, visitor: Visitor) -> Trap | None:
        """The trap the visitor asked for, or None."""
        return self._by_key.get(_php.lower(visitor.router_path)) or self._by_key.get(
            _php.lower(visitor.normalized_path)
        )

    def has(self, path: str) -> bool:
        """Whether ``path`` is one of the traps, without regard to letter case."""
        return _php.lower(path) in self._by_key

    @classmethod
    def from_json(cls, json_text: str | bytes) -> "TrapSet":
        """Raise InvalidTrapFile when the JSON is not a trap file of this version."""
        data = _decode(json_text, cls.MAX_DEPTH)

        # 1.0 is 1 to JavaScript, so the Vite plugin reads it: read it too.
        version = data.get("version") if isinstance(data, dict) else None

        if (
            not isinstance(data, dict)
            or isinstance(version, bool)
            or not isinstance(version, int | float)
            or version != cls.VERSION
        ):
            msg = f'The trap file must be an object with "version": {cls.VERSION}.'
            raise InvalidTrapFile(msg)

        time = _time(data.get("generated_at"))

        if time is None:
            msg = (
                'The trap file needs "generated_at", a date and time such as '
                '"2026-12-13T08:00:00+00:00".'
            )
            raise InvalidTrapFile(msg)

        entries = _php_list(data.get("traps"))

        if entries is None:
            msg = 'The trap file needs "traps", a list.'
            raise InvalidTrapFile(msg)

        traps: list[Trap] = []

        for number, entry in enumerate(entries, start=1):
            fields = entry if isinstance(entry, dict) else {}
            path, family, name = (fields.get(key) for key in ("path", "family", "name"))

            if (
                not isinstance(path, str)
                or not isinstance(family, str)
                or not isinstance(name, str)
            ):
                msg = f'Trap {number} needs a "path", a "family" and a "name", each a string.'
                raise InvalidTrapFile(msg)

            traps.append(Trap(path, family, name))

        return cls(traps, time)

    def to_json(self) -> str:
        """The trap file: pretty-printed JSON, slashes unescaped, ending with a newline."""
        document = {
            "version": self.VERSION,
            "generated_at": _atom(self.generated_at),
            "traps": [trap.to_dict() for trap in self.traps],
        }

        return json.dumps(document, indent=4) + "\n"


def _decode(json_text: str | bytes, max_depth: int) -> object:
    if isinstance(json_text, bytes):
        try:
            json_text = json_text.decode("utf-8")
        except UnicodeDecodeError:
            raise _not_json(_UTF8_ERROR) from None

    try:
        data: object = json.loads(json_text, parse_constant=_refuse_constant)
    except RecursionError:
        raise _not_json(_DEPTH_ERROR) from None
    except ValueError:
        raise _not_json(_SYNTAX_ERROR) from None

    if _nests_to(data, max_depth):
        raise _not_json(_DEPTH_ERROR)

    return data


def _not_json(reason: str) -> InvalidTrapFile:
    return InvalidTrapFile("The trap file is not valid JSON: " + reason)


def _refuse_constant(name: str) -> object:
    """JSON has no NaN or Infinity, which Python's json module would read."""
    raise ValueError(name)


def _nests_to(value: object, depth: int) -> bool:
    """Whether arrays and objects nest ``depth`` deep in ``value``, without recursion."""
    pending: list[tuple[object, int]] = [(value, 1)]

    while pending:
        item, level = pending.pop()

        if isinstance(item, dict):
            children: list[object] = list(item.values())
        elif isinstance(item, list):
            children = item
        else:
            continue

        if level >= depth:
            return True

        pending.extend((child, level + 1) for child in children)

    return False


def _php_list(value: object) -> list[object] | None:
    """``value`` as a list when PHP's json_decode() reads it as one (array_is_list()).

    An object whose keys are "0", "1", ... in order is a list to PHP, and so
    is an empty object.
    """
    if isinstance(value, list):
        return value

    if isinstance(value, dict) and list(value) == [str(index) for index in range(len(value))]:
        return list(value.values())

    return None


def _time(value: object) -> datetime | None:
    if not isinstance(value, str) or _GENERATED_AT.fullmatch(value) is None:
        return None

    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _atom(time: datetime) -> str:
    """PHP's DATE_ATOM: "2026-12-13T08:00:00+00:00", whole seconds."""
    offset = time.utcoffset() or timedelta()
    minutes = int(offset.total_seconds()) // 60
    sign = "-" if minutes < 0 else "+"
    hours, minutes = divmod(abs(minutes), 60)

    return (
        f"{time.year:04d}-{time.month:02d}-{time.day:02d}T"
        f"{time.hour:02d}:{time.minute:02d}:{time.second:02d}{sign}{hours:02d}:{minutes:02d}"
    )
