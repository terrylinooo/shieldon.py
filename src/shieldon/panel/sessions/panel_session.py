"""One visitor's session with the admin panel, as its store keeps it."""

import json
from dataclasses import dataclass, field
from typing import Self, TypeGuard, final

from shieldon.panel.sessions.challenge import Challenge
from shieldon.panel.sessions.sign_in import SignIn


@final
@dataclass(frozen=True, slots=True)
class PanelSession:
    """One visitor's session with the admin panel, kept server-side.

    The cookie holds only an opaque random id; this is what the store
    keeps for it: the CSRF token, when the session ends if no request
    comes (``expires_at``, a Unix timestamp), once signed in, who, and
    between a right password and its code, the ``challenge``.
    """

    csrf_token: str = field(repr=False)
    expires_at: int
    sign_in: SignIn | None = None
    challenge: Challenge | None = None

    def to_json(self) -> str:
        sign_in, challenge = self.sign_in, self.challenge

        return json.dumps(
            {
                "csrf_token": self.csrf_token,
                "expires_at": self.expires_at,
                "sign_in": None
                if sign_in is None
                else {
                    "account_id": sign_in.account_id,
                    "fingerprint": sign_in.fingerprint,
                    "seen": sign_in.seen,
                    "confirmed": sign_in.confirmed,
                },
                "challenge": None
                if challenge is None
                else {
                    "account_id": challenge.account_id,
                    "fingerprint": challenge.fingerprint,
                    "at": challenge.at,
                },
            },
            separators=(",", ":"),
        )

    @classmethod
    def from_json(cls, text: str) -> Self | None:
        """The session ``to_json()`` wrote; None for anything else."""
        try:
            data = json.loads(text)
        except ValueError:
            return None

        if not isinstance(data, dict):
            return None

        csrf_token, expires_at = data.get("csrf_token"), data.get("expires_at")

        if isinstance(csrf_token, str) and _is_int(expires_at):
            return cls(
                csrf_token,
                expires_at,
                _sign_in(data.get("sign_in")),
                _challenge(data.get("challenge")),
            )

        return None


def _sign_in(value: object) -> SignIn | None:
    if not isinstance(value, dict):
        return None

    account_id, fingerprint = value.get("account_id"), value.get("fingerprint")
    seen, confirmed = value.get("seen"), value.get("confirmed")

    if (
        _is_int(account_id)
        and _is_int(seen)
        and _is_int(confirmed)
        and isinstance(fingerprint, str)
    ):
        return SignIn(account_id, fingerprint, seen, confirmed)

    return None


def _challenge(value: object) -> Challenge | None:
    if not isinstance(value, dict):
        return None

    account_id, fingerprint, at = value.get("account_id"), value.get("fingerprint"), value.get("at")

    if _is_int(account_id) and _is_int(at) and isinstance(fingerprint, str):
        return Challenge(account_id, fingerprint, at)

    return None


def _is_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)
