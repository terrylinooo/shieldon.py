"""Hands the alert module's failures to a report callable, or logs them, and never raises."""

import logging
from collections.abc import Callable
from typing import Final, final

from shieldon.alerts.alert_failed import AlertFailed
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting

# Receives each failure and the name of the channel, or "@throttle" or "@writer".
type Report = Callable[[Exception, str], object]

# PHP's error_log(): with no logging configured, Python's last-resort
# handler writes these errors to stderr, where PHP's CLI writes its log.
LOGGER: Final = logging.getLogger("shieldon.alerts")


@final
class AlertLog:
    """Hands the alert module's failures to a report callable, or logs them, and never raises.

    Without a report callable, failures go to the ``shieldon.alerts``
    logger at ERROR level (PHP: ``error_log()``).

    Only the messages Core vouches for (``AlertFailed``,
    ``InvalidAlertSetting``) are logged in full. Anything else, such as an
    HTTP client's exception raised by your own sender, may quote a webhook
    URL or a bot token, so only its class is named. ``describe()`` is public
    for a report callable of your own, so it logs the same safe text.
    """

    @staticmethod
    def report(report: Report | None, e: Exception, source: str, what: str) -> None:
        """Report ``e``, from ``source`` (a channel's name, "@throttle" or "@writer").

        ``what`` says what failed, for the log: "send an alert through
        slack". Internal to Shieldon: not covered by semantic versioning.
        """
        if report is None:
            LOGGER.error("Shieldon could not %s: %s", what, AlertLog.describe(e))
            return

        try:
            report(e, source)
        except Exception:
            # What either exception says may be anything; the source's name is safe.
            LOGGER.error("Shieldon could not %s, and the report closure failed too.", what)

    @staticmethod
    def describe(e: BaseException) -> str:
        """What ``e`` says, safe to log.

        The message of Core's own exceptions, the class name of any other,
        which may quote a webhook URL or a bot token ("an exception" for a
        class with no name).
        """
        if isinstance(e, AlertFailed | InvalidAlertSetting):
            return str(e)

        return type(e).__name__ or "an exception"
