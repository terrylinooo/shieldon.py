"""Entra ID's token endpoint and one Azure WAF policy behind Azure Resource Manager."""

import copy
import json
from collections.abc import Callable, Mapping
from typing import Any, Final, final
from urllib.parse import parse_qs

from tests.fakes.scripted_edge_http import SentRequest

from shieldon.edge.edge_response import EdgeResponse

TENANT: Final = "72f988bf-86f1-41af-91ab-2d7cd011db47"
CLIENT: Final = "00001111-aaaa-2222-bbbb-3333cccc4444"
SECRET: Final = "A1bC2dE3fH4iJ5kL6mN7oP8qR9sT0u~secret"  # noqa: S105 - a test secret
SUBSCRIPTION: Final = "00000000-1111-2222-3333-444444444444"
TOKEN: Final = "eyJ0eXAiOiJKV1QiLCJhbGciOiJSUzI1NiJ9.arm-token"  # noqa: S105 - a test token


@final
class FakeAzure:
    """Entra ID's token endpoint for client credentials and one Azure WAF policy, in memory.

    Shaped as the references show them
    (https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-client-creds-grant-flow,
    https://learn.microsoft.com/en-us/rest/api/frontdoorservice/webapplicationfirewall/policies/create-or-update,
    https://learn.microsoft.com/en-us/rest/api/application-gateway/web-application-firewall-policies/create-or-update).

    A PUT whose If-Match is not the policy's etag is refused with 412. On
    Front Door with ``accepted``, a PUT answers 202 and the policy reads as
    "Updating" ``updating_reads`` times. ``before_put`` stands for another
    client's change.
    """

    def __init__(self, front_door: bool = True) -> None:
        self.front_door = front_door
        self.policy: dict[str, Any] = _front_door_policy() if front_door else _gateway_policy()
        self.policy["etag"] = 'W/"1"'
        self.etags = 1
        self.requests: list[SentRequest] = []
        self.accepted = False
        self.updating_reads = 0
        self.before_put: Callable[[FakeAzure], object] | None = None
        self.sign_ins = 0

    def path(self) -> str:
        kind = (
            "FrontDoorWebApplicationFirewallPolicies/ShieldonPolicy"
            if self.front_door
            else "ApplicationGatewayWebApplicationFirewallPolicies/shieldon-policy"
        )

        return (
            f"/subscriptions/{SUBSCRIPTION}/resourceGroups/rg-web/providers/Microsoft.Network/"
            + kind
        )

    def rules(self) -> list[dict[str, Any]]:
        """The custom rules as Azure holds them."""
        custom = self.policy["properties"]["customRules"]
        rules = custom["rules"] if self.front_door else custom

        return copy.deepcopy(rules)  # type: ignore[no-any-return]

    def ours(self) -> dict[str, tuple[int, list[str]]]:
        """Shieldon's rules: name => (priority, values)."""
        values = "matchValue" if self.front_door else "matchValues"

        return {
            rule["name"]: (rule["priority"], rule["matchConditions"][0][values])
            for rule in self.rules()
            if rule["name"].startswith("ShieldonBans")
        }

    def set_rules(self, rules: list[dict[str, Any]]) -> None:
        rules = copy.deepcopy(rules)

        if self.front_door:
            self.policy["properties"]["customRules"]["rules"] = rules
        else:
            self.policy["properties"]["customRules"] = rules

        self.etags += 1
        self.policy["etag"] = f'W/"{self.etags}"'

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

        if url.startswith("https://login.microsoftonline.com/"):
            return self._token(url, body)

        if headers.get("Authorization", "") != "Bearer " + TOKEN:
            return error(401, "InvalidAuthenticationToken", "The access token is invalid.")

        version = "2024-02-01" if self.front_door else "2024-05-01"

        if url != f"https://management.azure.com{self.path()}?api-version={version}":
            return error(404, "ResourceNotFound", "The Resource was not found.")

        if method == "GET":
            return self._get()
        if method == "PUT":
            return self._put(headers, body)

        return error(405, "MethodNotAllowed", "")

    def _token(self, url: str, body: str) -> EdgeResponse:
        form = {key: values[0] for key, values in parse_qs(body).items()}
        expected = {
            "client_id": CLIENT,
            "client_secret": SECRET,
            "scope": "https://management.azure.com/.default",
            "grant_type": "client_credentials",
        }

        if url != f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/token" or list(
            form.items()
        ) != list(expected.items()):
            return EdgeResponse(
                401,
                json.dumps(
                    {
                        "error": "invalid_client",
                        "error_description": (
                            "AADSTS7000215: Invalid client secret provided.\r\nTrace ID: 0000aaaa"
                        ),
                        "error_codes": [7000215],
                    }
                ),
            )

        self.sign_ins += 1

        return EdgeResponse(
            200, f'{{"token_type": "Bearer", "expires_in": 3599, "access_token": "{TOKEN}"}}'
        )

    def _get(self) -> EdgeResponse:
        policy = copy.deepcopy(self.policy)

        if self.updating_reads > 0:
            self.updating_reads -= 1
            policy["properties"]["provisioningState"] = "Updating"

        return EdgeResponse(200, json.dumps(policy), {"etag": str(self.policy["etag"])})

    def _put(self, headers: dict[str, str], body: str) -> EdgeResponse:
        if self.before_put is not None:
            self.before_put(self)

        if "If-Match" in headers and headers["If-Match"] != self.policy["etag"]:
            return error(
                412,
                "PreconditionFailed",
                "The condition specified using HTTP conditional header(s) is not met.",
            )

        policy = json.loads(body)
        self.etags += 1
        policy["etag"] = f'W/"{self.etags}"'
        policy["properties"]["provisioningState"] = "Succeeded"
        self.policy = policy

        if self.accepted:
            self.updating_reads = max(1, self.updating_reads)

            return EdgeResponse(
                202, json.dumps(policy), {"location": "https://management.azure.com/operations/1"}
            )

        return EdgeResponse(200, json.dumps(policy))


def error(status: int, code: str, message: str) -> EdgeResponse:
    return EdgeResponse(status, json.dumps({"error": {"code": code, "message": message}}))


def _front_door_policy() -> dict[str, Any]:
    return {
        "name": "ShieldonPolicy",
        "id": f"/subscriptions/{SUBSCRIPTION}/resourceGroups/rg-web/providers/Microsoft.Network"
        "/FrontDoorWebApplicationFirewallPolicies/ShieldonPolicy",
        "type": "Microsoft.Network/frontdoorwebapplicationfirewallpolicies",
        "location": "Global",
        "tags": {},
        "sku": {"name": "Premium_AzureFrontDoor"},
        "properties": {
            "policySettings": {
                "enabledState": "Enabled",
                "mode": "Prevention",
                "requestBodyCheck": "Enabled",
            },
            "customRules": {
                "rules": [
                    {
                        "name": "AllowOffice",
                        "priority": 1,
                        "enabledState": "Enabled",
                        "ruleType": "MatchRule",
                        "matchConditions": [
                            {
                                "matchVariable": "SocketAddr",
                                "selector": None,
                                "operator": "IPMatch",
                                "negateCondition": False,
                                "matchValue": ["198.51.100.0/24"],
                                "transforms": [],
                            }
                        ],
                        "action": "Allow",
                    }
                ]
            },
            "managedRules": {
                "managedRuleSets": [
                    {
                        "ruleSetType": "Microsoft_DefaultRuleSet",
                        "ruleSetVersion": "2.1",
                        "ruleSetAction": "Block",
                        "exclusions": [],
                        "ruleGroupOverrides": [],
                    }
                ]
            },
            "frontendEndpointLinks": [],
            "securityPolicyLinks": [],
            "resourceState": "Enabled",
            "provisioningState": "Succeeded",
        },
    }


def _gateway_policy() -> dict[str, Any]:
    return {
        "name": "shieldon-policy",
        "id": f"/subscriptions/{SUBSCRIPTION}/resourceGroups/rg-web/providers/Microsoft.Network"
        "/ApplicationGatewayWebApplicationFirewallPolicies/shieldon-policy",
        "type": "Microsoft.Network/applicationgatewaywebapplicationfirewallpolicies",
        "location": "westus",
        "properties": {
            "customRules": [
                {
                    "name": "Rule1",
                    "priority": 1,
                    "ruleType": "MatchRule",
                    "action": "Allow",
                    "state": "Enabled",
                    "matchConditions": [
                        {
                            "matchVariables": [{"variableName": "RemoteAddr", "selector": None}],
                            "operator": "IPMatch",
                            "negationConditon": False,
                            "matchValues": ["198.51.100.0/24"],
                            "transforms": [],
                        }
                    ],
                }
            ],
            "policySettings": {
                "state": "Enabled",
                "mode": "Prevention",
                "requestBodyCheck": True,
                "maxRequestBodySizeInKb": 128,
                "fileUploadLimitInMb": 100,
            },
            "managedRules": {
                "managedRuleSets": [{"ruleSetType": "OWASP", "ruleSetVersion": "3.2"}],
                "exclusions": [],
            },
            "provisioningState": "Succeeded",
            "resourceState": "Enabled",
        },
    }
