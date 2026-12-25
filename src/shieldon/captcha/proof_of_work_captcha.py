"""A proof-of-work check: the visitor's browser finds a number, then sends the form itself."""

import hashlib
import hmac
import re
import secrets
from collections.abc import Mapping
from importlib import resources
from typing import Final, final

from shieldon import _php
from shieldon.captcha._signing import mac
from shieldon.captcha.form_options import FormOptions
from shieldon.captcha.html import Html
from shieldon.clock.timestamp import Timestamp
from shieldon.contracts.clock import Clock
from shieldon.contracts.counter_store import CounterStore
from shieldon.inspection.visitor import Visitor

_TOKEN: Final = re.compile(
    r"([a-f0-9]{32})\.([0-9]{1,12})\.([0-9]{1,8})\.([a-f0-9]{64})\.([A-Za-z0-9_-]{43})"
)

# A whole number without leading zeros, no longer than MAX_MAX_NUMBER.
_ANSWER: Final = re.compile(r"0|[1-9][0-9]{0,7}")

_BLOCKED: Final = (
    "This check runs a script in your browser. If this message stays, JavaScript is off or"
    " blocked: turn it on and reload the page, or, if it is on, the site's security settings"
    " are blocking the check; please contact the site."
)


@final
class ProofOfWorkCaptcha:
    """A proof-of-work check: the visitor's browser runs a script that finds a number.

    Then it submits the form on its own. Nothing to type or click, no third
    party, no cookie, and it works on plain-HTTP pages.

    What it proves is that the client runs JavaScript; the CPU it burns is
    not the point. A scripted solver (the same search in native code) pays a
    few milliseconds per token, and solving lifts the challenge and starts
    the filters' counts over (``ResolveChallenge``), so such a client is held
    back only by the challenge route's throttle. Sites that must stop
    scrapers should use the image CAPTCHA, Turnstile or reCAPTCHA.

    The server picks a random salt and a secret number n from 0 to
    ``max_number``, and publishes challenge = SHA-256(salt . n). The browser
    tries every number until one hashes to the challenge; the server checks
    the answer with a single hash. The salt is the token's random nonce.

    The form carries a signed token instead of server-side state:
    nonce.expires.max.challenge.mac. One HMAC covers every value before it
    and the visitor's IP, so no part can be swapped, extended or moved to
    another address. Forged tokens are refused before the CounterStore is
    touched. Each token is good for one try: the first answer posted with it
    spends it, right or wrong, so the server cannot be used to test numbers.
    The store must be shared by every worker, as for the filters. A token
    dated up to CLOCK_SKEW seconds beyond the lifetime passes, for servers
    whose clocks differ a little.

    The browser script (``scripts/proof-of-work.js``) is inlined with the
    page's CSP nonce: with a Content-Security-Policy, the page must pass its
    nonce (``FormOptions``) or the script is blocked. After a failed try
    (``options.retry``) it waits for the visitor to press the button instead
    of sending the form itself.
    """

    ANSWER: Final = "shieldon_pow"

    TOKEN: Final = "shieldon_pow_token"  # NOSONAR(S6418) # noqa: S105 -- a form field name

    # The default difficulty: worst case about 0.3 seconds in desktop Chrome,
    # 1 to 1.5 seconds on a mid-range phone; the average is half of that.
    DEFAULT_MAX_NUMBER: Final = 250_000

    # The lowest difficulty accepted.
    MIN_MAX_NUMBER: Final = 1_000

    # The highest difficulty accepted: beyond it old phones take minutes. The script has
    # the same limit.
    MAX_MAX_NUMBER: Final = 10_000_000

    # Seconds a token may be dated beyond the lifetime, for servers whose clocks differ.
    CLOCK_SKEW: Final = 5

    SCRIPT: Final = resources.files("shieldon.captcha") / "scripts" / "proof-of-work.js"

    __slots__ = ("_clock", "_counters", "_max_number", "_secret", "_ttl")

    def __init__(
        self,
        secret: str,
        counters: CounterStore,
        clock: Clock,
        max_number: int = DEFAULT_MAX_NUMBER,
        ttl: int = 300,
    ) -> None:
        """Raise ValueError when an option is out of range.

        ``secret`` is at least 16 bytes, kept on the server; ``max_number``
        the difficulty, the highest number the browser may have to try;
        ``ttl`` the seconds a visitor's browser has to solve and send it.
        """
        secret_bytes = _php.utf8_bytes(secret)

        if len(secret_bytes) < 16:
            msg = "The proof-of-work CAPTCHA secret must be at least 16 bytes long."
            raise ValueError(msg)

        if max_number < self.MIN_MAX_NUMBER or max_number > self.MAX_MAX_NUMBER:
            msg = (
                "The proof-of-work CAPTCHA difficulty must be between "
                f"{self.MIN_MAX_NUMBER} and {self.MAX_MAX_NUMBER}, {max_number} given."
            )
            raise ValueError(msg)

        if ttl < 1:
            msg = f"The proof-of-work CAPTCHA lifetime must be at least one second, {ttl} given."
            raise ValueError(msg)

        self._secret = secret_bytes
        self._counters = counters
        self._clock = clock
        self._max_number = max_number
        self._ttl = ttl

    def __repr__(self) -> str:
        return f"ProofOfWorkCaptcha(max_number={self._max_number}, ttl={self._ttl})"

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        """The challenge's values and texts, a status line, the fields and the inlined script.

        Until the script runs, the status line covers both reasons it may not
        (JavaScript off, or blocked by the page's CSP), so there is no
        separate ``<noscript>`` message to contradict it.
        """
        nonce = secrets.token_hex(16)
        top = str(self._max_number)
        challenge = hashlib.sha256(
            f"{nonce}{_php.random_int(0, self._max_number)}".encode("ascii")
        ).hexdigest()
        expires = str(Timestamp.of(self._clock.now()) + self._ttl)
        token = ".".join(
            (nonce, expires, top, challenge, self._mac(nonce, expires, top, challenge, visitor.ip))
        )

        def text(key: str, default: str) -> str:
            return Html.escape(options.text(key, default))

        return (
            f'<div class="shieldon-pow-captcha" data-salt="{nonce}" data-challenge="{challenge}"'
            f' data-max="{top}" data-submit="{"manual" if options.retry else "auto"}"'
            f' data-working="{text("pow.working", "Checking your browser…")}"'
            f' data-done="{text("pow.done", "Done. Continuing…")}"'
            f' data-ready="{text("pow.ready", "Done. Press the button to continue.")}"'
            ' data-failed="'
            + text(
                "pow.failed",
                "Your browser could not finish the check. Send the form to try a new one.",
            )
            + '">'
            '<p class="shieldon-pow-status" role="status" aria-live="polite">'
            f"{text('pow.blocked', _BLOCKED)}</p>"
            f'<input type="hidden" name="{self.ANSWER}" value="">'
            f'<input type="hidden" name="{self.TOKEN}" value="{token}">'
            f"</div>{Html.script(self.SCRIPT, options.nonce)}"
        )

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        """Whether the number hashes to the token's challenge; the token is spent by this call."""
        answer = input.get(self.ANSWER)
        token = input.get(self.TOKEN)

        if not isinstance(answer, str) or not isinstance(token, str):
            return False

        parts = _TOKEN.fullmatch(token)
        if _ANSWER.fullmatch(answer) is None or parts is None:
            return False

        nonce, expires, top, challenge, token_mac = parts.groups()
        left = int(expires) - Timestamp.of(self._clock.now())

        if (
            left <= 0
            or left > self._ttl + self.CLOCK_SKEW
            or not hmac.compare_digest(
                self._mac(nonce, expires, top, challenge, visitor.ip).encode(), token_mac.encode()
            )
        ):
            return False

        # Spend the token before comparing, so each costs a full search and
        # the server cannot be asked whether a number is right.
        if self._counters.increment(f"shieldon:captcha:pow:{nonce}", left) != 1:
            return False

        return int(answer) <= int(top) and hmac.compare_digest(
            challenge.encode(),
            hashlib.sha256(f"{nonce}{answer}".encode("ascii")).hexdigest().encode(),
        )

    def _mac(self, *values: str) -> str:
        return mac(self._secret, "shieldon-pow-captcha-v1", *values)
