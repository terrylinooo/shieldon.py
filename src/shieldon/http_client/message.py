"""The request and response an ``HttpClient`` sends and returns (PHP: PSR-7 messages)."""

from dataclasses import dataclass
from typing import final


def _find(headers: tuple[tuple[str, str], ...], name: str) -> str | None:
    wanted = name.lower()
    values = [value for key, value in headers if key.lower() == wanted]
    return ", ".join(values) if values else None


@final
@dataclass(frozen=True, slots=True)
class HttpRequest:
    """An HTTP request: method, absolute URL, header pairs in order, body bytes."""

    method: str
    url: str
    headers: tuple[tuple[str, str], ...] = ()
    body: bytes = b""

    def header(self, name: str) -> str | None:
        """A header's values joined with ", " (PSR-7's ``getHeaderLine()``), or None."""
        return _find(self.headers, name)


@final
@dataclass(frozen=True, slots=True)
class HttpResponse:
    """An HTTP response: status, header pairs in order, body bytes."""

    status: int
    headers: tuple[tuple[str, str], ...] = ()
    body: bytes = b""

    def header(self, name: str) -> str | None:
        """A header's values joined with ", " (PSR-7's ``getHeaderLine()``), or None."""
        return _find(self.headers, name)
