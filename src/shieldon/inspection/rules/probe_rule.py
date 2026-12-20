"""Denies a request for a path vulnerability scanners try."""

from collections.abc import Iterable
from typing import final

from shieldon.contracts.app_routes import AppRoutes
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.rules.trusted_bot import TrustedBot
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.tripwire import Tripwire
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.probes.probe_catalogue import ProbeCatalogue


@final
class ProbeRule(DescribedStage):
    """Denies a request for a path vulnerability scanners try.

    (/.env, /.git/, /wp-login.php, /phpmyadmin/, /backup.sql, /shell.php...),
    whatever the method, and asks for a ban of the client that keeps doing
    it.

    The paths are the catalogue's (ProbeCatalogue): the groups the
    configuration switches on, the administrator's own patterns and
    exceptions. A path the app serves is never a probe, whatever a pattern
    says: with ``routes``, a request a route of the app answers (not a
    fallback, not a catch-all) passes. Without it, only the exceptions say
    which paths are the app's.

    Each probe is denied. The ban waits for ``ban_after`` probes from the
    client within ``ban_window`` seconds (``BanRequest.waiting_for()``,
    counted by RequestedBans over the current window and the one before, an
    IPv6 client by its network): a person who follows one stale link, or
    types one wrong address, is not banned, while a scanner tries dozens of
    paths in a minute. The ban lasts ``ban_seconds`` (None for good). The
    rest is the honeypot's (Tripwire): a browser's request made for another
    site (an ``<img>`` on someone else's page pointing at /.env) is denied
    but not banned unless ``ban_cross_site``, a scanner sending the headers
    of a typed address is denied but never banned, an unverified client
    claiming one of ``crawlers`` is banned for 10 minutes at most, and the
    Firewall never bans an internal address nor replaces a manual ban.

    Run it after the stages that allow (the IP allow list, the stored rules,
    the trusted crawlers), as the honeypot: who they let in skips it. Cost:
    a hash lookup per segment of the path for the patterns with a star-free
    segment, a Glob match of each pattern with a star in every segment
    (about 30 in DefaultCatalogue), and a route lookup only for a path a
    pattern matches.
    """

    def __init__(
        self,
        catalogue: ProbeCatalogue,
        ban_seconds: int | None = 86400,
        ban_after: int = 3,
        ban_window: int = 600,
        crawlers: Iterable[TrustedBot] = (),
        ban_cross_site: bool = False,
        routes: AppRoutes | None = None,
    ) -> None:
        """Raise ValueError when a ban setting is out of range or a crawler is not a TrustedBot."""
        self._catalogue = catalogue
        self._routes = routes
        self._tripwire = Tripwire(
            BanRequest(ban_seconds, ban_after, ban_window), crawlers, ban_cross_site
        )

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="probes",
            name="Scanner probes",
            description=(
                "Denies a request for a path vulnerability scanners try (.env and other "
                "dotfiles, WordPress, phpMyAdmin, backups, web shells and more, in groups you "
                "switch on), whatever the method, when no route of your app answers it: your "
                "own routes always win. After 3 such requests within 10 minutes (by default) "
                "the address is banned for a day. A browser's request made for another site, "
                "such as an image on someone else's page, is denied but not banned unless you "
                "switch that on. Keep it below the IP allow list, the stored rules and the "
                "trusted crawlers, which let their visitors skip it. Checked in memory."
            ),
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["probes."],
            bans=True,
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        match = self._catalogue.find(visitor.normalized_path)

        if (
            match is None
            or not match.is_probe()
            or (self._routes is not None and self._routes.answering(visitor) is not None)
        ):
            return None

        return self._tripwire.trip(
            visitor, Reason.SCAN_PROBE, f"{match.path} ({match.group}: {match.pattern})"
        )
