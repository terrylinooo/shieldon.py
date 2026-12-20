"""Safe text for the edge module's failures, as AlertLog is for alerts."""

import logging
from collections.abc import Callable
from typing import Final, final

from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting

# Receives each failure and the provider's name ("cloudflare").
type Report = Callable[[Exception, str], object]

# PHP's error_log(): with no logging configured, Python's last-resort
# handler writes these errors to stderr, where PHP's CLI writes its log.
LOGGER: Final = logging.getLogger("shieldon.edge")


@final
class EdgeLog:
    """Safe text for the edge module's failures, as AlertLog is for alerts.

    Only the messages Core vouches for (EdgeSyncFailed, InvalidEdgeSetting)
    are quoted. Anything else, such as an HTTP client's exception from an
    EdgeHttp of your own or a database error from the rule repository, may
    quote a URL, a header or a DSN, so only its class is named.
    """

    @staticmethod
    def report(report: Report | None, e: Exception, source: str, what: str) -> None:
        """Hand ``e`` to ``report`` with ``source``, or log it; never raise.

        ``source`` is the provider's name ("cloudflare"); ``what`` says what
        failed, for the log: 'set up the edge provider "cloudflare"'.
        Without ``report``, the failure goes to the ``shieldon.edge`` logger
        at ERROR level (PHP: ``error_log()``). Internal to Shieldon: not
        covered by semantic versioning.
        """
        if report is None:
            LOGGER.error("Shieldon could not %s: %s", what, EdgeLog.describe(e))
            return

        try:
            report(e, source)
        except Exception:
            # What either exception says may be anything; what failed is safe.
            LOGGER.error("Shieldon could not %s, and the report closure failed too.", what)

    @staticmethod
    def describe(e: BaseException) -> str:
        """What ``e`` says, safe to log.

        The message of Core's own edge exceptions, the class name of any
        other ("an exception" for a class with no name).
        """
        if isinstance(e, EdgeSyncFailed | InvalidEdgeSetting):
            return str(e)

        return type(e).__name__ or "an exception"
