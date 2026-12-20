"""The built-in edge drivers, from settings as from a configuration file or the environment."""

import re
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final, final

from shieldon import _php
from shieldon.contracts.edge_blocklist import EdgeBlocklist
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge.aws_waf_ip_sets import AwsWafIpSets
from shieldon.edge.azure_client_credentials import AzureClientCredentials
from shieldon.edge.azure_waf_policy import AzureWafPolicy
from shieldon.edge.cloudflare_ip_list import CloudflareIpList
from shieldon.edge.edge_log import EdgeLog, Report
from shieldon.edge.google_address_groups import GoogleAddressGroups
from shieldon.edge.google_service_account import GoogleServiceAccount
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.aws_waf_scope import AwsWafScope
from shieldon.enums.azure_match_variable import AzureMatchVariable
from shieldon.enums.azure_waf_policy_type import AzureWafPolicyType

_GROUPS: Final = {
    "cloudflare": ("cloudflare_api_token", "cloudflare_account_id", "cloudflare_list_id"),
    "aws": (
        "aws_access_key_id",
        "aws_secret_access_key",
        "aws_session_token",
        "aws_region",
        "aws_scope",
        "aws_ipv4_set_name",
        "aws_ipv4_set_id",
        "aws_ipv6_set_name",
        "aws_ipv6_set_id",
    ),
    "google": (
        "google_credentials",
        "google_project_id",
        "google_location",
        "google_ipv4_group",
        "google_ipv6_group",
    ),
    "azure": (
        "azure_tenant_id",
        "azure_client_id",
        "azure_client_secret",
        "azure_subscription_id",
        "azure_resource_group",
        "azure_policy_name",
        "azure_policy_type",
        "azure_rule_prefix",
        "azure_first_priority",
        "azure_max_rules",
        "azure_values_per_rule",
        "azure_match_variable",
        "azure_ipv6",
    ),
}
_NUMBERS: Final = frozenset({"azure_first_priority", "azure_max_rules", "azure_values_per_rule"})
_NUMBER: Final = re.compile(r"[0-9]{1,9}")

type _Settings = Mapping[str, str]


@final
class EdgeProviders:
    """The built-in edge drivers, from settings as from a configuration file or the environment.

    As AlertChannels does for the alert channels.
    """

    @staticmethod
    def from_settings(
        http: EdgeHttp, settings: Mapping[str, object], report: Report | None = None
    ) -> dict[str, EdgeBlocklist]:
        """The built-in providers whose settings are given, keyed by name.

        - "cloudflare_api_token", "cloudflare_account_id" and
          "cloudflare_list_id", all three needed: the "cloudflare" provider.
        - "aws_access_key_id", "aws_secret_access_key", "aws_region", and
          "aws_ipv4_set_name" with "aws_ipv4_set_id", "aws_ipv6_set_name"
          with "aws_ipv6_set_id" or both pairs; optional "aws_session_token"
          and "aws_scope" ("REGIONAL", the default, or "CLOUDFRONT"): the
          "aws" provider.
        - "google_credentials" (a service account's JSON key, or the path of
          the file holding it), and "google_ipv4_group",
          "google_ipv6_group" or both; optional "google_project_id" (the
          key's by default) and "google_location" ("global"): the "google"
          provider.
        - "azure_tenant_id", "azure_client_id", "azure_client_secret",
          "azure_subscription_id", "azure_resource_group" and
          "azure_policy_name"; optional "azure_policy_type" ("front_door",
          the default, or "application_gateway"), "azure_rule_prefix",
          "azure_first_priority", "azure_max_rules",
          "azure_values_per_rule", "azure_match_variable" ("SocketAddr" or
          "RemoteAddr") and "azure_ipv6" (True or "1"): the "azure"
          provider.

        A provider whose settings are all empty or missing is left out,
        quietly; one that is set but malformed or incomplete is left out
        and reported as ``build()`` does. Other keys are ignored.
        """
        factories: dict[str, Callable[[], EdgeBlocklist]] = {}

        for name, keys in _GROUPS.items():
            values = {key: _value(key, settings.get(key)) for key in keys}

            if "".join(values.values()) == "":
                continue

            factories[name] = _factory(name, http, values)

        return EdgeProviders.build(factories, report)

    @staticmethod
    def build(
        factories: Mapping[str, Callable[[], EdgeBlocklist]], report: Report | None = None
    ) -> dict[str, EdgeBlocklist]:
        """The providers whose drivers could be built, leaving out the others.

        ``factories`` keyed by the provider's name. What a factory raises
        goes to ``report`` with the provider's name, or to the
        ``shieldon.edge`` logger without it.
        """
        edges: dict[str, EdgeBlocklist] = {}

        for name, factory in factories.items():
            try:
                edges[name] = factory()
            except Exception as e:
                EdgeLog.report(report, e, name, f'set up the edge provider "{name}"')

        return edges


def _value(key: str, value: object) -> str:
    """Strings only, but for the numbers and the switch of Azure."""
    if isinstance(value, str):
        return _php.trim(value)

    if isinstance(value, int) and not isinstance(value, bool) and key in _NUMBERS:
        return str(value)

    return "1" if value is True and key == "azure_ipv6" else ""


def _factory(name: str, http: EdgeHttp, values: _Settings) -> Callable[[], EdgeBlocklist]:
    builders: dict[str, Callable[[EdgeHttp, _Settings], EdgeBlocklist]] = {
        "cloudflare": _cloudflare,
        "aws": _aws,
        "google": _google,
        "azure": _azure,
    }
    builder = builders[name]

    return lambda: builder(http, values)


def _cloudflare(http: EdgeHttp, s: _Settings) -> EdgeBlocklist:
    _require(
        s,
        ("cloudflare_api_token", "cloudflare_account_id", "cloudflare_list_id"),
        "The Cloudflare edge needs cloudflare_api_token, cloudflare_account_id and"
        " cloudflare_list_id.",
    )

    return CloudflareIpList(
        http, s["cloudflare_account_id"], s["cloudflare_list_id"], s["cloudflare_api_token"]
    )


def _aws(http: EdgeHttp, s: _Settings) -> EdgeBlocklist:
    _require(
        s,
        ("aws_access_key_id", "aws_secret_access_key", "aws_region"),
        "The AWS WAF edge needs aws_access_key_id, aws_secret_access_key, aws_region and an"
        " IP set.",
    )

    scope = (
        AwsWafScope.REGIONAL
        if s["aws_scope"] == ""
        else _php.try_from(AwsWafScope, _php.upper(s["aws_scope"]))
    )

    if scope is None:
        msg = "aws_scope must be REGIONAL or CLOUDFRONT."
        raise InvalidEdgeSetting(msg, "aws_scope")

    return AwsWafIpSets(
        http,
        s["aws_access_key_id"],
        s["aws_secret_access_key"],
        s["aws_region"],
        scope,
        _optional(s["aws_ipv4_set_name"]),
        _optional(s["aws_ipv4_set_id"]),
        _optional(s["aws_ipv6_set_name"]),
        _optional(s["aws_ipv6_set_id"]),
        _optional(s["aws_session_token"]),
    )


def _google(http: EdgeHttp, s: _Settings) -> EdgeBlocklist:
    _require(
        s,
        ("google_credentials",),
        "The Google Cloud Armor edge needs google_credentials and an address group.",
    )

    key = s["google_credentials"]

    if not key.startswith("{"):
        key = _read(key)

        if key == "":
            msg = (
                "google_credentials must be a service account's JSON key or the path of a"
                " readable file holding it."
            )
            raise InvalidEdgeSetting(msg, "google_credentials")

    return GoogleAddressGroups(
        http,
        GoogleServiceAccount(key),
        _optional(s["google_ipv4_group"]),
        _optional(s["google_ipv6_group"]),
        _optional(s["google_project_id"]),
        "global" if s["google_location"] == "" else s["google_location"],
    )


def _azure(http: EdgeHttp, s: _Settings) -> EdgeBlocklist:
    _require(
        s,
        (
            "azure_tenant_id",
            "azure_client_id",
            "azure_client_secret",
            "azure_subscription_id",
            "azure_resource_group",
            "azure_policy_name",
        ),
        "The Azure WAF edge needs azure_tenant_id, azure_client_id, azure_client_secret,"
        " azure_subscription_id, azure_resource_group and azure_policy_name.",
    )

    policy_type = (
        AzureWafPolicyType.FRONT_DOOR
        if s["azure_policy_type"] == ""
        else _php.try_from(AzureWafPolicyType, _php.lower(s["azure_policy_type"]))
    )

    if policy_type is None:
        msg = "azure_policy_type must be front_door or application_gateway."
        raise InvalidEdgeSetting(msg, "azure_policy_type")

    variable = (
        AzureMatchVariable.SOCKET_ADDR
        if s["azure_match_variable"] == ""
        else _php.try_from(AzureMatchVariable, s["azure_match_variable"])
    )

    if variable is None:
        msg = "azure_match_variable must be SocketAddr or RemoteAddr."
        raise InvalidEdgeSetting(msg, "azure_match_variable")

    first_priority = _number(s, "azure_first_priority")
    max_rules = _number(s, "azure_max_rules")

    return AzureWafPolicy(
        http,
        AzureClientCredentials(
            s["azure_tenant_id"], s["azure_client_id"], s["azure_client_secret"]
        ),
        s["azure_subscription_id"],
        s["azure_resource_group"],
        s["azure_policy_name"],
        policy_type,
        "ShieldonBans" if s["azure_rule_prefix"] == "" else s["azure_rule_prefix"],
        90 if first_priority is None else first_priority,
        10 if max_rules is None else max_rules,
        _number(s, "azure_values_per_rule"),
        variable,
        _php.lower(s["azure_ipv6"]) in {"1", "true", "yes", "on"},
    )


def _require(s: _Settings, keys: Sequence[str], message: str) -> None:
    """Raise InvalidEdgeSetting naming the first key missing."""
    for key in keys:
        if s[key] == "":
            raise InvalidEdgeSetting(message, key)


def _optional(value: str) -> str | None:
    return None if value == "" else value


def _number(s: _Settings, key: str) -> int | None:
    """The whole number set, None when not set; InvalidEdgeSetting when it is not one."""
    if s[key] == "":
        return None

    if _NUMBER.fullmatch(s[key]) is None:
        msg = f"{key} must be a whole number."
        raise InvalidEdgeSetting(msg, key)

    return int(s[key])


def _read(path: str) -> str:
    """The text of the readable file at ``path``, or "" (PHP: is_file(), file_get_contents())."""
    try:
        file = Path(path)

        return file.read_text(encoding="utf-8", errors="surrogateescape") if file.is_file() else ""
    except (OSError, ValueError):
        return ""
