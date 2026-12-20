"""Lets verified search engine and social network crawlers through."""

import hashlib
from collections.abc import Iterable
from typing import final

from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore
from shieldon.contracts.hostname_resolver import HostnameResolver
from shieldon.dns.forward_confirmation import ForwardConfirmation
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.filters.window import Window
from shieldon.inspection.rules.trusted_bot import TrustedBot, as_crawlers
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress


@final
class TrustedBotRule(DescribedStage):
    """Lets verified search engine and social network crawlers through.

    A visitor whose User-Agent claims to be a trusted bot is verified with
    forward-confirmed reverse DNS: the IP's PTR hostname must be under one
    of the bot's domains, and that hostname must resolve back to the IP.

    - Verified: allowed, skipping every later stage (detail: the bot name).
    - Claimed but not verified: denied as an impostor, unless
      ``deny_impostors`` is off, in which case the visitor continues down
      the pipeline.
    - Not claiming a bot: no DNS lookup, next stage.

    DNS lookups block for as long as the system resolver waits, and anyone
    can send a Googlebot User-Agent from an address whose reverse zone they
    control and leave unanswered. So lookups are rationed:

    - Each outcome is remembered per address in the CounterStore, verified
      ones for ``remember_verified`` seconds and impostors for
      ``remember_impostors`` (shorter, so a transient DNS failure does not
      lock a real crawler out for long). A remembered address costs no
      lookup and no budget.
    - Fresh verifications are limited per client (an IPv4 address or an
      IPv6 network of ``ipv6_prefix`` bits) to ``lookups_per_client`` a
      minute, and across all clients to ``lookups_total`` a minute (None for
      no global limit).
    - A claim over budget is not verified and not denied: the visitor
      continues down the pipeline like any other, so the later filters still
      apply and a real crawler arriving in a burst is not shut out.

    The budgets only hold if the CounterStore is shared by every request
    that can reach this rule. With a store that lives in one worker process
    (such as InMemoryCounterStore) each worker has its own budget.
    """

    def __init__(
        self,
        resolver: HostnameResolver,
        counters: CounterStore,
        clock: Clock,
        bots: Iterable[TrustedBot] | None = None,
        deny_impostors: bool = True,
        lookups_per_client: int = 10,
        lookups_total: int | None = 100,
        ipv6_prefix: int = 64,
        remember_verified: int = 3600,
        remember_impostors: int = 300,
    ) -> None:
        """``bots`` are TrustedBot instances; None for ``TrustedBot.defaults()``.

        Raise ValueError when a list entry is not a TrustedBot or a number is
        out of range.
        """
        IpAddress.assert_ipv6_prefix(ipv6_prefix)

        if lookups_per_client < 1 or (lookups_total is not None and lookups_total < 1):
            msg = "Trusted bot lookup limits must be at least 1."
            raise ValueError(msg)

        if remember_verified < 1 or remember_impostors < 1:
            msg = "Trusted bot verifications must be remembered for at least one second."
            raise ValueError(msg)

        self._resolver = resolver
        self._counters = counters
        self._bots = as_crawlers(TrustedBot.defaults() if bots is None else bots, "Trusted bots")
        self._deny_impostors = deny_impostors
        self._lookups_per_client = lookups_per_client
        self._lookups_total = lookups_total
        self._ipv6_prefix = ipv6_prefix
        self._remember_verified = remember_verified
        self._remember_impostors = remember_impostors
        self._minute = Window(counters, clock, 60)

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="trusted_bots",
            name="Trusted crawlers",
            description=(
                "Lets search engine and social network crawlers through once reverse and "
                "forward DNS confirm them, and they skip every later stage; a client that only "
                "borrows a crawler's user agent is denied. Only clients claiming to be a crawler "
                "cost a DNS lookup, rationed per client and in all, and each outcome is "
                "remembered in the counter store."
            ),
            kind=StageKind.RULE,
            verdicts=[Action.ALLOW, Action.DENY],
            cost=StageCost.DNS,
            settings=["rules.trusted_bots."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        claimed = [bot for bot in self._bots if bot.is_claimed_by(visitor.user_agent)]

        if not claimed:
            return None

        ip = visitor.ip

        for bot in claimed:
            if self._counters.get(_verified_key(bot, ip)) > 0:
                return Verdict.allow(Reason.TRUSTED_BOT, bot.name)

        if self._counters.get(_impostor_key(claimed, ip)) > 0:
            return self._impostor(claimed, "not verified recently")

        if not self._within_budget(ip):
            return None

        hostname = self._resolver.hostname(ip)

        if hostname is not None:
            for bot in claimed:
                if bot.owns(hostname) and ForwardConfirmation.points_back(
                    self._resolver, hostname, ip
                ):
                    self._counters.increment(_verified_key(bot, ip), self._remember_verified)

                    return Verdict.allow(Reason.TRUSTED_BOT, bot.name)

        self._counters.increment(_impostor_key(claimed, ip), self._remember_impostors)

        return self._impostor(claimed, "rDNS " + (hostname if hostname is not None else "none"))

    def is_verified(self, ip: str) -> bool:
        """Whether ``ip`` was verified as one of the bots recently.

        Within ``remember_verified`` seconds. No DNS lookup: only what
        ``inspect()`` remembered, so an edge firewall (EdgeSafety) never
        blocks a crawler the site let through.
        """
        canonical = IpAddress.canonical(ip)

        if canonical is None:
            return False

        return any(self._counters.get(_verified_key(bot, canonical)) > 0 for bot in self._bots)

    def _within_budget(self, ip: str) -> bool:
        """Count one fresh verification and say whether it may go ahead."""
        hits, _ = self._minute.hit("bot-lookups", IpAddress.client_key(ip, self._ipv6_prefix))

        if hits > self._lookups_per_client:
            return False

        if self._lookups_total is None:
            return True

        hits, _ = self._minute.hit("bot-lookups", "all")

        return hits <= self._lookups_total

    def _impostor(self, claimed: list[TrustedBot], why: str) -> Verdict | None:
        if not self._deny_impostors:
            return None

        names = ", ".join(bot.name for bot in claimed)

        return Verdict.deny(Reason.FAKE_TRUSTED_BOT, f"claims {names}, {why}")


def _verified_key(bot: TrustedBot, ip: str) -> str:
    """Bot names come from the settings and may hold any character, so they are hashed.

    Together with the domains: editing a bot's domains starts its
    verifications afresh.
    """
    return f"shieldon:bot:ok:{_fingerprint([bot])}:{ip}"


def _impostor_key(claimed: list[TrustedBot], ip: str) -> str:
    """Keyed by the claimed bots as well as the address.

    So an address that failed as Googlebot may still verify as Bingbot. A
    client can dodge this cache by changing the bots it claims, but each
    fresh claim still spends its lookup budget.
    """
    return f"shieldon:bot:fake:{_fingerprint(claimed)}:{ip}"


def _fingerprint(bots: list[TrustedBot]) -> str:
    parts = ("\0".join([bot.name, *bot.domains]) for bot in bots)
    data = "\1".join(parts).encode("utf-8", "surrogateescape")

    return hashlib.sha1(data, usedforsecurity=False).hexdigest()[:16]
