"""AwsWafIpSetsTest.php: AWS WAF IP sets through the WAFV2 API."""

import json
import pickle
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address

import pytest
from tests.fakes.fake_aws_waf import KEY, SECRET, V4_ID, V6_ID, FakeAwsWaf
from tests.fakes.scripted_edge_http import ScriptedEdgeHttp

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge.aws_waf_ip_sets import AwsWafIpSets
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.aws_waf_scope import AwsWafScope
from shieldon.enums.reason import Reason
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository

GET = "AWSWAF_20190729.GetIPSet"
UPDATE = "AWSWAF_20190729.UpdateIPSet"


def aws_waf(
    http: EdgeHttp,
    pauses: list[int] | None = None,
    ipv6: bool = True,
    session_token: str | None = None,
) -> AwsWafIpSets:
    kept = [] if pauses is None else pauses

    return AwsWafIpSets(
        http,
        KEY,
        SECRET,
        "us-east-1",
        ipv4_set_name="shieldon-v4",
        ipv4_set_id=V4_ID,
        ipv6_set_name="shieldon-v6" if ipv6 else None,
        ipv6_set_id=V6_ID if ipv6 else None,
        session_token=session_token,
        clock=FrozenClock(datetime(2026, 12, 1, 8, tzinfo=UTC)),
        pause=kept.append,
    )


def expect_aws_failure(run: Callable[[], object], message: str) -> None:
    with pytest.raises(EdgeSyncFailed) as raised:
        run()

    assert str(raised.value) == message
    assert SECRET not in str(raised.value)
    assert raised.value.provider == "AWS WAF"


def cidrs(edge_set: EdgeSet) -> list[str]:
    return [e.cidr for e in edge_set.entries()]


def test_reads_both_ip_sets_signed_with_their_lock_tokens() -> None:
    api = FakeAwsWaf()
    api.sets[V4_ID]["Addresses"] = ["192.0.2.44/32", "198.51.100.0/24", "192.0.2.44/32"]
    api.sets[V6_ID]["Addresses"] = ["1111:0000:0000:0000:0000:0000:0000:0111/128"]

    edge_set = aws_waf(api).read()

    assert cidrs(edge_set) == ["192.0.2.44/32", "198.51.100.0/24", "1111::111/128"]
    assert edge_set.version("ipv4") == api.sets[V4_ID]["LockToken"]
    assert edge_set.version("ipv6") == api.sets[V6_ID]["LockToken"]
    assert edge_set.duplicates() == ["ipv4 192.0.2.44/32"]
    assert api.actions() == [GET, GET]
    assert json.loads(api.requests[0].body) == {
        "Name": "shieldon-v4",
        "Id": V4_ID,
        "Scope": "REGIONAL",
    }
    assert api.requests[0].headers["X-Amz-Date"] == "20261201T080000Z"
    assert (
        api.requests[0]
        .headers["Authorization"]
        .startswith(
            f"AWS4-HMAC-SHA256 Credential={KEY}/20261201/us-east-1/wafv2/aws4_request, "
            "SignedHeaders=content-type;host;x-amz-date;x-amz-target, Signature="
        )
    )


def test_updates_only_the_sets_a_batch_touches_with_fresh_lock_tokens_keeping_the_description() -> (
    None
):
    api = FakeAwsWaf()
    api.sets[V4_ID]["Addresses"] = ["192.0.2.44/32", "198.51.100.0/24"]
    ip_sets = aws_waf(api)
    current = ip_sets.read()
    api.requests.clear()

    after = ip_sets.apply(
        current,
        [EdgeEntry("203.0.113.9", Reason.MANUAL_BAN), EdgeEntry("2001:db8::/48")],
        [EdgeEntry("192.0.2.44")],
    )

    assert api.addresses(V4_ID) == ["198.51.100.0/24", "203.0.113.9/32"]
    assert api.sets[V4_ID]["Description"] == "Shieldon bans"
    assert api.addresses(V6_ID) == ["2001:db8::/48"]
    assert "Description" not in api.sets[V6_ID]
    assert api.actions() == [GET, UPDATE, GET, UPDATE]
    assert after.version("ipv4") == api.sets[V4_ID]["LockToken"]
    assert after.version("ipv6") == api.sets[V6_ID]["LockToken"]
    assert cidrs(after) == ["198.51.100.0/24", "203.0.113.9/32", "2001:db8::/48"]

    api.requests.clear()
    ip_sets.apply(after, [], [EdgeEntry("2001:db8::/48")])

    assert api.actions() == [GET, UPDATE]
    assert api.addresses(V6_ID) == []


def test_removes_duplicate_addresses_by_writing_the_set_once_more() -> None:
    api = FakeAwsWaf()
    api.sets[V4_ID]["Addresses"] = ["192.0.2.44/32", "192.0.2.44/32"]
    ip_sets = aws_waf(api)

    after = ip_sets.apply(ip_sets.read(), [], [])

    assert api.addresses(V4_ID) == ["192.0.2.44/32"]
    assert after.duplicates() == []
    assert Counter(api.actions())[UPDATE] == 1


def test_reads_again_and_keeps_a_change_made_meanwhile_when_the_lock_token_is_stale() -> None:
    api = FakeAwsWaf()
    ip_sets = aws_waf(api)
    current = ip_sets.read()
    edits = [0]

    def meanwhile(api: FakeAwsWaf) -> None:
        if edits[0] == 0:
            api.sets[V4_ID]["Addresses"] = [*api.addresses(V4_ID), "9.9.9.9/32"]
            api.sets[V4_ID]["LockToken"] = api.token()

        edits[0] += 1

    api.before_update = meanwhile

    ip_sets.apply(current, [EdgeEntry("203.0.113.9")], [])

    assert api.addresses(V4_ID) == ["9.9.9.9/32", "203.0.113.9/32"]
    assert api.actions() == [GET, GET, GET, UPDATE, GET, UPDATE]


def test_gives_up_after_three_stale_lock_tokens() -> None:
    api = FakeAwsWaf()

    def meanwhile(api: FakeAwsWaf) -> None:
        api.sets[V4_ID]["LockToken"] = api.token()

    api.before_update = meanwhile

    expect_aws_failure(
        lambda: aws_waf(api).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], []),
        "AWS WAF answered with HTTP 400: WAFOptimisticLockException: AWS WAF couldn\u2019t"
        " save your changes because someone changed the resource after you started to edit it."
        " Reapply your changes.",
    )
    assert Counter(api.actions())[UPDATE] == AwsWafIpSets.MAX_ATTEMPTS


def test_waits_longer_each_time_an_update_is_throttled() -> None:
    api = FakeAwsWaf()
    api.throttle = 2
    pauses: list[int] = []

    aws_waf(api, pauses).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], [])

    assert pauses == [1000, 2000]
    assert api.addresses(V4_ID) == ["203.0.113.9/32"]

    api.throttle = 3

    expect_aws_failure(
        lambda: aws_waf(api).apply(EdgeSet(), [EdgeEntry("203.0.113.10")], []),
        "AWS WAF answered with HTTP 400: ThrottlingException: Rate exceeded",
    )


def test_waits_with_usleep_by_default() -> None:
    api = FakeAwsWaf()
    api.throttle = 1
    ip_sets = AwsWafIpSets(
        api,
        KEY,
        SECRET,
        "us-east-1",
        ipv4_set_name="shieldon-v4",
        ipv4_set_id=V4_ID,
        retry_millis=1,
    )

    ip_sets.apply(EdgeSet(), [EdgeEntry("203.0.113.9")], [])

    assert api.addresses(V4_ID) == ["203.0.113.9/32"]


def test_refuses_to_fill_a_set_past_its_10000_addresses() -> None:
    api = FakeAwsWaf()
    api.sets[V4_ID]["Addresses"] = [f"{IPv4Address(0x08000000 + i)}/32" for i in range(1, 10_001)]

    expect_aws_failure(
        lambda: aws_waf(api).apply(EdgeSet(), [EdgeEntry("203.0.113.9")], []),
        "AWS WAF can hold 10000 entries here and 10001 are wanted; lower max_entries.",
    )
    assert UPDATE not in api.actions()


def test_works_with_cloudfront_and_temporary_credentials() -> None:
    api = FakeAwsWaf("CLOUDFRONT")
    ip_sets = AwsWafIpSets(
        api,
        KEY,
        SECRET,
        "us-east-1",
        AwsWafScope.CLOUD_FRONT,
        ipv6_set_name="shieldon-v6",
        ipv6_set_id=V6_ID,
        session_token="FwoGZXIvYXdzEJr-session",  # noqa: S106 - a test token
    )

    ip_sets.apply(ip_sets.read(), [EdgeEntry("2001:db8::1")], [])

    assert api.addresses(V6_ID) == ["2001:db8::1/128"]
    assert json.loads(api.requests[0].body)["Scope"] == "CLOUDFRONT"
    assert api.requests[0].headers["X-Amz-Security-Token"] == "FwoGZXIvYXdzEJr-session"
    assert (
        "SignedHeaders=content-type;host;x-amz-date;x-amz-security-token;x-amz-target,"
        in api.requests[0].headers["Authorization"]
    )


def test_syncs_the_ip_sets_with_the_sites_permanent_bans_end_to_end() -> None:
    clock = FrozenClock(1_765_000_000)
    rules = InMemoryRuleRepository(clock)
    rules.save(Rule.deny("1.1.1.1", Reason.MANUAL_BAN, clock.now()))
    rules.save(Rule.deny("2606:4700::1", Reason.MANUAL_BAN, clock.now()))
    rules.save(Rule.deny("2.2.2.2", Reason.SECONDLY_LIMIT, clock.now() - timedelta(hours=1)))
    api = FakeAwsWaf()
    api.sets[V4_ID]["Addresses"] = ["2.2.2.2/32", "3.3.3.3/32"]
    sync = EdgeSync(DesiredBlocklist(rules), {"aws": aws_waf(api)})

    assert sync.run(dry_run=True)["aws"].summary() == (
        "aws (AWS WAF): dry run, would add 2 and remove 1, 1 unchanged"
    )
    assert UPDATE not in api.actions()

    assert sync.run()["aws"].summary() == "aws (AWS WAF): 2 added, 1 removed, 1 unchanged"
    assert api.addresses(V4_ID) == ["2.2.2.2/32", "1.1.1.1/32"]
    assert api.addresses(V6_ID) == ["2606:4700::1/128"]

    rules.delete("2606:4700::1")

    assert sync.run()["aws"].summary() == "aws (AWS WAF): 0 added, 1 removed, 2 unchanged"
    assert api.addresses(V6_ID) == []


def test_files_a_hand_made_ipv4_mapped_item_of_the_ipv6_set_apart_from_the_ipv4_ban() -> None:
    clock = FrozenClock(1_765_000_000)
    rules = InMemoryRuleRepository(clock)
    rules.save(Rule.deny("1.1.1.1", Reason.MANUAL_BAN, clock.now()))
    api = FakeAwsWaf()
    api.sets[V6_ID]["Addresses"] = ["::ffff:1.1.1.1/128", "2001:db8::/48"]
    ip_sets = aws_waf(api)

    assert cidrs(ip_sets.read()) == ["2001:db8::/48"]
    assert ip_sets.read().duplicates() == ["ipv6 ::ffff:1.1.1.1/128"]

    sync = EdgeSync(DesiredBlocklist(rules), {"aws": ip_sets})

    assert sync.run()["aws"].summary() == (
        "aws (AWS WAF): 1 added, 2 removed, 0 unchanged; 1 duplicate items"
    )
    assert api.addresses(V4_ID) == ["1.1.1.1/32"]
    assert api.addresses(V6_ID) == []
    assert ip_sets.read().duplicates() == []


def test_holds_ipv4_and_ipv6_but_neither_without_its_set_nor_slash_0() -> None:
    both = aws_waf(FakeAwsWaf())
    v4 = aws_waf(FakeAwsWaf(), ipv6=False)

    assert both.normalize(EdgeEntry("2001:db8::1")) is not None
    assert v4.normalize(EdgeEntry("2001:db8::1")) is None
    assert v4.normalize(EdgeEntry("1.0.0.0/1")) is not None
    assert v4.normalize(EdgeEntry("0.0.0.0/0")) is None
    assert both.provider() == "AWS WAF"
    assert both.batch_size() == 10_000


def test_reports_awss_errors_with_the_secrets_redacted() -> None:
    http = ScriptedEdgeHttp(
        lambda method, url: EdgeResponse(
            403,
            json.dumps(
                {
                    "__type": "AccessDeniedException",
                    "Message": f"key {SECRET} and token session-secret-1 refused",
                }
            ),
        )
    )

    expect_aws_failure(
        lambda: aws_waf(http, session_token="session-secret-1").read(),  # noqa: S106
        "AWS WAF answered with HTTP 403: AccessDeniedException: key [redacted] and token"
        " [redacted] refused",
    )


_NO_SET = "AWS WAF gave an unexpected answer: an IP set without addresses or lock token."


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        pytest.param(EdgeResponse(200, "<html>"), "AWS WAF answered with HTTP 200.", id="not JSON"),
        pytest.param(
            EdgeResponse(500, '{"__type": 42}'),
            "AWS WAF answered with HTTP 500.",
            id="error without a type",
        ),
        pytest.param(
            EdgeResponse(
                400, "", {"x-amzn-errortype": "WAFNonexistentItemException:http://internal"}
            ),
            "AWS WAF answered with HTTP 400: WAFNonexistentItemException",
            id="error type in the header",
        ),
        pytest.param(
            EdgeResponse(200, '{"IPSet": {"IPAddressVersion": "IPV4", "Addresses": []}}'),
            _NO_SET,
            id="no lock token",
        ),
        pytest.param(
            EdgeResponse(
                200,
                '{"IPSet": {"IPAddressVersion": "IPV4", "Addresses": {"a": "1.1.1.1/32"}},'
                ' "LockToken": "t"}',
            ),
            _NO_SET,
            id="addresses not a list",
        ),
        pytest.param(
            EdgeResponse(
                200,
                '{"IPSet": {"IPAddressVersion": "IPV4", "Addresses": [42]}, "LockToken": "t"}',
            ),
            _NO_SET,
            id="address not a string",
        ),
        pytest.param(
            EdgeResponse(
                200, '{"IPSet": {"IPAddressVersion": "IPV6", "Addresses": []}, "LockToken": "t"}'
            ),
            "AWS WAF gave an unexpected answer: the ipv4 IP set is not an IPV4 set; give each"
            " address version its own set.",
            id="wrong version",
        ),
        pytest.param(
            EdgeResponse(
                200,
                '{"IPSet": {"IPAddressVersion": "IPV4", "Addresses": ["nope"]}, "LockToken": "t"}',
            ),
            "AWS WAF gave an unexpected answer: an address that cannot be read.",
            id="unreadable address",
        ),
    ],
)
def test_refuses_answers_it_does_not_understand(answer: EdgeResponse, message: str) -> None:
    http = ScriptedEdgeHttp(lambda method, url: answer)

    expect_aws_failure(lambda: aws_waf(http).read(), message)


def test_refuses_an_update_answer_without_the_next_lock_token() -> None:
    answers = iter(
        [
            EdgeResponse(
                200, '{"IPSet": {"IPAddressVersion": "IPV6", "Addresses": []}, "LockToken": "t"}'
            ),
            EdgeResponse(200, "{}"),
        ]
    )
    http = ScriptedEdgeHttp(lambda method, url: next(answers))

    expect_aws_failure(
        lambda: aws_waf(http).apply(EdgeSet(), [EdgeEntry("2001:db8::1")], []),
        "AWS WAF gave an unexpected answer: no lock token after the update.",
    )


def test_reaches_a_govcloud_region_at_its_amazonaws_com_endpoint() -> None:
    api = FakeAwsWaf(region="us-gov-west-1")
    ip_sets = AwsWafIpSets(
        api, KEY, SECRET, "us-gov-west-1", ipv4_set_name="shieldon-v4", ipv4_set_id=V4_ID
    )

    assert ip_sets.read().version("ipv4") == api.sets[V4_ID]["LockToken"]
    assert api.requests[0].url == "https://wafv2.us-gov-west-1.amazonaws.com/"


R = AwsWafScope.REGIONAL


@pytest.mark.parametrize(
    ("args", "key"),
    [
        pytest.param(
            ("eu-west-1", AwsWafScope.CLOUD_FRONT, "a", V4_ID),
            "aws_region",
            id="CloudFront elsewhere",
        ),
        pytest.param(("cn-north-1", R, "a", V4_ID), "aws_region", id="China Region"),
        pytest.param(("us-isob-east-1", R, "a", V4_ID), "aws_region", id="isolated Region"),
        pytest.param(("us-east-1",), "aws_ipv4_set_name", id="no set"),
        pytest.param(("us-east-1", R, "shieldon-v4"), "aws_ipv4_set_id", id="name without id"),
        pytest.param(
            ("us-east-1", R, None, None, None, V6_ID), "aws_ipv6_set_name", id="id without name"
        ),
        pytest.param(("us-east-1", R, "shieldon bans", V4_ID), "aws_ipv4_set_name", id="bad name"),
        pytest.param(("us-east-1", R, "a", V4_ID.upper()), "aws_ipv4_set_id", id="upper-case id"),
        pytest.param(
            ("us-east-1", R, "a", V4_ID, None, None, None, FrozenClock(0), 0),
            "aws_batch_size",
            id="batch of zero",
        ),
        pytest.param(
            ("us-east-1", R, "a", V4_ID, None, None, None, FrozenClock(0), 10, -1),
            "aws_batch_size",
            id="negative wait",
        ),
    ],
)
def test_refuses_malformed_settings_without_quoting_a_secret(
    args: tuple[object, ...], key: str
) -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        AwsWafIpSets(FakeAwsWaf(), KEY, SECRET, *args)  # type: ignore[arg-type]

    assert raised.value.key == key
    assert SECRET not in str(raised.value)


def test_keeps_the_secret_key_out_of_var_dump_and_serialize() -> None:
    ip_sets = aws_waf(FakeAwsWaf(), session_token="session-secret-1")  # noqa: S106
    shown = repr(ip_sets) + repr([getattr(ip_sets, name, None) for name in AwsWafIpSets.__slots__])

    assert SECRET not in shown
    assert "session-secret-1" not in shown
    assert "[redacted]" in shown

    with pytest.raises(TypeError):
        pickle.dumps(ip_sets)
