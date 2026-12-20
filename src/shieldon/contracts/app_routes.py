"""The application's own routes, as far as a stage needs to know them."""

from typing import Protocol

from shieldon.inspection.visitor import Visitor


class AppRoutes(Protocol):
    """The application's own routes, as far as a stage needs to know them.

    So a path the app serves is never taken for a probe (ProbeRule),
    whatever a pattern says.

    Implementations answer from the router's own matching, without the
    request in flight (they may be asked about any visitor, the panel's
    tester included), and must not raise: a path they cannot place is not
    the app's.
    """

    def answering(self, visitor: Visitor) -> str | None:
        """What of the app answers the visitor's method, host and path.

        A label for people (a route's name or path), or None when nothing
        does but a route that answers every path (a fallback, a catch-all).
        """
