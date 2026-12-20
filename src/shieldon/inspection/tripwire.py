"""What a request for a URL no visitor of the site asks for gets."""

from collections.abc import Iterable
from typing import ClassVar, Final, final

from shieldon import _php
from shieldon.enums.reason import Reason
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.rules.trusted_bot import TrustedBot, as_crawlers
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor

# The Sec-Fetch-Site values of a request a site's own script, or the visitor, made.
_OWN: Final = ("same-origin", "none")
# The Sec-Fetch-Mode values of a script's fetch() or XMLHttpRequest.
_SCRIPTED: Final = ("cors", "same-origin")
# The Sec-Fetch-Site values of a request made for another site, or another origin of it.
_OTHER_SITE: Final = ("cross-site", "same-site")


@final
class Tripwire:
    """What a request for a URL no visitor of the site asks for gets.

    A deny, and a ban (a BanRequest) when the client made the request on its
    own. The stages that guard such URLs share it: the honeypot (decoy URLs
    hidden in the site's scripts) and the scanner probes (paths
    vulnerability scanners try, such as /.env or /wp-login.php).

    Such URLs are public, so a request a browser makes for another site is
    denied but not banned by default: anyone could put the URL in an
    ``<img>`` or a link on their page and have its visitors banned. A
    browser says where a request comes from (Sec-Fetch-Site), what it is for
    (Sec-Fetch-Dest), how it is made (Sec-Fetch-Mode) and whether it is a
    prefetch (Sec-Purpose). ``bannable()`` bans:

    - a request without any Sec-Fetch header (scanners, scripts and
      command-line clients), unless it is a prefetch;
    - a script's fetch from the site itself: Site same-origin or none, Dest
      empty, Mode cors or same-origin, and no Sec-Purpose. That leaves out
      an ``<a ping>`` or a ``<link rel=prefetch>`` on the site's own pages
      (Mode no-cors, or a Sec-Purpose), which a sanitizer letting users post
      HTML might allow;
    - with ``ban_cross_site``, also any request that says it was made for
      another site (Site cross-site) or another origin of the same site
      (same-site), whatever its Dest, Mode and Sec-Purpose.

    ``ban_cross_site`` is the trade-off between the two ways the headers can
    be turned. They are the client's word: off (the default), a scanner
    that sends Sec-Fetch-Site: cross-site with every request is never
    banned, though each of its requests is still denied and logged. On,
    that scanner is banned, and so is every visitor of a page that embeds
    the URL (an ``<img>``, a link ping, a prefetch), on any site. A browser
    too old to send the headers (before 2023 for Safari) is banned either
    way.

    The switch catches only a naive scanner that forges cross-site. One that
    sends what a typed address sends (Sec-Fetch-Site: none, Sec-Fetch-Dest:
    document, Sec-Fetch-Mode: navigate) is denied and logged but never
    banned, whatever ``ban_cross_site`` says: a person typing or pasting the
    URL sends the same, and is not banned for it.

    A client that claims to be one of ``crawlers`` (by its user agent) but
    reached the stage unverified (the trusted crawlers' DNS lookup budget
    was spent, or the lookup failed) is banned for CLAIMED_CRAWLER_SECONDS
    at most, so a real crawler is not shut out for long and a scanner
    borrowing its name still is. Pass crawlers only when the trusted
    crawlers' stage runs above the stage and denies impostors: otherwise
    anyone may claim a name.

    Neither the stage nor this stores anything: the Firewall stores the ban
    (RequestedBans), which also keeps internal addresses and manual bans
    out of it.
    """

    # The longest ban of a client that claims to be a trusted crawler.
    CLAIMED_CRAWLER_SECONDS: ClassVar[int] = 600

    def __init__(
        self,
        ban: BanRequest,
        crawlers: Iterable[TrustedBot] = (),
        ban_cross_site: bool = False,
    ) -> None:
        """``ban`` is the ban a bannable request asks for; ``crawlers`` are TrustedBot instances.

        Raise ValueError when a crawler is not a TrustedBot.
        """
        self._ban = ban
        self._crawlers = as_crawlers(crawlers, "Trusted crawlers")
        self._ban_cross_site = ban_cross_site

    @property
    def ban(self) -> BanRequest:
        """The ban a bannable request asks for."""
        return self._ban

    @property
    def crawlers(self) -> tuple[TrustedBot, ...]:
        """The trusted crawlers whose impostors get the shorter ban."""
        return self._crawlers

    @property
    def ban_cross_site(self) -> bool:
        """Whether a request made for another site is bannable too."""
        return self._ban_cross_site

    def trip(self, visitor: Visitor, reason: Reason, detail: str) -> Verdict:
        """The verdict for a request that tripped the wire.

        A deny for ``reason`` saying ``detail``, with the ban when the
        request is bannable.
        """
        if not self.bannable(visitor, self._ban_cross_site):
            return Verdict.deny(
                reason, f"{detail}, {_headers(visitor)}: a browser's request, not banned"
            )

        for bot in self._crawlers:
            if bot.is_claimed_by(visitor.user_agent):
                seconds = min(
                    self.CLAIMED_CRAWLER_SECONDS
                    if self._ban.seconds is None
                    else self._ban.seconds,
                    self.CLAIMED_CRAWLER_SECONDS,
                )

                return Verdict.deny(
                    reason,
                    f"{detail}, claims {bot.name} unverified",
                    ban=BanRequest(seconds, self._ban.after, self._ban.within),
                )

        return Verdict.deny(reason, detail, ban=self._ban)

    @staticmethod
    def bannable(visitor: Visitor, ban_cross_site: bool = False) -> bool:
        """Whether the request may be banned.

        It sends no Sec-Fetch header and is no prefetch, or says it is the
        site's own script fetching, not a prefetch, or (with
        ``ban_cross_site``) says it was made for another site.
        """
        site = visitor.header("sec-fetch-site")
        destination = visitor.header("sec-fetch-dest")
        mode = visitor.header("sec-fetch-mode")
        prefetch = visitor.header("sec-purpose") is not None

        if site is None and destination is None and mode is None:
            return not prefetch

        if ban_cross_site and _value(site) in _OTHER_SITE:
            return True

        return (
            _value(site) in _OWN
            and _value(destination) == "empty"
            and _value(mode) in _SCRIPTED
            and not prefetch
        )


def _headers(visitor: Visitor) -> str:
    """The Sec-Fetch headers as the log shows them: "-" for one not sent."""
    site, destination, mode, purpose = (
        visitor.header(name)
        for name in ("sec-fetch-site", "sec-fetch-dest", "sec-fetch-mode", "sec-purpose")
    )

    return (
        f"Sec-Fetch-Site {_shown(site)}, Sec-Fetch-Dest {_shown(destination)}, "
        f"Sec-Fetch-Mode {_shown(mode)}" + ("" if purpose is None else ", Sec-Purpose " + purpose)
    )


def _shown(header: str | None) -> str:
    return "-" if header is None else header


def _value(header: str | None) -> str:
    return _php.lower(_php.trim(header or ""))
