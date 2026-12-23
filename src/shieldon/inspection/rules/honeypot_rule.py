"""Bans clients that request a decoy URL."""

from collections.abc import Iterable
from typing import ClassVar, final

from shieldon.actions.ban_ip import BanIp
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.honeypot.trap_file import TrapFile
from shieldon.honeypot.trap_set import TrapSet
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.rules.trusted_bot import TrustedBot
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.tripwire import Tripwire
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


@final
class HoneypotRule(DescribedStage):
    """Bans clients that request a decoy URL (a trap, see TrapSet).

    The traps are made by TrapGenerator and put into the site's scripts by
    its front-end build, where no person sees them and no page links to
    them. Scanners that pull URLs out of scripts, and bots that try them,
    are the only ones asking. Such a request is denied and asks the Firewall
    for a ban of ``ban_seconds`` (None for good) through the verdict
    (BanRequest, stored by RequestedBans); the stage itself stores nothing,
    so the panel's dry run can run it.

    The paths are public, so the honeypot shares the scanner probes'
    defences (Tripwire): a browser's request made for another site (an
    ``<img>`` or a link on someone else's page pointing at a trap, a link
    ping, a prefetch) is denied but not banned unless ``ban_cross_site``, a
    script's fetch from the site itself and a request without Sec-Fetch
    headers are banned, and a client that claims to be one of ``crawlers``
    but reached this stage unverified is banned for CLAIMED_CRAWLER_SECONDS
    at most. See Tripwire for the trade-off of ``ban_cross_site``.

    Run it after the stages that allow: an address on the IP allow list, one
    allowed on the Rules page and a verified crawler skip it. No crawler is
    exempt unless given: pass them (``TrustedBot.defaults()``, or the
    trusted crawlers' stage's own list) only when that stage runs above
    this one and denies impostors, as otherwise anyone may claim a name.

    With no traps (the file is missing or does not hold a valid trap set),
    it lets everyone through. Cost: a ``stat()`` of the trap file and two
    dictionary lookups per request, plus parsing the file (a few kilobytes
    of JSON) where the TrapFile has not read it yet.
    """

    # The longest ban of a client that claims to be a trusted crawler.
    CLAIMED_CRAWLER_SECONDS: ClassVar[int] = Tripwire.CLAIMED_CRAWLER_SECONDS

    def __init__(
        self,
        traps: TrapFile | TrapSet,
        ban_seconds: int | None = 86400,
        crawlers: Iterable[TrustedBot] = (),
        ban_cross_site: bool = False,
    ) -> None:
        """``traps`` is the trap file, read when a request reaches the stage, or the traps.

        Raise ValueError when ``ban_seconds`` is out of range or a crawler is
        not a TrustedBot.
        """
        if ban_seconds is not None and (ban_seconds < 1 or ban_seconds > BanIp.MAX_SECONDS):
            msg = (
                f"A honeypot ban must last between 1 and {BanIp.MAX_SECONDS} seconds "
                f"(None for good), {ban_seconds} given."
            )
            raise ValueError(msg)

        self._traps = traps
        self._tripwire = Tripwire(BanRequest(ban_seconds), crawlers, ban_cross_site)

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="honeypot",
            name="Honeypot",
            description=(
                "Bans a client that requests one of the decoy URLs your front-end build hides "
                "in its scripts (made by TrapGenerator and written by TrapFile), whatever the "
                "method: no person follows them, so only scanners and bots that pull URLs out "
                "of scripts ask for them. The request is denied and the address banned for a "
                "day by default; a browser's request made for another site, such as an image on "
                "someone else's page, is denied but not banned unless you switch that on. Keep "
                "it below the allow list, the stored rules and the trusted crawlers, which let "
                "their visitors skip it; a client claiming to be a crawler it could not verify "
                "is banned for 10 minutes at most. Does nothing until the trap file exists. "
                "Checked in memory."
            ),
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["honeypot."],
            bans=True,
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        traps = self._traps if isinstance(self._traps, TrapSet) else self._traps.load()
        trap = None if traps is None else traps.match(visitor)

        if trap is None:
            return None

        return self._tripwire.trip(visitor, Reason.HONEYPOT, trap.path)
