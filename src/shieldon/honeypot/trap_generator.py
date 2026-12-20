"""Makes decoy URLs that look like the endpoints a scanner hopes to find."""

import re
import secrets
from collections.abc import Callable, Iterable, MutableSequence
from datetime import datetime
from typing import Any, ClassVar, Final, Protocol, final

from shieldon.clock.system_clock import SystemClock
from shieldon.honeypot.trap import Trap
from shieldon.honeypot.trap_set import TrapSet

# Templates by keyword. "{p}" is an API prefix ("/api/v2", "/v1",
# "/internal/api"...), "{hex}" a token of 6 to 10 hexadecimal digits, "{id}"
# a number of 5 to 7 digits and "{k}" the keyword itself. Each holds "{hex}"
# or "{id}", so no two sites share a path.
_TEMPLATES: Final[dict[str, tuple[str, ...]]] = {
    "payment": (
        "{p}/payments/{hex}/capture",
        "{p}/payments/intents/{hex}/confirm",
        "{p}/payment-methods/{id}/verify",
        "{p}/payments/{id}/refunds",
    ),
    "order": (
        "{p}/orders/{id}/refund",
        "{p}/orders/{hex}/fulfillment",
        "{p}/orders/export/{hex}",
        "{p}/orders/{id}/cancel",
    ),
    "user": (
        "{p}/users/{id}/payment-methods",
        "{p}/users/{id}/sessions/revoke",
        "{p}/users/{hex}/impersonate",
        "{p}/users/{id}/api-tokens",
    ),
    "apple-pay": (
        "{p}/payments/apple-pay/validate-merchant/{hex}",
        "/checkout/apple-pay/session/{hex}",
        "{p}/wallets/apple-pay/{id}/merchant-session",
    ),
    "paypal": (
        "/checkout/paypal/capture/{hex}",
        "{p}/paypal/orders/{hex}/authorize",
        "{p}/payments/paypal/webhook/{hex}",
        "/paypal/ipn/{hex}",
    ),
    "google-pay": (
        "{p}/payments/google-pay/{hex}/token",
        "/checkout/google-pay/payment-data/{hex}",
        "{p}/wallets/google-pay/{id}/session",
    ),
    "invoice": (
        "/internal/invoices/export/{hex}",
        "{p}/invoices/{id}/pdf",
        "{p}/invoices/{hex}/mark-paid",
        "{p}/billing/invoices/{id}/void",
    ),
    "checkout": (
        "/checkout/{hex}/complete",
        "{p}/checkout/sessions/{hex}",
        "{p}/cart/{hex}/checkout",
    ),
    "refund": (
        "{p}/refunds/{id}/approve",
        "/internal/refunds/{hex}/process",
        "{p}/orders/{id}/refunds/{hex}",
    ),
    "wallet": (
        "{p}/wallet/{id}/withdraw",
        "{p}/wallets/{hex}/balance",
        "{p}/wallet/transfer/{hex}",
    ),
    "billing": (
        "{p}/billing/{hex}/portal",
        "{p}/billing/accounts/{id}/charge",
        "/internal/billing/reconcile/{hex}",
    ),
    "card": (
        "{p}/cards/{id}/tokenize",
        "{p}/cards/{hex}/reveal",
        "{p}/payment-cards/{id}/cvc-check",
    ),
    "subscription": (
        "{p}/subscriptions/{id}/cancel",
        "{p}/subscriptions/{hex}/upgrade",
        "{p}/subscriptions/{id}/invoices/{hex}",
    ),
    "payout": (
        "{p}/payouts/{hex}/release",
        "/internal/payouts/{id}/batch",
        "{p}/payouts/{id}/bank-account",
    ),
    "account": (
        "{p}/accounts/{id}/close",
        "{p}/account/{hex}/recovery-codes",
        "{p}/accounts/{id}/transfer-ownership",
    ),
    "admin": (
        "/internal/admin/users/{id}/export",
        "/_internal/admin/{hex}/audit",
        "{p}/admin/feature-flags/{hex}",
        "/internal/staff/{hex}/impersonate",
    ),
}
# For a keyword without templates of its own.
_GENERAL: Final = (
    "{p}/{k}/{id}/export",
    "{p}/{k}/{hex}/sync",
    "/internal/{k}/{id}/{hex}",
    "{p}/{k}/{hex}/confirm",
)
_PREFIXES: Final = (
    "/api",
    "/api/{v}",
    "/api/{v}",
    "/api/{v}",
    "/{v}",
    "/rest/{v}",
    "/internal/api",
    "/api/internal",
)
_VERSIONS: Final = ("v1", "v1", "v2", "v2", "v3")
# Segments of a path that say nothing about what it does, left out of its name.
_PLAIN: Final = frozenset({"api", "rest", "internal", "_internal", "v1", "v2", "v3"})
_HEX: Final = "0123456789abcdef"
# How many paths may be refused per trap before giving up.
_TRIES: Final = 50
_PLACEHOLDER: Final = re.compile(r"\{(p|hex|id)\}")
_WORD_BREAK: Final = re.compile(r"[^a-z0-9]+")


class Randomizer(Protocol):
    """Where a TrapGenerator gets its randomness; ``secrets.SystemRandom`` by default."""

    def randint(self, a: int, b: int, /) -> int:
        """A whole number from ``a`` to ``b``, both included."""
        ...

    def shuffle(self, x: MutableSequence[Any], /) -> None:
        """Shuffle ``x`` in place."""
        ...


@final
class TrapGenerator:
    """Makes decoy URLs that look like the endpoints a scanner hopes to find in a site's scripts.

    Payments, orders, users, wallets, invoices. Each keyword ("paypal",
    "invoice") has templates of real-looking paths; a keyword without any
    gets general ones built around it. Every template holds a random id or
    hexadecimal token, and the prefix and API version are picked at random
    too, so each site's set is its own and a scanner cannot keep a list of
    Shieldon's decoys to skip::

        /api/v2/payments/apple-pay/validate-merchant/7f3a9c2e
        /checkout/paypal/capture/b81d04f6a2
        /internal/invoices/export/3e9a1c77
        /api/users/482107/payment-methods

    The paths are in lower case, and ``allowed`` refuses any path the app
    already uses (its routes, the panel), which is then made again.

    Randomness comes from ``secrets.SystemRandom`` unless another source is
    given (tests give a seeded one).
    """

    MAX_COUNT: ClassVar[int] = 100
    # The keywords used when none are given.
    KEYWORDS: ClassVar[tuple[str, ...]] = (
        "payment",
        "order",
        "user",
        "apple-pay",
        "paypal",
        "google-pay",
        "invoice",
        "checkout",
        "refund",
        "wallet",
        "billing",
        "card",
        "subscription",
        "payout",
        "account",
        "admin",
    )

    def __init__(self, random: Randomizer | None = None) -> None:
        self._random: Randomizer = random if random is not None else secrets.SystemRandom()

    def generate(
        self,
        count: int,
        keywords: Iterable[str] = (),
        allowed: Callable[[str], bool] | None = None,
        now: datetime | None = None,
    ) -> TrapSet:
        """Make ``count`` traps around ``keywords`` (KEYWORDS when none are given).

        Keywords are lower case letters, digits and "-". ``allowed`` says
        whether a path may be used; None allows every path. Raise ValueError
        when the count is not between 1 and MAX_COUNT or a keyword does not
        fit, TypeError when ``keywords`` is a single string rather than a
        list, and RuntimeError when ``allowed`` refuses too many paths in a
        row.
        """
        if isinstance(keywords, str | bytes):
            msg = "The keywords must be a list of strings, not one string."
            raise TypeError(msg)

        if count < 1 or count > self.MAX_COUNT:
            msg = f"Make between 1 and {self.MAX_COUNT} traps, {count} asked."
            raise ValueError(msg)

        words = list(dict.fromkeys(keywords)) or list(self.KEYWORDS)

        for keyword in words:
            if Trap.FAMILY.fullmatch(keyword) is None:
                msg = (
                    f'"{keyword}" is not a keyword: use lower case letters, digits and "-", '
                    "32 at most."
                )
                raise ValueError(msg)

        # Spread over the keywords, in a random order, so a short set does not
        # always start with the same ones.
        self._random.shuffle(words)
        traps: dict[str, Trap] = {}
        refused = 0

        while len(traps) < count:
            keyword = words[len(traps) % len(words)]
            path, name = self._path(keyword)

            if path in traps or (allowed is not None and not allowed(path)):
                refused += 1

                if refused > _TRIES * count:
                    msg = (
                        f"Gave up after {refused} paths were taken or refused; make fewer traps "
                        "or give other keywords."
                    )
                    raise RuntimeError(msg)

                continue

            traps[path] = Trap(path, keyword, name)

        return TrapSet(traps.values(), now if now is not None else SystemClock().now())

    def _path(self, keyword: str) -> tuple[str, str]:
        """A path for ``keyword`` and its name."""
        templates = _TEMPLATES.get(keyword, _GENERAL)
        template = self._pick(templates).replace("{k}", keyword)
        prefix = self._pick(_PREFIXES)

        def fill(match: re.Match[str]) -> str:
            if match[1] == "p":
                return prefix.replace("{v}", self._pick(_VERSIONS))
            if match[1] == "hex":
                return self._hex(self._random.randint(6, 10))
            return str(self._random.randint(10_000, 9_999_999))

        return _PLACEHOLDER.sub(fill, template), _name_of(template)

    def _pick(self, choices: tuple[str, ...]) -> str:
        return choices[self._random.randint(0, len(choices) - 1)]

    def _hex(self, length: int) -> str:
        return "".join(_HEX[self._random.randint(0, 15)] for _ in range(length))


def _name_of(template: str) -> str:
    """A camelCase JavaScript name made of what a template says the path does.

    "{p}/payments/apple-pay/validate-merchant/{hex}" is
    "paymentsApplePayValidateMerchant". The prefix, ids and tokens are left
    out, so two traps may share a name; the build tells them apart.
    """
    words: list[str] = []

    for segment in template.split("/"):
        if segment == "" or segment.startswith("{") or segment in _PLAIN:
            continue

        for word in _WORD_BREAK.split(segment):
            if word:
                words.append(word if not words else _ucfirst(word))

    name = "".join(words)

    return "endpoint" + _ucfirst(name) if name == "" or name[0].isdigit() else name


def _ucfirst(word: str) -> str:
    return word[:1].upper() + word[1:]
