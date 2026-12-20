"""Which log entries to read, and which page of them."""

from dataclasses import dataclass
from datetime import datetime
from typing import final

from shieldon.clock.timestamp import Timestamp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.logs.log_entry import LogEntry
from shieldon.net.ip_address import IpAddress
from shieldon.storage.paging import Paging


@final
@dataclass(frozen=True, slots=True, init=False)
class LogQuery:
    """Which log entries to read, and which page of them.

    Every filter is optional. ``since`` is inclusive and ``until``
    exclusive, to the second.
    """

    ip: str | None
    action: Action | None
    reason: Reason | None
    since: datetime | None
    until: datetime | None
    limit: int
    offset: int

    def __init__(
        self,
        ip: str | None = None,
        action: Action | None = None,
        reason: Reason | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> None:
        """Raise ValueError when the IP is not valid or the page is out of bounds.

        The limit must be between 1 and ``Paging.MAX_LIMIT``, the offset not
        negative.
        """
        canonical = None if ip is None else IpAddress.canonical(ip)
        if ip is not None and canonical is None:
            msg = f'"{ip}" is not a valid IP address.'
            raise ValueError(msg)

        Paging.check(limit, offset)

        fields = {
            "ip": canonical,
            "action": action,
            "reason": reason,
            "since": None if since is None else Timestamp.truncate(since),
            "until": None if until is None else Timestamp.truncate(until),
            "limit": limit,
            "offset": offset,
        }
        for name, value in fields.items():
            object.__setattr__(self, name, value)

    def matches(self, entry: LogEntry) -> bool:
        """Whether an entry passes the filters.

        Stores that cannot filter in their query language use this.
        """
        at = Timestamp.of(entry.occurred_at)

        return (
            (self.ip is None or self.ip == entry.ip)
            and (self.action is None or self.action is entry.action)
            and (self.reason is None or self.reason is entry.reason)
            and (self.since is None or at >= Timestamp.of(self.since))
            and (self.until is None or at < Timestamp.of(self.until))
        )
