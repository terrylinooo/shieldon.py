"""An account's second factor, as stored."""

from dataclasses import dataclass, field
from typing import final


@final
@dataclass(frozen=True, slots=True)
class TwoFactorRecord:
    """An account's second factor, as stored (PHP: AccountStore::twoFactor()).

    ``secret`` is the sealed TOTP secret, ``confirmed_at`` when its setup
    was confirmed (None: begun and not confirmed, or none), ``recovery``
    the hashes of the recovery codes left and ``last_step`` the last TOTP
    time step used, so a code works once. The empty record is no second
    factor at all.
    """

    secret: str | None = field(default=None, repr=False)
    confirmed_at: int | None = None
    recovery: tuple[str, ...] = field(default=(), repr=False)
    last_step: int | None = None
