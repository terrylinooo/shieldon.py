"""Who a session is signed in as."""

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class SignIn:
    """Who a session is signed in as (PHP: the ``shieldon_panel`` session key).

    ``fingerprint`` is ``Accounts.fingerprint()`` at the sign-in: the
    sign-in ends when the password changes. ``seen`` is the last request's
    time and ``confirmed`` the last time the password or a code was given
    (sudo mode). Times are Unix timestamps.
    """

    account_id: int
    fingerprint: str
    seen: int
    confirmed: int
