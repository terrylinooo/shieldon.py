"""Google Cloud Armor: two Network Security address groups, one per address version."""

import re
from collections.abc import Sequence
from typing import Final, final

from shieldon import _php
from shieldon.clock.system_clock import SystemClock
from shieldon.contracts.clock import Clock
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge._wait import Pause, sleep_millis
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_json import EdgeJson, Json
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.google_service_account import GoogleServiceAccount
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.ip_family import IpFamily

_PROJECT: Final = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
_LOCATION: Final = re.compile(r"[a-z0-9-]{1,63}")
_GROUP: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,62}")
_OPERATION: Final = re.compile(
    r"projects/[a-z0-9-]+/locations/[a-z0-9-]+/operations/[A-Za-z0-9._-]{1,128}"
)


@final
class GoogleAddressGroups:
    """Google Cloud Armor: two Network Security address groups, one per address version.

    One IPv4, one IPv6 (a group holds one version, fixed when it is
    created), each used by one deny rule of a global backend security
    policy, ``evaluateAddressGroup('shieldon-bans-v4', origin.ip)``. A
    security policy rule holds only ten ranges itself, so the bans go to the
    groups, through the Network Security API:

    - Read: GET .../addressGroups/{group}, whose items are the addresses.
    - Change: POST .../addressGroups/{group}:removeItems and :addItems with
      {"items": [...]}; each answers with a long-running operation, polled
      at GET /v1/{operation name} until it is done, before the next.

    Limits: a group holds up to its capacity, set at creation, at most
    150,000 IPv4 or 50,000 IPv6 ranges; one call changes at most 50,000
    IPv4 or 20,000 IPv6 ranges, so the batch size is at most 20,000.
    Address groups need Cloud Armor Enterprise.

    Signs in as a service account (GoogleServiceAccount) with the
    cloud-platform scope; the account needs networksecurity.addressGroups.get,
    networksecurity.addressGroups.update and networksecurity.operations.get.
    """

    PROVIDER: Final = "Google Cloud Armor"
    API: Final = "https://networksecurity.googleapis.com/v1/"
    # The most ranges one addItems or removeItems call changes: the IPv6
    # limit, the lower of the two.
    MAX_BATCH: Final = 20_000

    __slots__ = (
        "_account",
        "_batch_size",
        "_clock",
        "_groups",
        "_http",
        "_location",
        "_max_polls",
        "_pause",
        "_poll_millis",
        "project_id",
    )

    def __init__(
        self,
        http: EdgeHttp,
        account: GoogleServiceAccount,
        ipv4_group: str | None = None,
        ipv6_group: str | None = None,
        project_id: str | None = None,
        location: str = "global",
        clock: Clock | None = None,
        batch_size: int = 1000,
        poll_millis: int = 1000,
        max_polls: int = 120,
        pause: Pause | None = None,
    ) -> None:
        """Give one group or both; bans of a version without a group are left out as unsupported.

        ``project_id`` is the groups' project (the key's project_id by
        default); ``location`` the groups' location ("global" for Cloud
        Armor); ``batch_size`` entries are added or removed per call, 1 to
        20,000; ``poll_millis`` is the wait between two polls of an
        operation and ``max_polls`` the polls before it is reported as
        still running; ``pause`` waits the given milliseconds
        (``time.sleep`` by default). Raises InvalidEdgeSetting when the
        project, the location, a group or a number is malformed.
        """
        project_id = account.project_id if project_id is None else project_id

        if project_id is None or _PROJECT.fullmatch(project_id) is None:
            msg = (
                "The Google Cloud project id must be 6 to 30 lower-case letters, digits and"
                " hyphens."
            )
            raise InvalidEdgeSetting(msg, "google_project_id")

        if _LOCATION.fullmatch(location) is None:
            msg = 'The Google Cloud location must look like "global".'
            raise InvalidEdgeSetting(msg, "google_location")

        groups: dict[str, str] = {}

        for family, group in ((IpFamily.V4.value, ipv4_group), (IpFamily.V6.value, ipv6_group)):
            if group is None:
                continue

            if _GROUP.fullmatch(group) is None:
                msg = (
                    f"The Google Cloud {family} address group must be a name of 1 to 63"
                    " letters, digits, hyphens and underscores."
                )
                raise InvalidEdgeSetting(msg, f"google_{family}_group")

            groups[family] = group

        if not groups:
            msg = "Google Cloud Armor needs an IPv4 or an IPv6 address group, or both."
            raise InvalidEdgeSetting(msg, "google_ipv4_group")

        if batch_size < 1 or batch_size > self.MAX_BATCH or poll_millis < 0 or max_polls < 1:
            msg = (
                "The Google Cloud Armor batch size must be 1 to 20000, the poll interval at"
                " least 0 and the polls at least 1."
            )
            raise InvalidEdgeSetting(msg, "google_batch_size")

        self._http = http
        self._account = account
        self.project_id = project_id
        self._location = location
        self._groups = groups
        self._clock: Clock = SystemClock() if clock is None else clock
        self._batch_size = batch_size
        self._poll_millis = poll_millis
        self._max_polls = max_polls
        self._pause: Pause = sleep_millis if pause is None else pause

    def provider(self) -> str:
        return self.PROVIDER

    def batch_size(self) -> int:
        return self._batch_size

    def normalize(self, entry: EdgeEntry) -> EdgeEntry | None:
        return entry if entry.family.value in self._groups else None

    def read(self) -> EdgeSet:
        entries: list[EdgeEntry] = []
        refs: dict[str, str] = {}
        duplicates: list[str] = []

        for family, group in self._groups.items():
            json = self._call("GET", self._group_path(group))
            group_type = EdgeJson.get(json, "type")
            listed = EdgeJson.get(json, "items")
            items = EdgeJson.strings([] if listed is None else listed)

            if not isinstance(group_type, str) or _php.lower(group_type) != family:
                raise EdgeSyncFailed.unexpected(
                    self.PROVIDER,
                    f'the {family} address group "{group}" is not of type {_php.upper(family)};'
                    " give each address version its own group",
                )

            if items is None:
                raise EdgeSyncFailed.unexpected(
                    self.PROVIDER, "the address group items are not a list"
                )

            for item in items:
                try:
                    entry = EdgeEntry(item)
                except ValueError:
                    raise EdgeSyncFailed.unexpected(
                        self.PROVIDER, "an item that cannot be read"
                    ) from None

                # An IPv4-mapped item ("::ffff:192.0.2.1") in the IPv6 group
                # reads as IPv4; it is not the IPv4 ban, so it is removed
                # from this group like a repeat.
                if entry.family.value != family or entry.cidr in refs:
                    duplicates.append(f"{family} {item}")
                    continue

                entries.append(entry)
                refs[entry.cidr] = item

        return EdgeSet(entries, refs, duplicates=duplicates)

    def apply(
        self, current: EdgeSet, add: Sequence[EdgeEntry], remove: Sequence[EdgeEntry]
    ) -> EdgeSet:
        for family, group in self._groups.items():
            removing: list[str] = []

            for item_id in current.duplicates():
                of, _, item = item_id.partition(" ")

                if of == family:
                    removing.append(item)

            for entry in remove:
                if entry.family.value == family:
                    ref = current.ref(entry)
                    removing.append(entry.notation() if ref is None else ref)

            adding = [entry.notation() for entry in add if entry.family.value == family]

            if removing:
                self._wait(
                    self._call(
                        "POST", self._group_path(group) + ":removeItems", {"items": removing}
                    )
                )

            if adding:
                self._wait(
                    self._call("POST", self._group_path(group) + ":addItems", {"items": adding})
                )

        return current.with_changes(add, remove)

    def _group_path(self, group: str) -> str:
        return f"projects/{self.project_id}/locations/{self._location}/addressGroups/{group}"

    def _wait(self, operation: Json) -> None:
        """Poll the operation an answer started until it is done.

        Raises EdgeSyncFailed when it failed, is still running after the
        last poll, or the answer is not understood.
        """
        name = EdgeJson.get(operation, "name")

        if not isinstance(name, str) or _OPERATION.fullmatch(name) is None:
            raise EdgeSyncFailed.unexpected(self.PROVIDER, "no operation name for the change")

        poll = 0

        while True:
            if EdgeJson.get(operation, "done") is True:
                error = EdgeJson.get(operation, "error")

                if isinstance(error, dict | list):
                    message = EdgeJson.get(error, "message")

                    raise EdgeSyncFailed.operation_failed(
                        self.PROVIDER, message if isinstance(message, str) else ""
                    )

                return

            if poll >= self._max_polls:
                raise EdgeSyncFailed.still_pending(
                    self.PROVIDER, _php.intdiv(self._poll_millis * self._max_polls, 1000)
                )

            self._pause(self._poll_millis)
            operation = self._call("GET", name)
            poll += 1

    def _call(self, method: str, path: str, body: object = None) -> Json:
        """Send one API request and return its JSON answer.

        Raises EdgeSyncFailed when Google cannot be reached, refuses the
        sign-in or the request.
        """
        token = self._account.access_token(self._http, self._clock)
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        payload = ""

        if body is not None:
            payload = EdgeJson.encode(body)
            headers["Content-Type"] = "application/json"

        response = self._http.send(self.PROVIDER, method, self.API + path, headers, payload)
        json = response.json()

        if not response.is_successful() or json is None:
            status = EdgeJson.dig(json, "error", "status")
            message = EdgeJson.dig(json, "error", "message")
            detail = _php.trim(
                (status if isinstance(status, str) else "")
                + (": " + message if isinstance(message, str) else ""),
                ": ",
            )

            raise EdgeSyncFailed.refused(self.PROVIDER, response.status, detail, [token])

        return json
