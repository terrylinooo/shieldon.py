"""A password that was right, waiting for its second factor."""

from dataclasses import dataclass
from typing import final


@final
@dataclass(frozen=True, slots=True)
class Challenge:
    """A password that was right, waiting for its code (PHP: the ``shieldon_panel_challenge`` key).

    ``fingerprint`` is ``Accounts.fingerprint()`` when the password was
    given, ``at`` when (a Unix timestamp): the code must follow within
    ``PanelAuth.CHALLENGE_SECONDS``, before the password changes.
    """

    account_id: int
    fingerprint: str
    at: int
