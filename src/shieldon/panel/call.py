"""One request to the admin panel, on its way through a route's guard and handler."""

from dataclasses import dataclass, field
from typing import final

from shieldon.panel.accounts.account import Account
from shieldon.panel.auth.panel_actor import PanelActor
from shieldon.panel.request import PanelRequest
from shieldon.panel.sessions.panel_session import PanelSession


@final
@dataclass(slots=True)
class PanelCall:
    """One request on its way through a route: what a handler reads and changes.

    ``session`` is the request's (a new one when it came without);
    ``actor`` who it is signed in as. A handler that signs in, out or
    confirms gives the session it leaves and sets ``renew``: ``Panel``
    then keeps it under a new id, which the cookie carries. ``params`` are
    the path's parameters.
    """

    request: PanelRequest
    session: PanelSession
    actor: PanelActor | None
    params: dict[str, str] = field(default_factory=dict)
    renew: bool = False

    @property
    def ip(self) -> str:
        return self.request.client_ip

    def account(self) -> Account:
        """The signed-in account; RuntimeError for a guest, whom a route's guard never lets by."""
        if self.actor is None:
            msg = "A guest reached an operation for someone signed in."
            raise RuntimeError(msg)

        return self.actor.account
