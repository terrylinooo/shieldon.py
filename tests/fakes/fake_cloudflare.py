"""The parts of Cloudflare's Lists API that CloudflareIpList uses, kept in memory."""

import hashlib
import json
from collections.abc import Mapping
from typing import Final, final
from urllib.parse import parse_qs, urlsplit

from tests.fakes.scripted_edge_http import SentRequest

from shieldon.edge.edge_response import EdgeResponse

TOKEN: Final = "cf-token-AbC123_secret-value-xyz0987654321"  # noqa: S105 - a test token
ACCOUNT: Final = "0123456789abcdef0123456789abcdef"
LIST: Final = "fedcba9876543210fedcba9876543210"


def md5(text: str) -> str:
    """The id the fake gives an item: md5 of its IP, as PHP's md5()."""
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


@final
class FakeCloudflare:
    """The parts of Cloudflare's Lists API that CloudflareIpList uses, kept in memory.

    Answers are shaped as the API reference documents them
    (https://developers.cloudflare.com/api/resources/rules/subresources/lists/).
    Items keep their order of arrival; the cursor is the offset of the next
    page. Each bulk operation answers "pending" ``pending_polls`` times,
    then "completed", or "failed" with ``fail_with``.
    """

    def __init__(self) -> None:
        # Keyed by id.
        self.items: dict[str, dict[str, str]] = {}
        self.requests: list[SentRequest] = []
        self.pending_polls = 1
        self.fail_with: str | None = None
        # Polls left before an operation completes.
        self._operations: dict[str, int] = {}
        self._next_operation = 1

    def seed(self, ips: list[str]) -> None:
        for ip in ips:
            self.items[md5(ip)] = {"id": md5(ip), "ip": ip, "comment": "added by hand"}

    def ips(self) -> list[str]:
        return [item["ip"] for item in self.items.values()]

    def calls(self) -> list[str]:
        """ "METHOD path" of every request."""
        return [f"{r.method} {urlsplit(r.url).path[len('/client/v4') :]}" for r in self.requests]

    def send(
        self,
        provider: str,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: str = "",
    ) -> EdgeResponse:
        headers = dict(headers or {})
        self.requests.append(SentRequest(method, url, headers, body))

        if headers.get("Authorization", "") != "Bearer " + TOKEN:
            return error(403, 10000, "Authentication error")

        parts = urlsplit(url)
        path = parts.path
        query = {key: values[0] for key, values in parse_qs(parts.query).items()}
        items = f"/client/v4/accounts/{ACCOUNT}/rules/lists/{LIST}/items"
        operations = f"/client/v4/accounts/{ACCOUNT}/rules/lists/bulk_operations/"

        if path == items and method == "GET":
            return self._page(query)
        if path == items and method == "POST":
            return self._append(body)
        if path == items and method == "DELETE":
            return self._delete(body)
        if path.startswith(operations) and method == "GET":
            return self._operation(path[len(operations) :])

        return error(404, 7003, "No route for the URI")

    def _page(self, query: dict[str, str]) -> EdgeResponse:
        per_page = int(query.get("per_page", "25"))
        offset = int(query.get("cursor", "0"))
        page = list(self.items.values())[offset : offset + per_page]
        following = offset + per_page
        cursors: dict[str, str] = {"before": str(offset)}

        if following < len(self.items):
            cursors["after"] = str(following)

        return ok(
            [
                {
                    **item,
                    "created_on": "2026-12-01T00:00:00Z",
                    "modified_on": "2026-12-01T00:00:00Z",
                }
                for item in page
            ],
            {"cursors": cursors},
        )

    def _append(self, body: str) -> EdgeResponse:
        for item in json.loads(body):
            self.items[md5(item["ip"])] = {
                "id": md5(item["ip"]),
                "ip": item["ip"],
                "comment": item.get("comment", ""),
            }

        return self._started()

    def _delete(self, body: str) -> EdgeResponse:
        for item in json.loads(body).get("items", []):
            self.items.pop(item["id"], None)

        return self._started()

    def _started(self) -> EdgeResponse:
        operation_id = f"{self._next_operation:032x}"
        self._next_operation += 1
        self._operations[operation_id] = self.pending_polls

        return ok({"operation_id": operation_id})

    def _operation(self, operation_id: str) -> EdgeResponse:
        if operation_id not in self._operations:
            return error(404, 10001, "operation not found")

        if self._operations[operation_id] > 0:
            self._operations[operation_id] -= 1
            return ok({"id": operation_id, "status": "pending"})

        if self.fail_with is None:
            return ok(
                {"id": operation_id, "status": "completed", "completed": "2026-12-01T00:00:01Z"}
            )

        return ok(
            {
                "id": operation_id,
                "status": "failed",
                "error": self.fail_with,
                "completed": "2026-12-01T00:00:01Z",
            }
        )


def ok(result: object, info: Mapping[str, object] | None = None) -> EdgeResponse:
    body: dict[str, object] = {"result": result, "success": True, "errors": [], "messages": []}

    if info is not None:
        body["result_info"] = dict(info)

    return EdgeResponse(200, json.dumps(body), {"content-type": "application/json"})


def error(status: int, code: int, message: str) -> EdgeResponse:
    return EdgeResponse(
        status,
        json.dumps(
            {
                "result": None,
                "success": False,
                "errors": [{"code": code, "message": message}],
                "messages": [],
            }
        ),
    )
