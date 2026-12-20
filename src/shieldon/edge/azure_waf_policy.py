"""Custom rules of an Azure WAF policy that block the banned addresses."""

import re
from collections.abc import Mapping, Sequence
from typing import Final, final

from shieldon import _php
from shieldon.clock.system_clock import SystemClock
from shieldon.contracts.clock import Clock
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge._url import rawurlencode
from shieldon.edge._wait import Pause, sleep_millis
from shieldon.edge.azure_client_credentials import AzureClientCredentials
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_json import EdgeJson
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.azure_match_variable import AzureMatchVariable
from shieldon.enums.azure_waf_policy_type import AzureWafPolicyType
from shieldon.enums.ip_family import IpFamily

_GUID: Final = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")
_RESOURCE_GROUP: Final = re.compile(r"[-\w.()]{0,89}[-\w()]")
_POLICY_NAME: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_RULE_PREFIX: Final = re.compile(r"[A-Za-z][A-Za-z0-9]{0,99}")

# A decoded JSON object, as json_decode() gives it without $associative.
type _Object = dict[str, object]


@final
class AzureWafPolicy:
    """Custom rules of an Azure WAF policy that block the banned addresses.

    On Front Door or on Application Gateway, with an IPMatch condition,
    through Azure Resource Manager:

    - Front Door: Microsoft.Network/FrontDoorWebApplicationFirewallPolicies,
      whose PUT may answer 202 and finish later.
    - Application Gateway:
      Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies.

    A policy is read and written whole. The driver owns the custom rules
    named "{rule_prefix}1", "{rule_prefix}2", ... with the priorities from
    ``first_priority`` up, and leaves every other rule and setting as it
    reads them. One rule holds at most ``values_per_rule`` ranges, so the
    entries are split across as many rules as they need, up to
    ``max_rules``.

    Limits: 100 custom rules per policy on both; 600 IP ranges per custom
    rule on Front Door; 540 IP ranges per match condition on Application
    Gateway, 600 with CRS 3.2 or DRS. Priorities are unique in a policy,
    from 1 to 100 on Application Gateway, whose IPMatch takes IPv4 only.

    ``apply()`` reads the policy again, applies the batch to the rules as
    they are then, and writes it with the etag it read, in the body and in
    If-Match. When Azure refuses a write as a conflict (HTTP 409 or 412)
    the driver reads and tries again, up to MAX_ATTEMPTS, and when it does
    not check, the last write wins and the next run converges.

    Signs in with an Entra ID app's client secret (AzureClientCredentials);
    the app needs read and write on the one policy.
    """

    PROVIDER: Final = "Azure WAF"
    ARM: Final = "https://management.azure.com"
    FRONT_DOOR_API: Final = "2024-02-01"
    APPLICATION_GATEWAY_API: Final = "2024-05-01"
    # Custom rules a policy holds at most.
    MAX_RULES: Final = 100
    # IP ranges one rule holds at most (Front Door; Application Gateway with
    # CRS 3.2 or DRS).
    MAX_VALUES: Final = 600
    # IP ranges one Application Gateway match condition holds with CRS 3.1
    # or older, the default there.
    APPLICATION_GATEWAY_VALUES: Final = 540
    # Writes of one batch, the first included.
    MAX_ATTEMPTS: Final = 3

    __slots__ = (
        "_clock",
        "_credentials",
        "_first_priority",
        "_http",
        "_ipv6",
        "_match_variable",
        "_max_polls",
        "_max_rules",
        "_pause",
        "_policy_name",
        "_poll_millis",
        "_resource_group",
        "_rule_prefix",
        "_subscription_id",
        "_type",
        "values_per_rule",
    )

    def __init__(
        self,
        http: EdgeHttp,
        credentials: AzureClientCredentials,
        subscription_id: str,
        resource_group: str,
        policy_name: str,
        policy_type: AzureWafPolicyType = AzureWafPolicyType.FRONT_DOOR,
        rule_prefix: str = "ShieldonBans",
        first_priority: int = 90,
        max_rules: int = 10,
        values_per_rule: int | None = None,
        match_variable: AzureMatchVariable = AzureMatchVariable.SOCKET_ADDR,
        ipv6: bool = False,
        clock: Clock | None = None,
        poll_millis: int = 1000,
        max_polls: int = 120,
        pause: Pause | None = None,
    ) -> None:
        """Raise InvalidEdgeSetting when an id, a name or a number is malformed.

        - ``rule_prefix``: the names of Shieldon's rules, before their
          number: letters and digits, starting with a letter.
        - ``first_priority``: the priority of the first of Shieldon's rules;
          the next ``max_rules`` - 1 are reserved for the others.
        - ``max_rules``: the most rules Shieldon keeps, 1 to 100.
        - ``values_per_rule``: ranges per rule: 600 on Front Door and 540 on
          Application Gateway by default, at most 600.
        - ``match_variable``: the address a Front Door rule compares;
          Application Gateway rules compare RemoteAddr.
        - ``ipv6``: push IPv6 bans too (Front Door only); off by default,
          since the Front Door reference does not say whether IPMatch takes
          them.
        - ``poll_millis``: the wait between two reads of a policy still
          being updated, and before a write is tried again; ``max_polls``
          the reads before the update is reported as still running;
          ``pause`` waits the given milliseconds (``time.sleep`` by
          default).
        """
        if _GUID.fullmatch(subscription_id) is None:
            msg = "The Azure subscription id must be a GUID."
            raise InvalidEdgeSetting(msg, "azure_subscription_id")

        if _RESOURCE_GROUP.fullmatch(resource_group) is None:
            msg = (
                "The Azure resource group must be 1 to 90 letters, digits, periods,"
                " underscores, hyphens and parentheses, not ending in a period."
            )
            raise InvalidEdgeSetting(msg, "azure_resource_group")

        if _POLICY_NAME.fullmatch(policy_name) is None:
            msg = (
                "The Azure WAF policy name must be 1 to 128 letters, digits, periods,"
                " underscores and hyphens."
            )
            raise InvalidEdgeSetting(msg, "azure_policy_name")

        if _RULE_PREFIX.fullmatch(rule_prefix) is None:
            msg = (
                "The Azure rule prefix must be letters and digits, starting with a letter,"
                " at most 100."
            )
            raise InvalidEdgeSetting(msg, "azure_rule_prefix")

        if max_rules < 1 or max_rules > self.MAX_RULES:
            msg = "The Azure WAF rules Shieldon keeps must be 1 to 100."
            raise InvalidEdgeSetting(msg, "azure_max_rules")

        is_gateway = policy_type is AzureWafPolicyType.APPLICATION_GATEWAY

        if first_priority < (1 if is_gateway else 0) or (
            is_gateway and first_priority + max_rules - 1 > 100
        ):
            msg = (
                "The Azure rule priorities must be at least 0, and from 1 to 100 on"
                " Application Gateway, all of them."
            )
            raise InvalidEdgeSetting(msg, "azure_first_priority")

        if values_per_rule is None:
            values_per_rule = self.APPLICATION_GATEWAY_VALUES if is_gateway else self.MAX_VALUES

        if (
            values_per_rule < 1
            or values_per_rule > self.MAX_VALUES
            or poll_millis < 0
            or max_polls < 1
        ):
            msg = (
                "The Azure ranges per rule must be 1 to 600, the poll interval at least 0"
                " and the polls at least 1."
            )
            raise InvalidEdgeSetting(msg, "azure_values_per_rule")

        self._http = http
        self._credentials = credentials
        self._subscription_id = subscription_id
        self._resource_group = resource_group
        self._policy_name = policy_name
        self._type = policy_type
        self._rule_prefix = rule_prefix
        self._first_priority = first_priority
        self._max_rules = max_rules
        self.values_per_rule = values_per_rule
        self._match_variable = match_variable
        self._ipv6 = ipv6
        self._clock: Clock = SystemClock() if clock is None else clock
        self._poll_millis = poll_millis
        self._max_polls = max_polls
        self._pause: Pause = sleep_millis if pause is None else pause

    def provider(self) -> str:
        return self.PROVIDER

    def batch_size(self) -> int:
        """The policy is written whole, so one batch may be as large as the rules hold."""
        return self.capacity()

    def normalize(self, entry: EdgeEntry) -> EdgeEntry | None:
        if entry.family is IpFamily.V4:
            return entry

        return entry if self._ipv6 and self._type is AzureWafPolicyType.FRONT_DOOR else None

    def read(self) -> EdgeSet:
        policy, _, etag = self._get()
        held, repeated = self._held(policy)

        return EdgeSet(held.values(), versions={"policy": etag}, duplicates=repeated)

    def apply(
        self, current: EdgeSet, add: Sequence[EdgeEntry], remove: Sequence[EdgeEntry]
    ) -> EdgeSet:
        attempt = 1

        while True:
            policy, properties, etag = self._get()
            held, _ = self._held(policy)

            for entry in remove:
                held.pop(entry.cidr, None)

            for entry in add:
                held[entry.cidr] = entry

            if len(held) > self.capacity():
                raise EdgeSyncFailed.too_many(
                    self.PROVIDER,
                    len(held),
                    self.capacity(),
                    "raise azure_max_rules (a policy holds 100 custom rules) or lower max_entries.",
                )

            self._set_rules(properties, [*self._others(policy), *self._build(list(held.values()))])

            headers = {"Content-Type": "application/json"}

            if etag != "":
                headers["If-Match"] = etag

            response = self._send("PUT", headers, EdgeJson.encode(policy))

            if response.is_successful():
                return current.with_changes(add, remove, {"policy": self._settle(response)})

            if attempt < self.MAX_ATTEMPTS and response.status in {409, 412}:
                self._pause(self._poll_millis)
                attempt += 1
                continue

            raise self._refused(response)

    def capacity(self) -> int:
        """The most entries the rules hold."""
        return self._max_rules * self.values_per_rule

    def _settle(self, response: EdgeResponse) -> str:
        """The etag of the policy once the write is done.

        At once for a 200 or 201 that says so, after polling the policy for
        a 202 or an update still in progress. Raises EdgeSyncFailed when the
        update failed or is still running after the last poll.
        """
        policy = _decode(response.body)
        pending = response.status == 202 or policy is None
        poll = 0

        while True:
            state = _prop(_prop(policy, "properties"), "provisioningState")

            if state in ("Failed", "Canceled"):
                raise EdgeSyncFailed.operation_failed(
                    self.PROVIDER, f"the policy update ended {state}"
                )

            if not pending and (state is None or state == "Succeeded"):
                etag = _prop(policy, "etag")

                return etag if isinstance(etag, str) else ""

            if poll >= self._max_polls:
                raise EdgeSyncFailed.still_pending(
                    self.PROVIDER, _php.intdiv(self._poll_millis * self._max_polls, 1000)
                )

            self._pause(self._poll_millis)
            policy, _, _ = self._get()
            pending = False
            poll += 1

    def _get(self) -> tuple[_Object, _Object, str]:
        """The policy as Azure holds it, its properties, and its etag ("" without one).

        Raises EdgeSyncFailed.
        """
        response = self._send("GET", {"Accept": "application/json"})
        policy = _decode(response.body)

        if not response.is_successful():
            raise self._refused(response)

        properties = _prop(policy, "properties")

        if policy is None or not isinstance(properties, dict):
            raise EdgeSyncFailed.unexpected(self.PROVIDER, "a policy without properties")

        etag = _prop(policy, "etag")

        if etag is None:
            etag = response.header("etag")

        return policy, properties, etag if isinstance(etag, str) else ""

    def _held(self, policy: _Object) -> tuple[dict[str, EdgeEntry], list[str]]:
        """The entries Shieldon's rules hold, keyed by CIDR, and the values that repeat one.

        Raises EdgeSyncFailed when a value cannot be read.
        """
        held: dict[str, EdgeEntry] = {}
        repeated: list[str] = []
        values_key = "matchValue" if self._type is AzureWafPolicyType.FRONT_DOOR else "matchValues"

        for rule in self._rules(policy):
            if not self._is_ours(rule):
                continue

            conditions = _prop(rule, "matchConditions")

            for condition in conditions if isinstance(conditions, list) else []:
                values = _prop(condition, values_key)

                if _prop(condition, "operator") != "IPMatch" or not isinstance(values, list):
                    continue

                for value in values:
                    try:
                        entry = EdgeEntry(value if isinstance(value, str) else "")
                    except ValueError:
                        raise EdgeSyncFailed.unexpected(
                            self.PROVIDER, "a value of Shieldon's rules that is not an IP address"
                        ) from None

                    if entry.cidr in held:
                        repeated.append(str(value))
                        continue

                    held[entry.cidr] = entry

        return held, repeated

    def _others(self, policy: _Object) -> list[object]:
        """The policy's custom rules that are not Shieldon's, as they are.

        Raises EdgeSyncFailed when one of them holds a priority reserved for
        Shieldon's rules.
        """
        others: list[object] = []
        last = self._first_priority + self._max_rules - 1

        for rule in self._rules(policy):
            if self._is_ours(rule):
                continue

            priority = _prop(rule, "priority")

            if (
                isinstance(priority, int)
                and not isinstance(priority, bool)
                and self._first_priority <= priority <= last
            ):
                name = _prop(rule, "name")

                raise EdgeSyncFailed.unexpected(
                    self.PROVIDER,
                    f'the custom rule "{name[:128] if isinstance(name, str) else ""}" has'
                    f" priority {priority}, which is kept for Shieldon's rules"
                    f" ({self._first_priority} to {last}); move it or change"
                    " azure_first_priority",
                )

            others.append(rule)

        return others

    def _build(self, entries: list[EdgeEntry]) -> list[object]:
        """Shieldon's rules for ``entries``, ``values_per_rule`` each."""
        rules: list[object] = []

        for i in range(0, len(entries), self.values_per_rule):
            values = [entry.notation() for entry in entries[i : i + self.values_per_rule]]
            number = i // self.values_per_rule
            name = f"{self._rule_prefix}{number + 1}"
            priority = self._first_priority + number

            if self._type is AzureWafPolicyType.FRONT_DOOR:
                rules.append(
                    {
                        "name": name,
                        "priority": priority,
                        "enabledState": "Enabled",
                        "ruleType": "MatchRule",
                        "matchConditions": [
                            {
                                "matchVariable": self._match_variable.value,
                                "operator": "IPMatch",
                                "negateCondition": False,
                                "matchValue": values,
                            }
                        ],
                        "action": "Block",
                    }
                )
            else:
                rules.append(
                    {
                        "name": name,
                        "priority": priority,
                        "state": "Enabled",
                        "ruleType": "MatchRule",
                        "matchConditions": [
                            {
                                "matchVariables": [{"variableName": "RemoteAddr"}],
                                "operator": "IPMatch",
                                "matchValues": values,
                            }
                        ],
                        "action": "Block",
                    }
                )

        return rules

    def _is_ours(self, rule: object) -> bool:
        name = _prop(rule, "name")

        return (
            isinstance(name, str)
            and re.fullmatch(re.escape(self._rule_prefix) + "[1-9][0-9]{0,2}", name) is not None
        )

    def _rules(self, policy: _Object) -> list[object]:
        """The custom rules.

        properties.customRules.rules on Front Door, properties.customRules on
        Application Gateway.
        """
        rules = _prop(_prop(policy, "properties"), "customRules")

        if self._type is AzureWafPolicyType.FRONT_DOOR:
            rules = _prop(rules, "rules")

        return list(rules) if isinstance(rules, list) else []

    def _set_rules(self, properties: _Object, rules: list[object]) -> None:
        """Put ``rules`` in the policy's ``properties``."""
        if self._type is AzureWafPolicyType.APPLICATION_GATEWAY:
            properties["customRules"] = rules
            return

        listed = properties.get("customRules")

        if not isinstance(listed, dict):
            listed = {}
            properties["customRules"] = listed

        listed["rules"] = rules

    def _send(self, method: str, headers: Mapping[str, str], body: str = "") -> EdgeResponse:
        """Send one request for the policy, signed in.

        Raises EdgeSyncFailed when Azure cannot be reached or refuses the
        sign-in.
        """
        signed = {
            **headers,
            "Authorization": "Bearer " + self._credentials.access_token(self._http, self._clock),
        }

        if self._type is AzureWafPolicyType.FRONT_DOOR:
            kind, version = "FrontDoorWebApplicationFirewallPolicies", self.FRONT_DOOR_API
        else:
            kind, version = (
                "ApplicationGatewayWebApplicationFirewallPolicies",
                self.APPLICATION_GATEWAY_API,
            )

        url = (
            f"{self.ARM}/subscriptions/{self._subscription_id}"
            f"/resourceGroups/{rawurlencode(self._resource_group)}"
            f"/providers/Microsoft.Network/{kind}/{self._policy_name}?api-version={version}"
        )

        return self._http.send(self.PROVIDER, method, url, signed, body)

    def _refused(self, response: EdgeResponse) -> EdgeSyncFailed:
        """Azure's error: {"error": {"code", "message"}}, or {"code", "message"} on Front Door."""
        json = response.json()
        inner = EdgeJson.get(json, "error")
        error = inner if isinstance(inner, dict | list) else json
        code = EdgeJson.get(error, "code")
        message = EdgeJson.get(error, "message")
        detail = _php.trim(
            (code if isinstance(code, str) else "")
            + (": " + message if isinstance(message, str) else ""),
            ": ",
        )

        return EdgeSyncFailed.refused(self.PROVIDER, response.status, detail)


def _decode(body: str) -> _Object | None:
    """A JSON object, kept as dicts and lists so that what is written back is what Azure sent."""
    decoded = EdgeJson.decode(body)

    return decoded if isinstance(decoded, dict) else None


def _prop(value: object, name: str) -> object:
    """A property of a JSON object, or None."""
    return value.get(name) if isinstance(value, dict) else None
