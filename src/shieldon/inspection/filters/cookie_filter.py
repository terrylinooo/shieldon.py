"""Challenges clients that do not run JavaScript."""

import re
from typing import Final, final

from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore
from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.filters.window import Window
from shieldon.inspection.resettable import Resettable
from shieldon.inspection.stage_description import StageDescription
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.net.ip_address import IpAddress

_TOKEN: Final = re.compile(r"[A-Za-z0-9_-]{1,64}")
# htmlspecialchars(ENT_QUOTES): PHP writes ' as &#039;, Python's html.escape() as &#x27;.
_HTML: Final = str.maketrans({"&": "&amp;", '"': "&quot;", "'": "&#039;", "<": "&lt;", ">": "&gt;"})


@final
class CookieFilter(DescribedStage, Resettable):
    """Challenges clients that do not run JavaScript.

    How it works:

    1. Every HTML page prints ``script()`` in its ``<head>``. A browser runs
       it and stores the cookie ``name=value`` for 30 days. The server never
       sets this cookie itself.
    2. Every later request from that browser to the same host carries the
       cookie, AJAX/fetch from the page included, and passes this filter.
    3. A request without it is counted per client (an IPv4 address or an
       IPv6 prefix). Up to ``limit`` of them within ``window`` seconds pass:
       a first visit has no cookie yet. The next one is challenged.

    So a client that never loads a page with the script (curl, a mobile app,
    a webhook, another server, a front-end on another host) is challenged
    after ``limit`` requests. Keep such routes out of the middleware, or
    leave this filter off.

    The cookie is written by JavaScript, so it cannot be HttpOnly; it
    carries no secret, and a bot that sets it by hand passes: the filter
    only weeds out clients that run no script at all. It is SameSite=Lax,
    Secure on HTTPS pages, and set for the current host only (no Domain
    attribute).
    """

    def __init__(
        self,
        counters: CounterStore,
        clock: Clock,
        name: str = "ssjd",
        value: str = "1",
        limit: int = 5,
        window: int = 3600,
        ipv6_prefix: int = 64,
    ) -> None:
        """Raise ValueError when the name or value is not a plain token or a number is below one."""
        IpAddress.assert_ipv6_prefix(ipv6_prefix)

        if _TOKEN.fullmatch(name) is None or _TOKEN.fullmatch(value) is None:
            msg = (
                'The cookie name and value may only contain letters, digits, "_" and "-" '
                "(at most 64)."
            )
            raise ValueError(msg)

        if limit < 1:
            msg = f"The cookie limit must be at least 1, {limit} given."
            raise ValueError(msg)

        self._window = Window(counters, clock, window)
        self._name = name
        self._value = value
        self._limit = limit
        self._ipv6_prefix = ipv6_prefix

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="cookie",
            name="JavaScript cookie",
            description=(
                "Challenges clients that keep requesting pages without the cookie a script sets "
                "in the browser: clients that run no JavaScript. Needs CookieFilter.script() in "
                "your layout, or every visitor is challenged after a few requests; keep routes for "
                "scripts and apps out of the middleware. One counter write per request without "
                "the cookie."
            ),
            kind=StageKind.FILTER,
            verdicts=[Action.CHALLENGE],
            cost=StageCost.COUNTERS,
            settings=["filters.cookie."],
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.cookie(self._name) == self._value:
            return None

        hits, retry_after = self._window.hit(
            "cookie", IpAddress.client_key(visitor.ip, self._ipv6_prefix)
        )

        if hits <= self._limit:
            return None

        return Verdict.challenge(
            Reason.MISSING_JS_COOKIE,
            None,
            {"limit": self._limit, "period": self._window.seconds, "retry_after": retry_after},
        )

    def reset(self, visitor: Visitor) -> None:
        self._window.forget("cookie", IpAddress.client_key(visitor.ip, self._ipv6_prefix))

    def script(self, nonce: str | None = None) -> str:
        """The ``<script>`` element that sets the cookie for 30 days.

        Print it on every page the filter protects, before the page's own
        scripts, so the cookie is there for the page's first AJAX request. A
        front-end that is not rendered by the server sets the same cookie
        itself: ``document.cookie = "<name>=<value>; path=/; max-age=2592000; SameSite=Lax"``.
        ``nonce`` is a Content-Security-Policy nonce, if the page uses one.
        """
        attribute = "" if not nonce else f' nonce="{nonce.translate(_HTML)}"'

        # The name and value are validated tokens, safe inside a JS string.
        return (
            f'<script{attribute}>document.cookie="{self._name}={self._value}; path=/; '
            'max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");'
            "</script>"
        )
