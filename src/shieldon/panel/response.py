"""What the admin panel answers."""

import json
from dataclasses import dataclass, field, replace
from typing import Self, final


@final
@dataclass(frozen=True, slots=True)
class PanelResponse:
    """What the admin panel answers: a status, headers in order and a body.

    The ASGI and WSGI apps add ``Content-Length`` and send no body for a
    HEAD request.
    """

    status: int
    headers: tuple[tuple[str, str], ...] = ()
    body: bytes = field(default=b"", repr=False)

    @classmethod
    def json(cls, status: int, data: object) -> Self:
        body = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

        return cls(status, (("Content-Type", "application/json"),), body)

    @classmethod
    def html(cls, status: int, text: str) -> Self:
        return cls(status, (("Content-Type", "text/html; charset=utf-8"),), text.encode("utf-8"))

    @classmethod
    def redirect(cls, location: str) -> Self:
        return cls(302, (("Location", location),))

    def with_headers(self, *headers: tuple[str, str]) -> Self:
        return replace(self, headers=(*self.headers, *headers))

    def header(self, name: str) -> str | None:
        """The first header named ``name``, by any case; None when there is none."""
        lower = name.lower()

        return next((value for key, value in self.headers if key.lower() == lower), None)
