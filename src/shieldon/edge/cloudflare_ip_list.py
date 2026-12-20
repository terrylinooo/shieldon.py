"""A Cloudflare account-level IP list, blocked by one WAF custom rule."""

import re
from collections.abc import Sequence
from datetime import UTC
from typing import Final, final

from shieldon import _php
from shieldon.alerts.secret import Secret
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge._url import rawurlencode
from shieldon.edge._wait import Pause, sleep_millis
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_json import EdgeJson, Json
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting

_ID: Final = re.compile(r"[0-9a-f]{32}")
_TOKEN: Final = re.compile(r"[\x21-\x7e]+")
_OPERATION: Final = re.compile(r"[A-Za-z0-9-]{1,64}")


@final
class CloudflareIpList:
    """A Cloudflare account-level IP list, blocked by one WAF custom rule.

    The rule is ``ip.src in $shieldon_bans``, action Block; the list is
    changed through the Lists API:
    https://developers.cloudflare.com/waf/tools/lists/lists-api/endpoints/

    - Read: GET .../rules/lists/{list_id}/items, at most PER_PAGE items a
      page (the documented maximum), following result_info.cursors.after.
    - Add: POST .../items with [{"ip", "comment"}]; remove: DELETE .../items
      with {"items": [{"id"}]}. Both are bulk operations that Cloudflare
      applies asynchronously and that answer with an operation_id, polled
      at GET .../rules/lists/bulk_operations/{operation_id} until
      "completed" or "failed". Cloudflare allows one pending bulk operation
      per account, so each is waited for before the next is sent.

    Cloudflare documents no limit of items per request, only 1,000,000 item
    changes and 30,000 item-changing requests per 12 hours, so the batch
    size is this driver's own choice; keep it large. An IP list takes IPv4
    ranges from /8 to /32 and IPv6 ranges from /12 to /128; ``normalize()``
    refuses wider ones.

    The API token needs the "Account Filter Lists Edit" permission and
    nothing else. It is kept in a Secret, sent only in the Authorization
    header, and redacted from every error.
    """

    API: Final = "https://api.cloudflare.com/client/v4"
    PROVIDER: Final = "Cloudflare"
    # The most items Cloudflare returns in one page (per_page, 1 to 500).
    PER_PAGE: Final = 500
    # Pages read before giving up: more than the 500,000 items an Enterprise
    # account may keep across all its lists.
    MAX_PAGES: Final = 1001

    __slots__ = (
        "_account_id",
        "_batch_size",
        "_http",
        "_list_id",
        "_max_polls",
        "_pause",
        "_poll_millis",
        "_token",
    )

    def __init__(
        self,
        http: EdgeHttp,
        account_id: str,
        list_id: str,
        api_token: str,
        batch_size: int = 1000,
        poll_millis: int = 1000,
        max_polls: int = 120,
        pause: Pause | None = None,
    ) -> None:
        """Raise InvalidEdgeSetting when an id, the token or a number is malformed.

        ``account_id`` and ``list_id`` are 32 hexadecimal characters;
        ``batch_size`` items are added or removed per bulk operation, 1 to
        10,000; ``poll_millis`` is the wait between two polls of a bulk
        operation and ``max_polls`` the polls before it is reported as
        still pending; ``pause`` waits the given milliseconds (``time.sleep``
        by default). The message never quotes the token.
        """
        if _ID.fullmatch(account_id) is None:
            msg = "The Cloudflare account id must be 32 hexadecimal characters."
            raise InvalidEdgeSetting(msg, "cloudflare_account_id")

        if _ID.fullmatch(list_id) is None:
            msg = "The Cloudflare list id must be 32 hexadecimal characters."
            raise InvalidEdgeSetting(msg, "cloudflare_list_id")

        if _TOKEN.fullmatch(api_token) is None:
            msg = "The Cloudflare API token must be printable ASCII without spaces."
            raise InvalidEdgeSetting(msg, "cloudflare_api_token")

        if batch_size < 1 or batch_size > 10_000 or poll_millis < 0 or max_polls < 1:
            msg = (
                "The Cloudflare batch size must be 1 to 10000, the poll interval at least 0"
                " and the polls at least 1."
            )
            raise InvalidEdgeSetting(msg, "cloudflare_batch_size")

        self._http = http
        self._account_id = account_id
        self._list_id = list_id
        self._token = Secret(api_token)
        self._batch_size = batch_size
        self._poll_millis = poll_millis
        self._max_polls = max_polls
        self._pause: Pause = sleep_millis if pause is None else pause

    def provider(self) -> str:
        return self.PROVIDER

    def batch_size(self) -> int:
        return self._batch_size

    def normalize(self, entry: EdgeEntry) -> EdgeEntry | None:
        ip_range = entry.range()

        return entry if ip_range.prefix() >= (8 if ip_range.is_ipv4() else 12) else None

    def read(self) -> EdgeSet:
        entries: list[EdgeEntry] = []
        refs: dict[str, str] = {}
        duplicates: list[str] = []
        cursor: str | None = None
        seen: set[str] = set()

        for _ in range(self.MAX_PAGES):
            query = f"per_page={self.PER_PAGE}" + (
                "" if cursor is None else "&cursor=" + rawurlencode(cursor)
            )
            json = self._call("GET", self._list_path() + "/items?" + query)
            result = EdgeJson.get(json, "result")

            if not isinstance(result, dict | list):
                raise EdgeSyncFailed.unexpected(self.PROVIDER, "the list items are missing")

            for item in EdgeJson.values(result):
                entry, item_id = _item(item)

                # Cloudflare keeps "192.0.2.1" and "::ffff:192.0.2.1" as two
                # items; the first is the entry, the rest are removed.
                if entry.cidr in refs:
                    duplicates.append(item_id)
                    continue

                entries.append(entry)
                refs[entry.cidr] = item_id

            after = EdgeJson.dig(json, "result_info", "cursors", "after")

            if not isinstance(after, str) or after == "":
                return EdgeSet(entries, refs, duplicates=duplicates)

            if after in seen:
                raise EdgeSyncFailed.unexpected(self.PROVIDER, "the same page of the list twice")

            seen.add(after)
            cursor = after

        raise EdgeSyncFailed.unexpected(
            self.PROVIDER, f"more than {self.MAX_PAGES} pages of list items"
        )

    def apply(
        self, current: EdgeSet, add: Sequence[EdgeEntry], remove: Sequence[EdgeEntry]
    ) -> EdgeSet:
        ids: list[dict[str, str]] = [{"id": item_id} for item_id in current.duplicates()]

        for entry in remove:
            ref = current.ref(entry)

            if ref is not None:
                ids.append({"id": ref})

        if ids:
            self._wait(self._call("DELETE", self._list_path() + "/items", {"items": ids}))

        if add:
            items = [{"ip": entry.notation(), "comment": self.comment(entry)} for entry in add]
            self._wait(self._call("POST", self._list_path() + "/items", items))

        return current.with_changes(add, remove)

    @staticmethod
    def comment(entry: EdgeEntry) -> str:
        """What the item says in the dashboard.

        "Shieldon: manual_ban since 2026-12-01T08:00:00Z".
        """
        comment = "Shieldon"

        if entry.reason is not None:
            comment += ": " + entry.reason.value

        if entry.since is not None:
            comment += " since " + entry.since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        return comment

    def _list_path(self) -> str:
        return f"/accounts/{self._account_id}/rules/lists/{self._list_id}"

    def _wait(self, json: Json) -> None:
        """Poll the bulk operation an answer started until it completes.

        Raises EdgeSyncFailed when it failed, is still pending after the last
        poll, or the answer is not understood.
        """
        operation_id = EdgeJson.dig(json, "result", "operation_id")

        if not isinstance(operation_id, str) or _OPERATION.fullmatch(operation_id) is None:
            raise EdgeSyncFailed.unexpected(self.PROVIDER, "no operation id for the change")

        poll = 1

        while True:
            answer = self._call(
                "GET", f"/accounts/{self._account_id}/rules/lists/bulk_operations/{operation_id}"
            )
            status = EdgeJson.dig(answer, "result", "status")

            if status == "completed":
                return

            if status == "failed":
                error = EdgeJson.dig(answer, "result", "error")

                raise EdgeSyncFailed.operation_failed(
                    self.PROVIDER,
                    error if isinstance(error, str) else "",
                    [self._token.reveal()],
                )

            if status not in ("pending", "running"):
                raise EdgeSyncFailed.unexpected(self.PROVIDER, "an unknown state of the change")

            if poll >= self._max_polls:
                raise EdgeSyncFailed.still_pending(
                    self.PROVIDER, _php.intdiv(self._poll_millis * self._max_polls, 1000)
                )

            self._pause(self._poll_millis)
            poll += 1

    def _call(self, method: str, path: str, body: object = None) -> Json:
        """Send one API request and return its JSON answer.

        Raises EdgeSyncFailed when Cloudflare cannot be reached or does not
        answer with success.
        """
        headers = {"Authorization": "Bearer " + self._token.reveal(), "Accept": "application/json"}
        payload = ""

        if body is not None:
            payload = EdgeJson.encode(body)
            headers["Content-Type"] = "application/json"

        response = self._http.send(self.PROVIDER, method, self.API + path, headers, payload)
        json = response.json()

        if (
            not response.is_successful()
            or json is None
            or EdgeJson.get(json, "success") is not True
        ):
            raise EdgeSyncFailed.refused(
                self.PROVIDER, response.status, _errors(json), [self._token.reveal()]
            )

        return json


def _errors(json: Json | None) -> str:
    """Cloudflare's explanation: "10000 Authentication error; ..."."""
    errors: list[str] = []
    for error in EdgeJson.values(EdgeJson.get(json, "errors")):
        message = EdgeJson.get(error, "message")

        if isinstance(message, str):
            code = EdgeJson.get(error, "code")
            prefix = f"{code} " if isinstance(code, int) and not isinstance(code, bool) else ""
            errors.append(prefix + message)

    return "; ".join(errors)


def _item(item: object) -> tuple[EdgeEntry, str]:
    """The entry and Cloudflare's id of a list item; EdgeSyncFailed when it is not an IP item."""
    item_id = EdgeJson.get(item, "id")
    ip = EdgeJson.get(item, "ip")

    if not isinstance(item_id, str) or not isinstance(ip, str):
        raise EdgeSyncFailed.unexpected(
            CloudflareIpList.PROVIDER,
            "an item without an IP address; the list must be an IP list of its own",
        )

    try:
        return EdgeEntry(ip), item_id
    except ValueError:
        raise EdgeSyncFailed.unexpected(
            CloudflareIpList.PROVIDER, "an item whose IP address cannot be read"
        ) from None
