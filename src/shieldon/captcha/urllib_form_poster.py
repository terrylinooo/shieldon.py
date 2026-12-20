"""A FormPoster on any ``HttpClient``."""

import json
from collections.abc import Mapping
from typing import Final, final

from shieldon import _php
from shieldon.captcha._encoding import form_encode
from shieldon.contracts.http_client import HttpClient
from shieldon.http_client.errors import HttpClientError
from shieldon.http_client.message import HttpRequest

_JSON_DEPTH: Final = 512


def _refuse_constant(name: str) -> object:
    # PHP's json_decode() refuses NaN and Infinity.
    msg = f"{name} is not JSON."
    raise ValueError(msg)


@final
class UrllibFormPoster:
    """A ``FormPoster`` on any ``HttpClient`` (PHP: ``Psr18FormPoster``).

    Give the client a short timeout (a few seconds; ``UrllibClient``'s
    default is 5): the visitor waits for the answer.
    """

    __slots__ = ("_client",)

    def __init__(self, client: HttpClient) -> None:
        self._client = client

    def post(self, url: str, fields: Mapping[str, str]) -> dict[str, object] | None:
        """POST ``fields`` form-encoded to ``url``; the decoded JSON object, or None."""
        request = HttpRequest(
            "POST",
            url,
            (
                ("Content-Type", "application/x-www-form-urlencoded"),
                ("Accept", "application/json"),
            ),
            form_encode(fields).encode("ascii"),
        )

        try:
            response = self._client.send(request)
        except HttpClientError:
            return None

        if response.status < 200 or response.status >= 300:
            return None

        try:
            data: object = json.loads(
                response.body.decode("utf-8"), parse_constant=_refuse_constant
            )
        except (ValueError, RecursionError):
            return None

        # json_decode()'s default depth: 512, counted as _php.nests_to() counts.
        if not isinstance(data, dict) or _php.nests_to(data, _JSON_DEPTH):
            return None

        return data
