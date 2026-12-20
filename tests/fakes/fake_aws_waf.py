"""The GetIPSet and UpdateIPSet actions of AWS WAF (WAFV2), kept in memory."""

import json
from collections.abc import Callable, Mapping
from typing import Final, final

from tests.fakes.scripted_edge_http import SentRequest

from shieldon.edge.edge_response import EdgeResponse

KEY: Final = "AKIAIOSFODNN7EXAMPLE"
SECRET: Final = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"  # noqa: S105 - a test secret
V4_ID: Final = "a1b2c3d4-5678-90ab-cdef-000000000004"
V6_ID: Final = "a1b2c3d4-5678-90ab-cdef-000000000006"


@final
class FakeAwsWaf:
    """The GetIPSet and UpdateIPSet actions of AWS WAF (WAFV2), kept in memory.

    Requests and answers are shaped as the API reference documents them
    (https://docs.aws.amazon.com/waf/latest/APIReference/API_GetIPSet.html,
    .../API_UpdateIPSet.html): JSON 1.1 bodies, the action in X-Amz-Target,
    errors as {"__type", "message"} with HTTP 400.

    UpdateIPSet checks the lock token and, as AWS does, replaces the
    description too, clearing it when none is sent. ``before_update`` runs
    before each update is judged, to stand for another client's change;
    ``throttle`` answers that many updates with ThrottlingException.
    """

    def __init__(self, scope: str = "REGIONAL", region: str = "us-east-1") -> None:
        self.scope = scope
        self.region = region
        self.requests: list[SentRequest] = []
        self.before_update: Callable[[FakeAwsWaf], object] | None = None
        self.throttle = 0
        self._tokens = 0
        # Keyed by id.
        self.sets: dict[str, dict[str, object]] = {
            V4_ID: {
                "Name": "shieldon-v4",
                "Id": V4_ID,
                "IPAddressVersion": "IPV4",
                "Addresses": [],
                "Description": "Shieldon bans",
                "LockToken": self.token(),
            },
            V6_ID: {
                "Name": "shieldon-v6",
                "Id": V6_ID,
                "IPAddressVersion": "IPV6",
                "Addresses": [],
                "LockToken": self.token(),
            },
        }

    def addresses(self, set_id: str) -> list[str]:
        addresses = self.sets[set_id]["Addresses"]
        assert isinstance(addresses, list)
        return [str(address) for address in addresses]

    def actions(self) -> list[str]:
        """The X-Amz-Target of every request."""
        return [r.headers.get("X-Amz-Target", "") for r in self.requests]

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

        if (
            method != "POST"
            or url != f"https://wafv2.{self.region}.amazonaws.com/"
            or headers.get("Content-Type", "") != "application/x-amz-json-1.1"
        ):
            return error(404, "UnknownOperationException", "")

        credential = (
            f"AWS4-HMAC-SHA256 Credential={KEY}/{headers.get('X-Amz-Date', '')[:8]}"
            f"/{self.region}/wafv2/aws4_request, "
        )

        if not headers.get("Authorization", "").startswith(credential):
            return error(
                400,
                "IncompleteSignatureException",
                "The request signature does not conform to AWS standards.",
            )

        given = json.loads(body)
        ip_set = self.sets.get(str(given.get("Id", "")))

        if (
            ip_set is None
            or given.get("Name") != ip_set["Name"]
            or given.get("Scope") != self.scope
        ):
            return error(
                400,
                "WAFNonexistentItemException",
                "AWS WAF couldn\u2019t perform the operation because your resource"
                " doesn\u2019t exist.",
            )

        target = headers.get("X-Amz-Target", "")

        if target == "AWSWAF_20190729.GetIPSet":
            return self._get(ip_set)
        if target == "AWSWAF_20190729.UpdateIPSet":
            return self._update(str(ip_set["Id"]), given)

        return error(400, "UnknownOperationException", "")

    def _get(self, ip_set: dict[str, object]) -> EdgeResponse:
        shown = {key: value for key, value in ip_set.items() if key != "LockToken"}
        shown["ARN"] = (
            f"arn:aws:wafv2:{self.region}:123456789012:regional/ipset/{ip_set['Name']}/{ip_set['Id']}"
        )

        return EdgeResponse(
            200,
            json.dumps({"IPSet": shown, "LockToken": ip_set["LockToken"]}),
            {"content-type": "application/x-amz-json-1.1"},
        )

    def _update(self, set_id: str, given: dict[str, object]) -> EdgeResponse:
        if self.before_update is not None:
            self.before_update(self)

        if self.throttle > 0:
            self.throttle -= 1
            return error(400, "ThrottlingException", "Rate exceeded")

        if given.get("LockToken") != self.sets[set_id]["LockToken"]:
            return error(
                400,
                "WAFOptimisticLockException",
                "AWS WAF couldn\u2019t save your changes because someone changed the resource after"
                " you started to edit it. Reapply your changes.",
            )

        self.sets[set_id]["Addresses"] = given["Addresses"]
        self.sets[set_id].pop("Description", None)

        if "Description" in given:
            self.sets[set_id]["Description"] = given["Description"]

        self.sets[set_id]["LockToken"] = self.token()

        return EdgeResponse(200, json.dumps({"NextLockToken": self.sets[set_id]["LockToken"]}))

    def token(self) -> str:
        self._tokens += 1
        n = self._tokens

        return f"{n:08x}-0000-4000-8000-{n:012x}"


def error(status: int, error_type: str, message: str) -> EdgeResponse:
    return EdgeResponse(
        status,
        json.dumps({"__type": "com.amazonaws.wafv2#" + error_type, "message": message}),
        {"x-amzn-errortype": error_type + ":http://internal.amazon.com/coral/com.amazonaws.wafv2/"},
    )
