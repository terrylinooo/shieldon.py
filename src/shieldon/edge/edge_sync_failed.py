"""An edge firewall could not be reached, refused a change, or answered oddly."""

import re
from collections.abc import Iterable
from typing import Final, Self, final

from shieldon import _php
from shieldon.alerts.truncate import Truncate

_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f]+")


@final
class EdgeSyncFailed(RuntimeError):
    """An edge firewall could not be reached, refused a change, or answered oddly.

    The message names the provider and, when there is one, the HTTP status
    and the provider's own explanation, with the credentials the driver
    passed redacted. It never holds the client's own exception, which may
    quote a URL or a header, so it is safe to log and to show. Build one
    with the named constructors.
    """

    # The longest explanation kept from the provider's answer.
    MAX_DETAIL: Final = 300

    def __init__(self, provider: str, message: str) -> None:
        """``provider`` is the service ("Cloudflare")."""
        super().__init__(message)
        self.provider = provider

    def __reduce__(self) -> tuple[type["EdgeSyncFailed"], tuple[str, str]]:
        """Pickled with its provider, not from ``args`` (the message alone)."""
        return (EdgeSyncFailed, (self.provider, str(self)))

    @classmethod
    def invalid_request(cls, provider: str) -> Self:
        return cls(provider, f"{provider}: the request could not be built; check the settings.")

    @classmethod
    def unreachable(cls, provider: str, cause: str = "") -> Self:
        """``cause`` says what went wrong in a few words free of secrets; empty if unknown."""
        return cls(provider, f"{provider} could not be reached{f' ({cause})' if cause else ''}.")

    @classmethod
    def refused(
        cls, provider: str, status: int, detail: str = "", secrets: Iterable[str] = ()
    ) -> Self:
        """The provider refused the request, with HTTP ``status`` and its explanation in ``detail``.

        Every non-empty string in ``secrets`` (the API token, say) is
        redacted from it.
        """
        detail = _clean(detail, secrets)
        return cls(
            provider, f"{provider} answered with HTTP {status}{': ' + detail if detail else '.'}"
        )

    @classmethod
    def sign_in_refused(
        cls, provider: str, status: int, detail: str = "", secrets: Iterable[str] = ()
    ) -> Self:
        """The provider's sign-in (an OAuth token endpoint) refused the credentials.

        With HTTP ``status`` and, in ``detail``, its explanation, every
        non-empty string in ``secrets`` redacted.
        """
        detail = _clean(detail, secrets)
        return cls(
            provider,
            f"{provider} could not sign in (HTTP {status}){': ' + detail if detail else '.'}",
        )

    @classmethod
    def too_many(cls, provider: str, count: int, capacity: int, hint: str) -> Self:
        """More entries than the list can hold: ``count`` wanted, ``capacity`` at most."""
        return cls(
            provider,
            f"{provider} can hold {capacity} entries here and {count} are wanted; {hint}",
        )

    @classmethod
    def unexpected(cls, provider: str, what: str) -> Self:
        """The answer is not what the provider's API documents: ``what`` says how."""
        return cls(provider, f"{provider} gave an unexpected answer: {what}.")

    @classmethod
    def operation_failed(cls, provider: str, detail: str = "", secrets: Iterable[str] = ()) -> Self:
        """A change the provider accepted failed while it was being applied."""
        detail = _clean(detail, secrets)
        return cls(
            provider, f"{provider} could not apply the change{': ' + detail if detail else '.'}"
        )

    @classmethod
    def still_pending(cls, provider: str, seconds: int) -> Self:
        """A change the provider accepted was still being applied after ``seconds``."""
        return cls(
            provider,
            f"{provider} was still applying the change after about {seconds} seconds; "
            "the next run picks up where it stands.",
        )


def _clean(text: str, secrets: Iterable[str]) -> str:
    text = _php.trim(_CONTROL.sub(" ", text))
    # The longest first, so a secret that holds another is redacted whole.
    for secret in sorted((s for s in secrets if s != ""), key=len, reverse=True):
        text = text.replace(secret, "[redacted]")

    return Truncate.to(text, EdgeSyncFailed.MAX_DETAIL)
