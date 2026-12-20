"""Which Azure WAF policy the edge driver keeps its rules in."""

from enum import StrEnum


class AzureWafPolicyType(StrEnum):
    """Which Azure WAF policy the edge driver keeps its rules in.

    A Front Door policy (Microsoft.Network/FrontDoorWebApplicationFirewallPolicies)
    or an Application Gateway policy
    (Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies).
    """

    FRONT_DOOR = "front_door"
    APPLICATION_GATEWAY = "application_gateway"
