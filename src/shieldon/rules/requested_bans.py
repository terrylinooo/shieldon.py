"""Stores the bans deny verdicts ask for."""

from datetime import datetime
from typing import ClassVar, final

from shieldon import _php
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.rule_type import RuleType
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress
from shieldon.net.ip_range import IpRange
from shieldon.rules.rule import Rule


@final
class RequestedBans:
    """Stores the bans deny verdicts ask for (``Verdict.deny(ban=...)``, a BanRequest).

    As the honeypot (HoneypotRule) asks for one for a client that requested
    a decoy URL, and the scanner probes (ProbeRule) for one that keeps
    probing.

    The stage that asks stays free of side effects (the panel's dry run may
    run it, and shows the ban it would ask for); the Firewall stores the
    ban, as it stores TemporaryBans', and announces it (IpBanned). The ban
    is a deny, not a temporary ban: a CAPTCHA cannot lift it, and
    RuleListRule refuses the address on every later request.

    An internal address (loopback, private, shared or link-local: INTERNAL)
    is denied but never banned. Such a client address almost always means a
    proxy the app does not trust yet, whose one ban would shut out every
    visitor behind it.

    A rule the address already has wins when it is an allow (an
    administrator's, whatever the order of the stages), a manual ban
    (whatever its length) or a ban that lasts at least as long; a temporary
    ban or a shorter automatic ban is replaced. A verdict giving
    ``Reason.MANUAL_BAN`` is never stored: that reason marks an
    administrator's ban, which the edge firewalls get first. That costs one
    lookup, and one write, only for a request that asked for a ban; a
    verdict of a stored rule (``RuleListRule.STORED_RULE``) costs nothing.

    A ban that waits for several requests (``BanRequest.after``) is counted
    in ``counters``, by reason and client (an IPv4 address, or the IPv6
    network of ``ipv6_prefix`` bits, as the filters count: a scanner
    rotating through its /64 is one client), in windows of
    ``BanRequest.within`` seconds aligned to the epoch. The requests of the
    window and of the one before are added up, so a client needs to stay
    under ``after`` in any two windows in a row to escape, not in each one:
    at most about (``after`` - 1) / 2 requests a window, for good. Once the
    sum reaches ``after``, each address of the client is asked to be banned
    once a window (a counter claimed atomically), so requests arriving
    together store one ban and announce it once, and each address a
    rotating scanner moves to is banned at its first request. That is one
    counter write per request that asks, two past the count. Without a
    counter store, the first request bans. As with TemporaryBans, the
    lookup and the save are two statements: two requests of a ban at once
    that does not wait both save, the later one restarting the ban.
    """

    # The ranges whose addresses are never banned: where proxies, load
    # balancers and the host itself sit, not visitors from the internet.
    INTERNAL: ClassVar[tuple[str, ...]] = (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "::/128",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
    )

    __slots__ = ("_clock", "_counters", "_internal", "_ipv6_prefix", "_rules")

    def __init__(
        self,
        rules: RuleRepository,
        clock: Clock,
        counters: CounterStore | None = None,
        ipv6_prefix: int = 64,
    ) -> None:
        """``counters`` counts the requests a ban waits for (``BanRequest.after``).

        Without it, the first request bans. ``ipv6_prefix`` is the IPv6
        network those requests are counted by, as the filters' ``ipv6_prefix``.
        """
        self._rules = rules
        self._clock = clock
        self._counters = counters
        self._ipv6_prefix = ipv6_prefix
        self._internal = tuple(IpRange.parse(notation) for notation in self.INTERNAL)

    def ban(self, visitor: Visitor, verdict: Verdict) -> Rule | None:
        """Store the ban the verdict asks for, and return it.

        None when it asks for none, the address is internal or it keeps the
        rule it has.
        """
        request = verdict.ban

        if request is None or verdict.reason is None or not self.asks(visitor, verdict):
            return None

        if not self._due(visitor, verdict.reason, request):
            return None

        now = self._clock.now()
        seconds = request.seconds
        expires_at = None if seconds is None else Timestamp.at(Timestamp.of(now) + seconds)
        existing = self._rules.find(visitor.ip)

        if existing is not None and _keeps(existing, expires_at):
            return None

        ban = Rule.deny(visitor.ip, verdict.reason, now, expires_at)
        self._rules.save(ban)

        return ban

    def asks(self, visitor: Visitor, verdict: Verdict) -> bool:
        """Whether the verdict asks for a ban this class would store, the address's rule aside.

        A deny with a BanRequest, not a stored rule's own verdict, not the
        reason of a manual ban (which only an administrator gives, and which
        the edge firewalls get first), and not for an internal address. The
        panel's dry run asks it too.
        """
        return (
            verdict.ban is not None
            and verdict.action is Action.DENY
            and verdict.reason is not None
            and verdict.reason is not Reason.MANUAL_BAN
            and RuleListRule.STORED_RULE not in verdict.context
            and not self.is_internal(visitor.ip)
        )

    def _due(self, visitor: Visitor, reason: Reason, request: BanRequest) -> bool:
        """Whether this request is the one the ban waits for.

        Always for a ban that waits for none; else the first of its address
        once the client made ``after`` requests within this window and the
        one before (see the class).
        """
        if request.after < 2 or request.within is None or self._counters is None:
            return True

        within = request.within
        window = _php.intdiv(Timestamp.of(self._clock.now()), within)
        client = IpAddress.client_key(visitor.ip, self._ipv6_prefix)

        def key(window: int, who: str) -> str:
            return f"shieldon:ban_after:{reason.value}:{within}:{window}:{who}"

        # Kept for two windows: the next one adds it up too.
        count = self._counters.increment(key(window, client), 2 * within) + self._counters.get(
            key(window - 1, client)
        )

        return (
            count >= request.after
            and self._counters.increment(key(window, "asked:" + visitor.ip), within) == 1
        )

    def is_internal(self, ip: str) -> bool:
        """Whether ``ip`` is in an INTERNAL range."""
        return any(internal.contains(ip) for internal in self._internal)

    def announce(self, verdict: Verdict, ban: Rule) -> Verdict:
        """The verdict for a visitor just banned.

        ``retry_after`` is how long the ban lasts, and is left out for a ban
        for good.
        """
        seconds = ban.seconds_left(self._clock.now())

        return verdict if seconds is None else verdict.with_context({"retry_after": seconds})


def _keeps(existing: Rule, expires_at: datetime | None) -> bool:
    """Whether ``existing`` stays instead of a ban until ``expires_at`` (None: for good)."""
    match existing.type:
        case RuleType.ALLOW:
            return True
        case RuleType.TEMPORARY_DENY:
            return False
        case RuleType.DENY:
            # A manual ban stays whatever its length: it keeps its reason, and its
            # place at the edge.
            return (
                existing.reason is Reason.MANUAL_BAN
                or existing.expires_at is None
                or (expires_at is not None and existing.expires_at >= expires_at)
            )
