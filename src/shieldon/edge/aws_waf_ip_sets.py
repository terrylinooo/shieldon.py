"""Two AWS WAF IP sets, one per address version, each referenced by a Block rule."""

import re
from collections.abc import Mapping, Sequence
from typing import Final, final

from shieldon import _php
from shieldon.alerts.secret import Secret
from shieldon.clock.system_clock import SystemClock
from shieldon.contracts.clock import Clock
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge._wait import Pause, sleep_millis
from shieldon.edge.aws_sig_v4 import AwsSigV4
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_json import EdgeJson
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.aws_waf_scope import AwsWafScope
from shieldon.enums.ip_family import IpFamily

_ISOLATED: Final = re.compile(r"-iso[a-z]?-")
_SET_NAME: Final = re.compile(r"[A-Za-z0-9_-]{1,128}")
_SET_ID: Final = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
_NOT_ALNUM: Final = re.compile(r"[^A-Za-z0-9]")


@final
class AwsWafIpSets:
    """Two AWS WAF IP sets, one per address version (an IP set holds one).

    Each is referenced by a Block rule of the web ACL, through the WAFV2 API
    (https://docs.aws.amazon.com/waf/latest/APIReference/):

    - Read: GetIPSet, which returns the addresses and a LockToken.
    - Change: UpdateIPSet, which replaces the whole address list and the
      description, and needs the LockToken of the last read; a stale token
      is refused with WAFOptimisticLockException. ``apply()`` therefore
      reads the set again, applies the batch to what it holds now (so a
      hand edit made meanwhile is kept, for the next run to judge), keeps
      its description, and sends the update with the fresh token; it reads
      and tries again on WAFOptimisticLockException, and waits and tries
      again on ThrottlingException, up to MAX_ATTEMPTS.

    Fixed quotas: 10,000 addresses in CIDR notation per IP set; one call to
    an Update action and five to a Get action per second per account and
    Region. Every address is sent in CIDR notation ("192.0.2.44/32"); every
    range but /0 is accepted.

    Requests are JSON 1.1 to https://wafv2.{region}.amazonaws.com/ (the
    commercial and GovCloud Regions; China and isolated Regions are
    refused) with X-Amz-Target "AWSWAF_20190729.{action}", signed with
    Signature Version 4 for the service "wafv2" (AwsSigV4). The IAM identity
    needs wafv2:GetIPSet and wafv2:UpdateIPSet on the two IP sets only. The
    secret key and the session token are kept in Secrets and redacted from
    every error.
    """

    PROVIDER: Final = "AWS WAF"
    TARGET_PREFIX: Final = "AWSWAF_20190729"
    # Addresses an IP set holds at most.
    MAX_ADDRESSES: Final = 10_000
    # Tries of one update, the first included.
    MAX_ATTEMPTS: Final = 3

    __slots__ = (
        "_batch_size",
        "_clock",
        "_http",
        "_pause",
        "_region",
        "_retry_millis",
        "_scope",
        "_secret_access_key",
        "_session_token",
        "_sets",
        "_signer",
    )

    def __init__(
        self,
        http: EdgeHttp,
        access_key_id: str,
        secret_access_key: str,
        region: str,
        scope: AwsWafScope = AwsWafScope.REGIONAL,
        ipv4_set_name: str | None = None,
        ipv4_set_id: str | None = None,
        ipv6_set_name: str | None = None,
        ipv6_set_id: str | None = None,
        session_token: str | None = None,
        clock: Clock | None = None,
        batch_size: int = MAX_ADDRESSES,
        retry_millis: int = 1000,
        pause: Pause | None = None,
    ) -> None:
        """Give one IP set or both; bans of a version without a set are left out as unsupported.

        ``region`` is the web ACL's Region (us-east-1 for CloudFront);
        ``batch_size`` entries are added or removed per update, 1 to 10,000;
        ``retry_millis`` is the wait before a throttled update is tried
        again, times the attempt; ``pause`` waits the given milliseconds
        (``time.sleep`` by default). Raises InvalidEdgeSetting when a
        credential, the region, a set's name or id, or a number is
        malformed; the message never quotes a secret.
        """
        self._signer = AwsSigV4(access_key_id, secret_access_key, region, "wafv2", session_token)

        # The endpoint is wafv2.{region}.amazonaws.com, which serves the
        # commercial and GovCloud Regions; China (amazonaws.com.cn) and the
        # isolated Regions use other domains.
        if region.startswith("cn-") or _ISOLATED.search(region) is not None:
            msg = (
                "AWS WAF is reached in the commercial and GovCloud Regions only;"
                " China and isolated Regions are not supported."
            )
            raise InvalidEdgeSetting(msg, "aws_region")

        if scope is AwsWafScope.CLOUD_FRONT and region != "us-east-1":
            msg = "AWS WAF IP sets for CloudFront are reached in the Region us-east-1."
            raise InvalidEdgeSetting(msg, "aws_region")

        sets: dict[str, dict[str, str]] = {}
        given = {
            IpFamily.V4.value: (ipv4_set_name, ipv4_set_id),
            IpFamily.V6.value: (ipv6_set_name, ipv6_set_id),
        }

        for family, (name, set_id) in given.items():
            if name is None and set_id is None:
                continue

            if name is None or _SET_NAME.fullmatch(name) is None:
                msg = (
                    f"The AWS WAF {family} IP set name must be 1 to 128 letters, digits,"
                    " hyphens and underscores."
                )
                raise InvalidEdgeSetting(msg, f"aws_{family}_set_name")

            if set_id is None or _SET_ID.fullmatch(set_id) is None:
                msg = f"The AWS WAF {family} IP set id must be a lower-case UUID."
                raise InvalidEdgeSetting(msg, f"aws_{family}_set_id")

            sets[family] = {"Name": name, "Id": set_id}

        if not sets:
            msg = "AWS WAF needs an IPv4 or an IPv6 IP set, or both."
            raise InvalidEdgeSetting(msg, "aws_ipv4_set_name")

        if batch_size < 1 or batch_size > self.MAX_ADDRESSES or retry_millis < 0:
            msg = "The AWS WAF batch size must be 1 to 10000 and the retry wait at least 0."
            raise InvalidEdgeSetting(msg, "aws_batch_size")

        self._http = http
        self._region = region
        self._scope = scope
        self._sets = sets
        self._secret_access_key = Secret(secret_access_key)
        self._session_token = None if session_token is None else Secret(session_token)
        self._clock: Clock = SystemClock() if clock is None else clock
        self._batch_size = batch_size
        self._retry_millis = retry_millis
        self._pause: Pause = sleep_millis if pause is None else pause

    def provider(self) -> str:
        return self.PROVIDER

    def batch_size(self) -> int:
        return self._batch_size

    def normalize(self, entry: EdgeEntry) -> EdgeEntry | None:
        return entry if entry.family.value in self._sets and entry.range().prefix() > 0 else None

    def read(self) -> EdgeSet:
        entries: list[EdgeEntry] = []
        versions: dict[str, str] = {}
        duplicates: list[str] = []

        for family, ip_set in self._sets.items():
            held, token, _, repeated = self._get(family, ip_set)
            entries.extend(held.values())
            versions[family] = token
            duplicates.extend(f"{family} {address}" for address in repeated)

        return EdgeSet(entries, versions=versions, duplicates=duplicates)

    def apply(
        self, current: EdgeSet, add: Sequence[EdgeEntry], remove: Sequence[EdgeEntry]
    ) -> EdgeSet:
        touched = {entry.family.value for entry in [*add, *remove]}
        touched.update(item_id.split(" ", 1)[0] for item_id in current.duplicates())
        versions: dict[str, str] = {}

        for family, ip_set in self._sets.items():
            if family in touched:
                versions[family] = self._update(family, ip_set, add, remove)

        return current.with_changes(add, remove, versions)

    def _update(
        self,
        family: str,
        ip_set: Mapping[str, str],
        add: Sequence[EdgeEntry],
        remove: Sequence[EdgeEntry],
    ) -> str:
        """Apply the entries of ``family`` to what its set holds now; return its new lock token.

        Raises EdgeSyncFailed.
        """
        attempt = 1

        while True:
            held, token, description, _ = self._get(family, ip_set)

            for entry in remove:
                held.pop(entry.cidr, None)

            for entry in add:
                if entry.family.value == family:
                    held[entry.cidr] = entry

            if len(held) > self.MAX_ADDRESSES:
                raise EdgeSyncFailed.too_many(
                    self.PROVIDER, len(held), self.MAX_ADDRESSES, "lower max_entries."
                )

            body: dict[str, object] = {
                **ip_set,
                "Scope": self._scope.value,
                "Addresses": list(held),
                "LockToken": token,
            }

            if description is not None:
                body["Description"] = description

            response = self._send("UpdateIPSet", body)

            if response.is_successful():
                following = EdgeJson.get(response.json(), "NextLockToken")

                if not isinstance(following, str) or following == "":
                    raise EdgeSyncFailed.unexpected(self.PROVIDER, "no lock token after the update")

                return following

            error_type = _error_type(response)

            if attempt < self.MAX_ATTEMPTS and error_type == "WAFOptimisticLockException":
                attempt += 1
                continue

            if attempt < self.MAX_ATTEMPTS and error_type == "ThrottlingException":
                self._pause(self._retry_millis * attempt)
                attempt += 1
                continue

            raise self._refused(response)

    def _get(
        self, family: str, ip_set: Mapping[str, str]
    ) -> tuple[dict[str, EdgeEntry], str, str | None, list[str]]:
        """What the set of ``family`` holds.

        Its entries keyed by CIDR, its lock token, its description, and the
        addresses that repeat an entry or are not of ``family``. Raises
        EdgeSyncFailed.
        """
        response = self._send("GetIPSet", {**ip_set, "Scope": self._scope.value})
        json = response.json()

        if not response.is_successful() or json is None:
            raise self._refused(response)

        token = EdgeJson.get(json, "LockToken")
        version = EdgeJson.dig(json, "IPSet", "IPAddressVersion")
        listed = EdgeJson.dig(json, "IPSet", "Addresses")
        addresses = EdgeJson.strings([] if listed is None else listed)
        description = EdgeJson.dig(json, "IPSet", "Description")
        expected = "IPV4" if family == IpFamily.V4.value else "IPV6"

        if not isinstance(token, str) or token == "" or addresses is None:
            raise EdgeSyncFailed.unexpected(
                self.PROVIDER, "an IP set without addresses or lock token"
            )

        if version != expected:
            raise EdgeSyncFailed.unexpected(
                self.PROVIDER,
                f"the {family} IP set is not an {expected} set;"
                " give each address version its own set",
            )

        held: dict[str, EdgeEntry] = {}
        repeated: list[str] = []

        for address in addresses:
            try:
                entry = EdgeEntry(address)
            except ValueError:
                raise EdgeSyncFailed.unexpected(
                    self.PROVIDER, "an address that cannot be read"
                ) from None

            # An IPv4-mapped item ("::ffff:192.0.2.1/128") in the IPv6 set
            # reads as IPv4; it is not the IPv4 ban, so it goes like a
            # repeat, left out of the next update.
            if entry.family.value != family or entry.cidr in held:
                repeated.append(address)
                continue

            held[entry.cidr] = entry

        kept = description if isinstance(description, str) and description != "" else None

        return held, token, kept, repeated

    def _send(self, action: str, body: Mapping[str, object]) -> EdgeResponse:
        """Send one signed WAFV2 action; EdgeSyncFailed when AWS cannot be reached."""
        url = f"https://wafv2.{self._region}.amazonaws.com/"
        payload = EdgeJson.encode(body)
        headers = self._signer.sign(
            "POST",
            url,
            {
                "Content-Type": "application/x-amz-json-1.1",
                "X-Amz-Target": f"{self.TARGET_PREFIX}.{action}",
            },
            payload,
            self._clock.now(),
        )

        return self._http.send(self.PROVIDER, "POST", url, headers, payload)

    def _refused(self, response: EdgeResponse) -> EdgeSyncFailed:
        """The error AWS answered with, its secrets redacted: "WAFNonexistentItemException: ..."."""
        json = response.json()
        message = EdgeJson.get(json, "message")

        if message is None:
            message = EdgeJson.get(json, "Message")

        error_type = _error_type(response)
        detail = _php.trim(
            error_type + (": " + message if isinstance(message, str) and message != "" else ""),
            ": ",
        )
        secrets = [self._secret_access_key.reveal()]

        if self._session_token is not None:
            secrets.append(self._session_token.reveal())

        return EdgeSyncFailed.refused(self.PROVIDER, response.status, detail, secrets)


def _error_type(response: EdgeResponse) -> str:
    """The error's short name ("WAFOptimisticLockException").

    From the body's __type or the X-Amzn-ErrorType header, without the
    namespace before "#" or the details after ":".
    """
    error_type = EdgeJson.get(response.json(), "__type")

    if error_type is None:
        error_type = response.header("x-amzn-errortype")

    if error_type is None:
        error_type = ""

    if not isinstance(error_type, str):
        return ""

    error_type = error_type.rsplit("#", 1)[-1]

    return _NOT_ALNUM.sub("", error_type.split(":", 1)[0])
