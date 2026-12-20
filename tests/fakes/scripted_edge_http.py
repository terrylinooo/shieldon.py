"""An EdgeHttp that answers with a callable, given the method and URL, and keeps every request."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import final

from shieldon.edge.edge_response import EdgeResponse


@final
@dataclass(frozen=True, slots=True)
class SentRequest:
    """One request an EdgeHttp fake was given."""

    method: str
    url: str
    headers: dict[str, str]
    body: str


@final
class ScriptedEdgeHttp:
    """An EdgeHttp that answers with a callable, given the method and URL; keeps the requests."""

    def __init__(self, answer: Callable[[str, str], EdgeResponse]) -> None:
        self.requests: list[SentRequest] = []
        self._answer = answer

    def send(
        self,
        provider: str,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: str = "",
    ) -> EdgeResponse:
        self.requests.append(SentRequest(method, url, dict(headers or {}), body))

        return self._answer(method, url)
