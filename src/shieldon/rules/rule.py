"""A stored decision about one IP address."""

from dataclasses import dataclass
from datetime import datetime
from typing import Self, final

from shieldon.clock.timestamp import Timestamp
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.net.ip_address import IpAddress


@final
@dataclass(frozen=True, slots=True, init=False)
class Rule:
    """A stored decision about one IP address.

    A manual allow or ban, or an automatic temporary ban, with an optional
    expiry. Times are kept to the second in UTC, as every store keeps them.
    ``attempts`` counts the requests a banned visitor kept sending in quick
    succession; see ``RuleRepository.record_attempt()``.

    - ``ip``: the IP address in canonical form (``IpAddress.canonical()``).
    - ``expires_at``: when the rule stops applying, or None when it never does.
    - ``last_attempt_at``: when the last attempt was counted, or None before
      the first one.
    """

    ip: str
    type: RuleType
    reason: Reason
    created_at: datetime
    expires_at: datetime | None
    attempts: int
    last_attempt_at: datetime | None

    def __init__(
        self,
        ip: str,
        type: RuleType,
        reason: Reason,
        created_at: datetime,
        expires_at: datetime | None = None,
        attempts: int = 0,
        last_attempt_at: datetime | None = None,
    ) -> None:
        """Raise ValueError when the IP is not valid, the expiry is not after
        the creation time or attempts is negative.
        """
        canonical = IpAddress.canonical(ip)
        if canonical is None:
            msg = f'"{ip}" is not a valid IP address.'
            raise ValueError(msg)

        created = Timestamp.truncate(created_at)
        expires = None if expires_at is None else Timestamp.truncate(expires_at)
        last_attempt = None if last_attempt_at is None else Timestamp.truncate(last_attempt_at)

        if expires is not None and expires <= created:
            msg = "A rule must expire after it is created."
            raise ValueError(msg)

        if attempts < 0:
            msg = f"Attempts cannot be negative, {attempts} given."
            raise ValueError(msg)

        fields = {
            "ip": canonical,
            "type": type,
            "reason": reason,
            "created_at": created,
            "expires_at": expires,
            "attempts": attempts,
            "last_attempt_at": last_attempt,
        }
        for name, value in fields.items():
            object.__setattr__(self, name, value)

    @classmethod
    def allow(cls, ip: str, now: datetime, expires_at: datetime | None = None) -> Self:
        return cls(ip, RuleType.ALLOW, Reason.IP_ALLOWED, now, expires_at)

    @classmethod
    def deny(
        cls, ip: str, reason: Reason, now: datetime, expires_at: datetime | None = None
    ) -> Self:
        return cls(ip, RuleType.DENY, reason, now, expires_at)

    @classmethod
    def temporary_deny(cls, ip: str, reason: Reason, now: datetime, expires_at: datetime) -> Self:
        return cls(ip, RuleType.TEMPORARY_DENY, reason, now, expires_at)

    def is_active_at(self, now: datetime) -> bool:
        return self.expires_at is None or Timestamp.of(self.expires_at) > Timestamp.of(now)

    def seconds_left(self, now: datetime) -> int | None:
        """Seconds until the rule expires, at least one, or None when it never does."""
        if self.expires_at is None:
            return None
        return max(1, Timestamp.of(self.expires_at) - Timestamp.of(now))

    def after_attempt(self, now: datetime, within: int, reset_after: int) -> "Rule":
        """This rule after one more attempt at ``now``; see ``RuleRepository.record_attempt()``."""
        last = self.last_attempt_at if self.last_attempt_at is not None else self.created_at
        gap = Timestamp.of(now) - Timestamp.of(last)

        if gap <= within:
            attempts = self.attempts + 1
        elif gap > reset_after:
            attempts = 0
        else:
            attempts = self.attempts

        return Rule(
            self.ip, self.type, self.reason, self.created_at, self.expires_at, attempts, now
        )

    def escalated(self, now: datetime) -> "Rule":
        """This rule turned into a permanent ban for the same reason.

        Its attempt count is reset, as 2.x did when a temporary ban
        escalated. The attempt at ``now`` that triggered the escalation is
        its last attempt.
        """
        return Rule(self.ip, RuleType.DENY, self.reason, now, None, 0, now)
