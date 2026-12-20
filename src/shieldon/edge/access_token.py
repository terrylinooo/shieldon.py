"""An OAuth 2.0 access token an edge driver got for its API."""

import re
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Final, Self, final

from shieldon import _php
from shieldon.alerts.secret import Secret
from shieldon.clock.timestamp import Timestamp
from shieldon.edge.edge_json import EdgeJson
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.edge_sync_failed import EdgeSyncFailed

_TOKEN: Final = re.compile(r"[\x21-\x7e]+")
_DIGITS: Final = re.compile(r"[0-9]+")
# The longest lifetime taken from an answer: past it a datetime overflows,
# where PHP's DateTimeImmutable::modify() would wrap.
_MAX_LIFETIME: Final = 100 * 365 * 24 * 3600


@final
class AccessToken:
    """An OAuth 2.0 access token an edge driver got for its API.

    Google's from a service-account key, Azure's from Entra ID client
    credentials, kept in a Secret until it expires.
    """

    # A token this close to its expiry is fetched again, so a request never
    # goes out with one that expires on the way.
    MARGIN: Final = 60

    __slots__ = ("expires_at", "value")

    def __init__(self, value: str, expires_at: datetime) -> None:
        self.value = Secret(value)
        self.expires_at = expires_at

    def is_fresh_at(self, now: datetime) -> bool:
        """Whether the token can still be sent at ``now``."""
        return Timestamp.of(now) < Timestamp.of(self.expires_at) - self.MARGIN

    @classmethod
    def from_response(
        cls,
        provider: str,
        response: EdgeResponse,
        now: datetime,
        secrets: Iterable[str] = (),
    ) -> Self:
        """The token in a token endpoint's answer (RFC 6749, section 5.1).

        {"access_token": ..., "expires_in": ..., "token_type": "Bearer"}.
        ``secrets`` are redacted from the endpoint's error text. Raises
        EdgeSyncFailed when the endpoint refused the request (section 5.2) or
        answered without a token.
        """
        json = response.json()

        if not response.is_successful() or json is None:
            error = EdgeJson.get(json, "error")
            description = EdgeJson.get(json, "error_description")
            error = error if isinstance(error, str) else ""
            description = description if isinstance(description, str) else ""
            detail = _php.trim(error + ("" if description == "" else ": " + description))

            raise EdgeSyncFailed.sign_in_refused(provider, response.status, detail, secrets)

        token = EdgeJson.get(json, "access_token")
        expires_in = EdgeJson.get(json, "expires_in")

        # A numeric string is taken too; some token endpoints send one.
        if isinstance(expires_in, str) and _DIGITS.fullmatch(expires_in):
            expires_in = int(expires_in)

        if (
            not isinstance(token, str)
            or _TOKEN.fullmatch(token) is None
            or not isinstance(expires_in, int)
            or isinstance(expires_in, bool)
            or expires_in < 1
        ):
            raise EdgeSyncFailed.unexpected(provider, "no access token from the sign-in")

        return cls(token, now + timedelta(seconds=min(expires_in, _MAX_LIFETIME)))
