"""A request to the admin panel, as the ASGI and WSGI apps hand it over."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import final


@final
@dataclass(frozen=True, slots=True)
class PanelRequest:
    """A request to the admin panel, with no framework type in it.

    ``path`` is from the site's root, decoded (``/shieldon/login``), the
    mount point included: the panel finds its own path in it. ``headers`` have
    lower-case names, a repeated header joined with ", ". ``client_ip``
    is the visitor's address as the panel's ``VisitorFactory`` reads it
    (trusted proxies included), empty when the server gave none.
    """

    method: str
    path: str
    query: Mapping[str, str] = field(default_factory=dict)
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes = field(default=b"", repr=False)
    client_ip: str = ""

    def header(self, name: str) -> str | None:
        return self.headers.get(name.lower())

    def cookie(self, name: str) -> str | None:
        """The first cookie named ``name`` in the Cookie header; None when there is none."""
        for pair in (self.header("cookie") or "").split(";"):
            key, sep, value = pair.strip().partition("=")

            if sep and key == name:
                return value.strip().strip('"')

        return None

    def expects_json(self) -> bool:
        """Whether the answer should be JSON: Laravel's ``Request::expectsJson()``.

        An XMLHttpRequest (not PJAX) that accepts anything, or a request
        whose most wanted type is JSON (``application/json``, ``+json``).
        """
        types = _accepted(self.header("accept") or "")
        first = types[0] if types else ""
        ajax = (self.header("x-requested-with") or "") == "XMLHttpRequest"
        pjax = self.header("x-pjax") is not None
        wants_json = "/json" in first or "+json" in first

        return (ajax and not pjax and first in {"", "*/*", "*"}) or wants_json


def _accepted(accept: str) -> list[str]:
    """The media types of an Accept header, most wanted first (by ``q``, then by order)."""
    ranked: list[tuple[float, int, str]] = []

    for index, item in enumerate(accept.split(",")):
        media, *parameters = (part.strip() for part in item.split(";"))

        if not media:
            continue

        quality = 1.0

        for parameter in parameters:
            name, _, value = parameter.partition("=")

            if name.strip().lower() == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0

        ranked.append((-quality, index, media.lower()))

    return [media for _, _, media in sorted(ranked)]
