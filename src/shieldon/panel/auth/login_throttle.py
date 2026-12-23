"""Slows down password and code guessing at the admin panel's sign-in."""

from typing import Final, final

from shieldon.panel.accounts.account import Account
from shieldon.panel.limits.rate_limiter import RateLimiter


@final
class LoginThrottle:
    """Slows down password and code guessing (PHP: Auth\\LoginThrottle; the contract's table).

    Passwords are counted per username and address, and per address; an
    unknown username counts the same as a known one, so the answers never
    say whether an account exists. Codes (and the password given again in
    sudo mode, or as the current one to change it) are counted per account
    and address, and per account from every address together, so someone
    who knows the password cannot spread code guesses over many
    addresses. A right password clears the username's count, not the
    address's; a right code clears the account's counts.
    """

    __slots__ = ("_limiter",)

    PER_USERNAME: Final = 5
    PER_ADDRESS: Final = 20
    CODES: Final = 5
    # Wrong codes an account may get from all addresses together...
    CODES_PER_ACCOUNT: Final = 15
    # ...within this time.
    ACCOUNT_DECAY_SECONDS: Final = 900
    DECAY_SECONDS: Final = 60

    def __init__(self, limiter: RateLimiter) -> None:
        self._limiter = limiter

    def password_wait(self, ip: str, username: str) -> int:
        """Seconds to wait before the next password attempt, or 0."""
        return self._wait(
            (_user_key(ip, username), self.PER_USERNAME), (_address_key(ip), self.PER_ADDRESS)
        )

    def failed_password(self, ip: str, username: str) -> None:
        self._limiter.hit(_user_key(ip, username), self.DECAY_SECONDS)
        self._limiter.hit(_address_key(ip), self.DECAY_SECONDS)

    def passed(self, ip: str, username: str) -> None:
        self._limiter.clear(_user_key(ip, username))

    def code_wait(self, ip: str, account: Account) -> int:
        """Seconds to wait before the next code attempt, or 0."""
        return self._wait(
            (_account_key(account), self.CODES_PER_ACCOUNT), (_code_key(ip, account), self.CODES)
        )

    def failed_code(self, ip: str, account: Account) -> None:
        self._limiter.hit(_code_key(ip, account), self.DECAY_SECONDS)
        self._limiter.hit(_account_key(account), self.ACCOUNT_DECAY_SECONDS)

    def passed_code(self, ip: str, account: Account) -> None:
        self._limiter.clear(_code_key(ip, account))
        self._limiter.clear(_account_key(account))

    def _wait(self, *counters: tuple[str, int]) -> int:
        for key, max_attempts in counters:
            if self._limiter.too_many(key, max_attempts):
                return max(1, self._limiter.available_in(key))

        return 0


def _user_key(ip: str, username: str) -> str:
    return f"shieldon-login:{username.strip().lower()}|{ip}"


def _address_key(ip: str) -> str:
    return f"shieldon-login-ip:{ip}"


def _account_key(account: Account) -> str:
    return f"shieldon-login-account:{account.id}"


def _code_key(ip: str, account: Account) -> str:
    return f"shieldon-login-code:{account.id}|{ip}"
