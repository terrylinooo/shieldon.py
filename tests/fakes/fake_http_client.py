"""An HttpClient that keeps every request and gives one canned answer."""

import json
from typing import final

from shieldon.http_client.message import HttpRequest, HttpResponse


@final
class FakeHttpClient:
    """An ``HttpClient`` that keeps every request and gives one canned answer (or raises it)."""

    def __init__(self, answer: HttpResponse | Exception | None = None) -> None:
        self.requests: list[HttpRequest] = []
        self._answer = HttpResponse(200) if answer is None else answer

    def send(self, request: HttpRequest) -> HttpResponse:
        self.requests.append(request)
        if isinstance(self._answer, Exception):
            raise self._answer
        return self._answer

    def last_json(self) -> dict[str, object]:
        """The JSON body of the last request, or an empty dict."""
        data: object = json.loads(self.requests[-1].body or b"null")
        return data if isinstance(data, dict) else {}
