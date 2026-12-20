"""AzureWafPolicyTest.php: custom rules of an Azure WAF policy through Azure Resource Manager."""

import json
import pickle
from collections import Counter
from collections.abc import Callable
from typing import Any

import pytest
from tests.fakes import fake_azure
from tests.fakes.fake_azure import CLIENT, SECRET, SUBSCRIPTION, TENANT, TOKEN, FakeAzure
from tests.fakes.scripted_edge_http import ScriptedEdgeHttp

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge.azure_client_credentials import AzureClientCredentials
from shieldon.edge.azure_waf_policy import AzureWafPolicy
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.azure_match_variable import AzureMatchVariable
from shieldon.enums.azure_waf_policy_type import AzureWafPolicyType
from shieldon.enums.reason import Reason
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

SIGNED_IN = EdgeResponse(200, '{"access_token": "t", "expires_in": 3600}')


def azure_credentials(secret: str = SECRET) -> AzureClientCredentials:
    return AzureClientCredentials(TENANT, CLIENT, secret)


def azure_waf(
    http: EdgeHttp,
    pauses: list[int] | None = None,
    front_door: bool = True,
    credentials: AzureClientCredentials | None = None,
    max_rules: int = 10,
    values_per_rule: int | None = None,
    match_variable: AzureMatchVariable = AzureMatchVariable.SOCKET_ADDR,
    ipv6: bool = False,
    clock: FrozenClock | None = None,
    max_polls: int = 120,
) -> AzureWafPolicy:
    kept = [] if pauses is None else pauses

    return AzureWafPolicy(
        http,
        azure_credentials() if credentials is None else credentials,
        SUBSCRIPTION,
        "rg-web",
        "ShieldonPolicy" if front_door else "shieldon-policy",
        AzureWafPolicyType.FRONT_DOOR if front_door else AzureWafPolicyType.APPLICATION_GATEWAY,
        max_rules=max_rules,
        values_per_rule=values_per_rule,
        match_variable=match_variable,
        ipv6=ipv6,
        clock=FrozenClock(1_765_000_000) if clock is None else clock,
        max_polls=max_polls,
        pause=kept.append,
    )


def signed_in_then(answer: Callable[[str, str], EdgeResponse]) -> ScriptedEdgeHttp:
    return ScriptedEdgeHttp(
        lambda method, url: SIGNED_IN if "login" in url else answer(method, url)
    )


def expect_azure_failure(run: Callable[[], object], message: str) -> None:
    with pytest.raises(EdgeSyncFailed) as raised:
        run()

    assert str(raised.value) == message
    assert SECRET not in str(raised.value)
    assert raised.value.provider == "Azure WAF"


def front_door_rule(name: str, priority: int, values: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "priority": priority,
        "enabledState": "Enabled",
        "ruleType": "MatchRule",
        "matchConditions": [
            {
                "matchVariable": "SocketAddr",
                "operator": "IPMatch",
                "negateCondition": False,
                "matchValue": values,
            }
        ],
        "action": "Block",
    }


def cidrs(edge_set: EdgeSet) -> list[str]:
    return [e.cidr for e in edge_set.entries()]


def test_signs_in_with_the_client_secret_and_keeps_the_token_until_it_is_about_to_expire() -> None:
    api = FakeAzure()
    clock = FrozenClock(1_765_000_000)
    waf = azure_waf(api, clock=clock)

    waf.read()
    waf.read()
    clock.advance(3599 - 60)
    waf.read()

    assert api.sign_ins == 2
    assert api.requests[0].headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert api.requests[1].headers["Authorization"] == "Bearer " + TOKEN


def test_reports_a_sign_in_entra_id_refuses_with_the_secret_redacted() -> None:
    http = ScriptedEdgeHttp(
        lambda method, url: EdgeResponse(
            401,
            json.dumps(
                {
                    "error": "invalid_client",
                    "error_description": "AADSTS7000215: Invalid client secret provided: " + SECRET,
                }
            ),
        )
    )

    expect_azure_failure(
        lambda: azure_waf(http).read(),
        "Azure WAF could not sign in (HTTP 401): invalid_client: AADSTS7000215: Invalid client"
        " secret provided: [redacted]",
    )


def test_reads_only_shieldons_rules_with_the_policys_etag() -> None:
    api = FakeAzure()
    api.set_rules(
        [
            *api.rules(),
            front_door_rule("ShieldonBans1", 90, ["192.0.2.44", "198.51.100.7/32"]),
            front_door_rule("ShieldonBans2", 91, ["192.0.2.44/32", "2001:db8::/48"]),
            front_door_rule("ShieldonBansOld", 200, ["203.0.113.1"]),
        ]
    )

    edge_set = azure_waf(api).read()

    assert cidrs(edge_set) == ["192.0.2.44/32", "198.51.100.7/32", "2001:db8::/48"]
    assert edge_set.duplicates() == ["192.0.2.44/32"]
    assert edge_set.version("policy") == 'W/"2"'


def test_splits_the_entries_across_rules_and_keeps_everything_else_in_the_policy() -> None:
    api = FakeAzure()
    api.set_rules(
        [
            *api.rules(),
            front_door_rule("ShieldonBans1", 90, ["192.0.2.44", "192.0.2.45"]),
            front_door_rule("ShieldonBans3", 92, ["192.0.2.46"]),
        ]
    )
    waf = azure_waf(api, values_per_rule=2)
    current = waf.read()

    after = waf.apply(
        current,
        [EdgeEntry("203.0.113.9", Reason.MANUAL_BAN), EdgeEntry("203.0.113.0/28")],
        [EdgeEntry("192.0.2.45")],
    )
    put = json.loads(api.requests[-1].body)

    assert api.ours() == {
        "ShieldonBans1": (90, ["192.0.2.44", "192.0.2.46"]),
        "ShieldonBans2": (91, ["203.0.113.9", "203.0.113.0/28"]),
    }
    assert api.rules()[0]["name"] == "AllowOffice"
    assert api.rules()[1] == front_door_rule("ShieldonBans1", 90, ["192.0.2.44", "192.0.2.46"])
    assert put["tags"] == {}
    assert put["sku"]["name"] == "Premium_AzureFrontDoor"
    assert (
        put["properties"]["managedRules"]["managedRuleSets"][0]["ruleSetType"]
        == "Microsoft_DefaultRuleSet"
    )
    assert api.requests[-1].headers["If-Match"] == 'W/"2"'
    assert after.version("policy") == 'W/"3"'
    assert cidrs(after) == ["192.0.2.44/32", "192.0.2.46/32", "203.0.113.9/32", "203.0.113.0/28"]

    waf.apply(
        after,
        [],
        [
            EdgeEntry("192.0.2.44"),
            EdgeEntry("192.0.2.46"),
            EdgeEntry("203.0.113.9"),
            EdgeEntry("203.0.113.0/28"),
        ],
    )

    assert api.ours() == {}
    assert len(api.rules()) == 1


def test_writes_application_gateway_rules_in_its_own_shape_ipv4_only() -> None:
    api = FakeAzure(front_door=False)
    waf = azure_waf(api, front_door=False)

    waf.apply(waf.read(), [EdgeEntry("203.0.113.9")], [])

    assert api.rules()[1] == {
        "name": "ShieldonBans1",
        "priority": 90,
        "state": "Enabled",
        "ruleType": "MatchRule",
        "matchConditions": [
            {
                "matchVariables": [{"variableName": "RemoteAddr"}],
                "operator": "IPMatch",
                "matchValues": ["203.0.113.9"],
            }
        ],
        "action": "Block",
    }
    assert waf.read().count() == 1
    assert waf.normalize(EdgeEntry("2001:db8::1")) is None
    assert azure_waf(api, front_door=False, ipv6=True).normalize(EdgeEntry("2001:db8::1")) is None
    assert waf.batch_size() == 5400
    assert waf.values_per_rule == 540


def test_takes_ipv6_on_front_door_only_when_asked_and_compares_the_address_chosen() -> None:
    api = FakeAzure()
    waf = azure_waf(api, ipv6=True, match_variable=AzureMatchVariable.REMOTE_ADDR)

    waf.apply(EdgeSet(), [EdgeEntry("2001:db8::1")], [])

    assert azure_waf(api).normalize(EdgeEntry("2001:db8::1")) is None
    assert waf.normalize(EdgeEntry("2001:db8::1")) is not None
    assert api.rules()[1]["matchConditions"][0]["matchVariable"] == "RemoteAddr"
    assert waf.provider() == "Azure WAF"
    assert waf.batch_size() == 6000


def test_creates_the_front_door_rule_list_when_the_policy_has_none() -> None:
    api = FakeAzure()
    del api.policy["properties"]["customRules"]

    azure_waf(api).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], [])

    assert api.ours() == {"ShieldonBans1": (90, ["203.0.113.9"])}


def test_reads_again_and_keeps_a_change_made_meanwhile_when_the_etag_is_stale() -> None:
    api = FakeAzure()
    pauses: list[int] = []
    puts = [0]

    def meanwhile(api: FakeAzure) -> None:
        if puts[0] == 0:
            api.set_rules([*api.rules(), front_door_rule("ShieldonBans1", 90, ["9.9.9.9"])])

        puts[0] += 1

    api.before_put = meanwhile

    azure_waf(api, pauses).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], [])

    assert api.ours() == {"ShieldonBans1": (90, ["9.9.9.9", "203.0.113.9"])}
    assert pauses == [1000]
    assert Counter(r.method for r in api.requests)["PUT"] == 2


def test_gives_up_after_three_conflicts() -> None:
    api = FakeAzure()
    api.before_put = lambda api: api.set_rules(api.rules())

    expect_azure_failure(
        lambda: azure_waf(api).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], []),
        "Azure WAF answered with HTTP 412: PreconditionFailed: The condition specified using"
        " HTTP conditional header(s) is not met.",
    )


def test_waits_for_a_front_door_update_azure_accepted_to_finish() -> None:
    api = FakeAzure()
    api.accepted = True
    api.updating_reads = 2
    pauses: list[int] = []

    after = azure_waf(api, pauses).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], [])

    assert pauses == [1000, 1000]
    assert after.version("policy") == api.policy["etag"]

    api.updating_reads = 10

    expect_azure_failure(
        lambda: azure_waf(api, max_polls=2).apply(EdgeSet(), [EdgeEntry("203.0.113.10")], []),
        "Azure WAF was still applying the change after about 2 seconds; the next run picks up"
        " where it stands.",
    )


def test_reports_an_update_that_ended_failed() -> None:
    reads = [0]
    policy = '{"properties": {"customRules": {"rules": []}}, "etag": "e1"}'

    def answer(method: str, url: str) -> EdgeResponse:
        if method == "PUT":
            return EdgeResponse(202, "")

        reads[0] += 1

        if reads[0] == 1:
            return EdgeResponse(200, policy)

        return EdgeResponse(200, '{"properties": {"provisioningState": "Failed"}}')

    expect_azure_failure(
        lambda: azure_waf(signed_in_then(answer)).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], []),
        "Azure WAF could not apply the change: the policy update ended Failed",
    )


@pytest.mark.parametrize("state", ["{}", "[]", '{"Failed": 1}'])
def test_keeps_polling_an_update_whose_state_is_not_a_string(state: str) -> None:
    reads = [0]
    policy = '{"properties": {"customRules": {"rules": []}}, "etag": "e1"}'

    def answer(method: str, url: str) -> EdgeResponse:
        if method == "PUT":
            return EdgeResponse(202, "")

        reads[0] += 1

        if reads[0] == 1:
            return EdgeResponse(200, policy)

        return EdgeResponse(200, f'{{"properties": {{"provisioningState": {state}}}}}')

    expect_azure_failure(
        lambda: azure_waf(signed_in_then(answer), max_polls=2).apply(
            EdgeSet(), [EdgeEntry("203.0.113.9")], []
        ),
        "Azure WAF was still applying the change after about 2 seconds; the next run picks up"
        " where it stands.",
    )
    assert reads[0] == 3


def test_takes_the_etag_from_the_header_and_writes_without_if_match_when_there_is_none() -> None:
    answers = iter(
        [
            EdgeResponse(200, '{"properties": {}}', {"etag": "from-header"}),
            EdgeResponse(200, '{"properties": {}}'),
            EdgeResponse(200, '{"properties": {}}'),
            EdgeResponse(200, '{"properties": {"provisioningState": "Succeeded"}}'),
        ]
    )
    http = signed_in_then(lambda method, url: next(answers))
    waf = azure_waf(http)

    assert waf.read().version("policy") == "from-header"

    after = waf.apply(EdgeSet(), [EdgeEntry("203.0.113.9")], [])

    assert "If-Match" not in http.requests[3].headers
    assert after.version("policy") == ""


def test_refuses_more_entries_than_the_rules_hold() -> None:
    entries = [EdgeEntry("203.0.113.1"), EdgeEntry("203.0.113.2"), EdgeEntry("203.0.113.3")]

    expect_azure_failure(
        lambda: azure_waf(FakeAzure(), max_rules=1, values_per_rule=2).apply(
            EdgeSet(), entries, []
        ),
        "Azure WAF can hold 2 entries here and 3 are wanted; raise azure_max_rules (a policy"
        " holds 100 custom rules) or lower max_entries.",
    )


def test_refuses_to_take_over_a_priority_another_rule_holds() -> None:
    api = FakeAzure()
    api.set_rules(
        [
            *api.rules(),
            {
                "name": "Geo",
                "priority": 95,
                "ruleType": "MatchRule",
                "action": "Block",
                "matchConditions": [],
            },
        ]
    )

    expect_azure_failure(
        lambda: azure_waf(api).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], []),
        'Azure WAF gave an unexpected answer: the custom rule "Geo" has priority 95, which is'
        " kept for Shieldon's rules (90 to 99); move it or change azure_first_priority.",
    )


def test_syncs_the_policy_with_the_sites_permanent_bans_end_to_end() -> None:
    clock = FrozenClock(1_765_000_000)
    rules = InMemoryRuleRepository(clock)
    rules.save(Rule.deny("1.1.1.1", Reason.MANUAL_BAN, clock.now()))
    rules.save(Rule.deny("2606:4700::1", Reason.MANUAL_BAN, clock.now()))
    api = FakeAzure()
    api.set_rules([*api.rules(), front_door_rule("ShieldonBans1", 90, ["3.3.3.3"])])
    sync = EdgeSync(DesiredBlocklist(rules), {"azure": azure_waf(api)})

    assert sync.run()["azure"].summary() == (
        "azure (Azure WAF): 1 added, 1 removed, 0 unchanged; left out: 1 unsupported"
    )
    assert api.ours() == {"ShieldonBans1": (90, ["1.1.1.1"])}
    assert sync.run()["azure"].summary() == (
        "azure (Azure WAF): 0 added, 0 removed, 1 unchanged; left out: 1 unsupported"
    )


_NO_PROPERTIES = "Azure WAF gave an unexpected answer: a policy without properties."


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        pytest.param(
            fake_azure.error(
                403,
                "AuthorizationFailed",
                "The client does not have authorization to perform action.",
            ),
            "Azure WAF answered with HTTP 403: AuthorizationFailed: The client does not have"
            " authorization to perform action.",
            id="ARM error",
        ),
        pytest.param(
            EdgeResponse(400, '{"code": "BadRequest", "message": "Invalid policy"}'),
            "Azure WAF answered with HTTP 400: BadRequest: Invalid policy",
            id="Front Door error",
        ),
        pytest.param(EdgeResponse(503, "<html>"), "Azure WAF answered with HTTP 503.", id="HTML"),
        pytest.param(EdgeResponse(200, "[]"), _NO_PROPERTIES, id="not an object"),
        pytest.param(EdgeResponse(200, '{"name": "x"}'), _NO_PROPERTIES, id="no properties"),
        pytest.param(
            EdgeResponse(
                200,
                '{"properties": {"customRules": {"rules": [{"name": "ShieldonBans1",'
                ' "matchConditions": [{"operator": "IPMatch", "matchValue": ["nope"]}]}]}}}',
            ),
            "Azure WAF gave an unexpected answer: a value of Shieldon's rules that is not an IP"
            " address.",
            id="unreadable value",
        ),
    ],
)
def test_reports_azures_errors(answer: EdgeResponse, message: str) -> None:
    expect_azure_failure(
        lambda: azure_waf(signed_in_then(lambda method, url: answer)).read(), message
    )


def test_skips_conditions_of_its_rules_that_are_not_ip_matches() -> None:
    body = (
        '{"properties": {"customRules": {"rules": [{"name": "ShieldonBans1", "matchConditions":'
        ' [{"operator": "GeoMatch", "matchValue": ["TW"]}, {"operator": "IPMatch"}]},'
        ' {"name": "ShieldonBans2", "matchConditions": "x"}, "junk"]}}}'
    )

    assert azure_waf(signed_in_then(lambda m, u: EdgeResponse(200, body))).read().count() == 0


def test_waits_with_usleep_by_default() -> None:
    api = FakeAzure()
    api.accepted = True
    waf = AzureWafPolicy(
        api, azure_credentials(), SUBSCRIPTION, "rg-web", "ShieldonPolicy", poll_millis=1
    )

    waf.apply(EdgeSet(), [EdgeEntry("203.0.113.9")], [])

    assert api.ours() == {"ShieldonBans1": (90, ["203.0.113.9"])}


FD = AzureWafPolicyType.FRONT_DOOR
AG = AzureWafPolicyType.APPLICATION_GATEWAY


@pytest.mark.parametrize(
    ("args", "key"),
    [
        pytest.param(("sub", "rg", "p"), "azure_subscription_id", id="subscription"),
        pytest.param(
            (SUBSCRIPTION, "rg.", "p"),
            "azure_resource_group",
            id="resource group ending in a period",
        ),
        pytest.param((SUBSCRIPTION, "rg", "a/b"), "azure_policy_name", id="policy"),
        pytest.param(
            (SUBSCRIPTION, "rg", "p", FD, "Shieldon-Bans"), "azure_rule_prefix", id="prefix"
        ),
        pytest.param((SUBSCRIPTION, "rg", "p", FD, "S", 1, 0), "azure_max_rules", id="no rules"),
        pytest.param(
            (SUBSCRIPTION, "rg", "p", FD, "S", 1, 101), "azure_max_rules", id="too many rules"
        ),
        pytest.param(
            (SUBSCRIPTION, "rg", "p", FD, "S", -1), "azure_first_priority", id="negative priority"
        ),
        pytest.param(
            (SUBSCRIPTION, "rg", "p", AG, "S", 0), "azure_first_priority", id="gateway priority 0"
        ),
        pytest.param(
            (SUBSCRIPTION, "rg", "p", AG, "S", 95, 10),
            "azure_first_priority",
            id="gateway priorities past 100",
        ),
        pytest.param(
            (SUBSCRIPTION, "rg", "p", FD, "S", 1, 1, 601),
            "azure_values_per_rule",
            id="values per rule",
        ),
        pytest.param(
            (
                SUBSCRIPTION,
                "rg",
                "p",
                FD,
                "S",
                1,
                1,
                None,
                AzureMatchVariable.SOCKET_ADDR,
                False,
                FrozenClock(0),
                10,
                0,
            ),
            "azure_values_per_rule",
            id="no polls",
        ),
    ],
)
def test_refuses_malformed_settings(args: tuple[object, ...], key: str) -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        AzureWafPolicy(FakeAzure(), azure_credentials(), *args)  # type: ignore[arg-type]

    assert raised.value.key == key


@pytest.mark.parametrize(
    ("args", "key"),
    [
        pytest.param(("contoso tenant", CLIENT, SECRET), "azure_tenant_id", id="tenant"),
        pytest.param((TENANT, "app", SECRET), "azure_client_id", id="client"),
        pytest.param((TENANT, CLIENT, "se cret"), "azure_client_secret", id="secret"),
    ],
)
def test_refuses_malformed_credentials_without_quoting_the_secret(
    args: tuple[str, str, str], key: str
) -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        AzureClientCredentials(*args)

    assert raised.value.key == key
    assert "se cret" not in str(raised.value)


def test_keeps_the_client_secret_and_the_token_out_of_var_dump_and_serialize() -> None:
    credentials = azure_credentials()
    credentials.access_token(FakeAzure(), FrozenClock(1_765_000_000))
    waf = azure_waf(FakeAzure(), credentials=credentials)
    token = credentials._token
    assert token is not None
    shown = (
        repr(waf)
        + repr(credentials)
        + repr([getattr(credentials, name) for name in AzureClientCredentials.__slots__])
        + repr(token.value)
    )

    assert SECRET not in shown
    assert TOKEN not in shown
    assert "[redacted]" in shown

    with pytest.raises(TypeError):
        pickle.dumps(waf)

    with pytest.raises(TypeError):
        pickle.dumps(credentials)
