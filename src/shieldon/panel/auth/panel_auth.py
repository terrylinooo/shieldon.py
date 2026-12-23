"""Who is signed in to the admin panel."""

import hmac
from dataclasses import replace
from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.auth.panel_actor import PanelActor
from shieldon.panel.sessions.panel_session import PanelSession
from shieldon.panel.sessions.sign_in import SignIn


@final
class PanelAuth:
    """Who is signed in to the admin panel (PHP: Auth\\PanelAuth, "shieldon" mode).

    A session's ``SignIn`` holds the account. It ends after
    ``session_minutes`` without a request, when the password changes (the
    fingerprint no longer matches) and when the account is gone. Nothing
    lets a visitor in without one. Signing in counts as giving the
    password, for sudo mode.
    """

    __slots__ = ("_accounts", "_clock", "_session_seconds")

    # Sensitive changes need the password or a code within this time.
    CONFIRM_SECONDS: Final = 900

    def __init__(self, accounts: Accounts, clock: Clock, session_minutes: int) -> None:
        self._accounts = accounts
        self._clock = clock
        self._session_seconds = session_minutes * 60

    def actor(self, session: PanelSession) -> tuple[PanelActor | None, PanelSession]:
        """Who ``session`` is signed in as, and the session to keep.

        A sign-in that ended is taken out of the session; one that holds is
        marked seen now.
        """
        sign_in = session.sign_in

        if sign_in is None:
            return None, session

        now = self._now()
        account = (
            None
            if now - sign_in.seen > self._session_seconds
            else self._accounts.find(sign_in.account_id)
        )

        if account is None or not _same(self._accounts.fingerprint(account), sign_in.fingerprint):
            return None, replace(session, sign_in=None)

        return PanelActor(account, account.permissions), replace(
            session, sign_in=replace(sign_in, seen=now)
        )

    def sign_in(self, session: PanelSession, account: Account) -> PanelSession:
        """``session`` signed in as ``account``, confirmed now; renew its id next (``Sessions``)."""
        now = self._now()

        return replace(
            session, sign_in=SignIn(account.id, self._accounts.fingerprint(account), now, now)
        )

    def confirmed(self, session: PanelSession) -> bool:
        """Whether the password or a code was given within CONFIRM_SECONDS (sudo mode)."""
        sign_in = session.sign_in

        return sign_in is not None and self._now() - sign_in.confirmed <= self.CONFIRM_SECONDS

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())


def _same(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode(), right.encode())
