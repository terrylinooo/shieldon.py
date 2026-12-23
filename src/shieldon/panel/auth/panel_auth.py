"""Who is signed in to the admin panel."""

import hmac
from dataclasses import replace
from typing import Final, final

from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.panel.accounts.account import Account
from shieldon.panel.accounts.accounts import Accounts
from shieldon.panel.auth.panel_actor import PanelActor
from shieldon.panel.auth.two_factor_policy import TwoFactorPolicy
from shieldon.panel.sessions.challenge import Challenge
from shieldon.panel.sessions.panel_session import PanelSession
from shieldon.panel.sessions.sign_in import SignIn


@final
class PanelAuth:
    """Who is signed in to the admin panel (PHP: Auth\\PanelAuth, "shieldon" mode).

    A session's ``SignIn`` holds the account. It ends after
    ``session_minutes`` without a request, when the password changes (the
    fingerprint no longer matches) and when the account is gone. Nothing
    lets a visitor in without one. Signing in counts as giving the
    password, for sudo mode. Between a right password and its code, the
    session holds a ``Challenge`` instead, for ``CHALLENGE_SECONDS``.

    Each method takes a session and gives the one to keep; the caller
    renews the session's id where it says so (``Sessions.renew()``).
    """

    __slots__ = ("_accounts", "_clock", "_policy", "_session_seconds")

    # Sensitive changes need the password or a code within this time.
    CONFIRM_SECONDS: Final = 900
    # How long a password stays good for its second step.
    CHALLENGE_SECONDS: Final = 300

    def __init__(
        self, accounts: Accounts, policy: TwoFactorPolicy, clock: Clock, session_minutes: int
    ) -> None:
        self._accounts = accounts
        self._policy = policy
        self._clock = clock
        self._session_seconds = session_minutes * 60

    @property
    def session_minutes(self) -> int:
        return self._session_seconds // 60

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

        actor = PanelActor(
            account,
            account.permissions,
            not account.two_factor and self._policy.requires(account),
        )

        return actor, replace(session, sign_in=replace(sign_in, seen=now))

    def sign_in(self, session: PanelSession, account: Account) -> PanelSession:
        """``session`` signed in as ``account``, confirmed now; renew its id next.

        The challenge, if any, is over. It records no sign-in: ``login()``
        does; ``sign_in()`` alone keeps an account signed in after its
        password changed.
        """
        now = self._now()

        return replace(
            session,
            sign_in=SignIn(account.id, self._accounts.fingerprint(account), now, now),
            challenge=None,
        )

    def login(self, session: PanelSession, account: Account, ip: str | None) -> PanelSession:
        """Sign ``account`` in and record the sign-in's time and address; renew the id next."""
        self._accounts.record_login(account, ip)

        return self.sign_in(session, account)

    @staticmethod
    def logout(session: PanelSession) -> PanelSession:
        """Neither signed in nor challenged; renew the id and the CSRF token next."""
        return replace(session, sign_in=None, challenge=None)

    def challenge(self, session: PanelSession, account: Account) -> PanelSession:
        """The password of ``account`` was right; its code comes next. Renew the id next.

        Whoever the session was signed in as before is signed out: the
        session is the new sign-in's.
        """
        return replace(
            session,
            sign_in=None,
            challenge=Challenge(account.id, self._accounts.fingerprint(account), self._now()),
        )

    def challenged(self, session: PanelSession) -> tuple[Account | None, PanelSession]:
        """The account whose password was right a moment ago, waiting for its code.

        None, and the challenge taken out of the session, when it waited
        longer than CHALLENGE_SECONDS, the password changed since or the
        account is gone.
        """
        challenge = session.challenge

        if challenge is None:
            return None, session

        account = (
            None
            if self._now() - challenge.at > self.CHALLENGE_SECONDS
            else self._accounts.find(challenge.account_id)
        )

        if account is None or not _same(self._accounts.fingerprint(account), challenge.fingerprint):
            return None, replace(session, challenge=None)

        return account, session

    def confirm(self, session: PanelSession) -> PanelSession:
        """The password or a code was given again just now (sudo mode); renew the id next."""
        sign_in = session.sign_in

        if sign_in is None:
            return session

        return replace(session, sign_in=replace(sign_in, confirmed=self._now()))

    def confirmed(self, session: PanelSession) -> bool:
        """Whether the password or a code was given within CONFIRM_SECONDS (sudo mode)."""
        sign_in = session.sign_in

        return sign_in is not None and self._now() - sign_in.confirmed <= self.CONFIRM_SECONDS

    def _now(self) -> int:
        return Timestamp.of(self._clock.now())


def _same(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode(), right.encode())
