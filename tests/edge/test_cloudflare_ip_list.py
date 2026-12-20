"""CloudflareIpListTest.php: a Cloudflare IP list through the Lists API."""

import json
import pickle
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from ipaddress import IPv4Address
from urllib.parse import urlsplit

import pytest
from tests.fakes import fake_cloudflare
from tests.fakes.fake_cloudflare import ACCOUNT, LIST, TOKEN, FakeCloudflare, md5, ok
from tests.fakes.scripted_edge_http import ScriptedEdgeHttp

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.contracts.edge_http import EdgeHttp
from shieldon.edge.cloudflare_ip_list import CloudflareIpList
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_entry import EdgeEntry
from shieldon.edge.edge_response import EdgeResponse
from shieldon.edge.edge_set import EdgeSet
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.edge_sync_failed import EdgeSyncFailed
from shieldon.edge.invalid_edge_setting import InvalidEdgeSetting
from shieldon.enums.reason import Reason
from shieldon.rules.rule import Rule
from shieldon.storage.in_memory_rule_repository import InMemoryRuleRepository


def cloudflare(
    http: EdgeHttp,
    pauses: list[int] | None = None,
    batch_size: int = 1000,
    max_polls: int = 120,
) -> CloudflareIpList:
    kept = [] if pauses is None else pauses

    return CloudflareIpList(
        http,
        ACCOUNT,
        LIST,
        TOKEN,
        batch_size=batch_size,
        max_polls=max_polls,
        pause=kept.append,
    )


def expect_edge_failure(run: Callable[[], object], message: str) -> None:
    """Expect ``run`` to raise EdgeSyncFailed with ``message``, without the token."""
    with pytest.raises(EdgeSyncFailed) as raised:
        run()

    assert str(raised.value) == message
    assert TOKEN not in str(raised.value)
    assert raised.value.provider == "Cloudflare"


def test_reads_every_page_of_the_list_at_most_500_items_a_page() -> None:
    api = FakeCloudflare()
    api.seed([str(IPv4Address(0x08000000 + i)) for i in range(1, 1101)])
    api.seed(["2606:4700:0000::0001", "9.9.9.0/24"])

    edge_set = cloudflare(api).read()

    assert edge_set.count() == 1102
    assert edge_set.has(EdgeEntry("2606:4700::1"))
    assert edge_set.ref(EdgeEntry("9.9.9.0/24")) == md5("9.9.9.0/24")
    assert [urlsplit(r.url).query for r in api.requests] == [
        "per_page=500",
        "per_page=500&cursor=500",
        "per_page=500&cursor=1000",
    ]
    assert api.requests[0].headers == {
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/json",
    }
    assert api.requests[0].body == ""


def test_removes_the_items_cloudflare_holds_twice_for_one_entry_so_a_hand_edit_converges() -> None:
    api = FakeCloudflare()
    api.pending_polls = 0
    api.seed(["8.8.8.8", "::ffff:8.8.8.8", "2606:4700::/64", "2606:4700::1/64"])
    ip_list = cloudflare(api)

    edge_set = ip_list.read()

    assert edge_set.count() == 2
    assert edge_set.ref(EdgeEntry("8.8.8.8")) == md5("8.8.8.8")
    assert edge_set.duplicates() == [md5("::ffff:8.8.8.8"), md5("2606:4700::1/64")]

    after = ip_list.apply(edge_set, [], [])

    assert api.ips() == ["8.8.8.8", "2606:4700::/64"]
    assert json.loads(api.requests[1].body) == {
        "items": [{"id": md5("::ffff:8.8.8.8")}, {"id": md5("2606:4700::1/64")}]
    }
    assert after.duplicates() == []


def test_removes_by_id_and_adds_with_a_comment_waiting_for_each_bulk_operation() -> None:
    api = FakeCloudflare()
    api.seed(["7.7.7.7", "6.6.6.6"])
    pauses: list[int] = []
    ip_list = cloudflare(api, pauses)
    current = ip_list.read()
    since = datetime(2026, 12, 1, 16, tzinfo=timezone(timedelta(hours=8)))

    after = ip_list.apply(
        current,
        [EdgeEntry("1.1.1.1", Reason.MANUAL_BAN, since), EdgeEntry("2606:4700::/48")],
        [EdgeEntry("7.7.7.7"), EdgeEntry("5.5.5.5")],
    )

    items = f"/accounts/{ACCOUNT}/rules/lists/{LIST}/items"
    operations = f"/accounts/{ACCOUNT}/rules/lists/bulk_operations/"

    assert api.ips() == ["6.6.6.6", "1.1.1.1", "2606:4700::/48"]
    assert api.items[md5("1.1.1.1")]["comment"] == "Shieldon: manual_ban since 2026-12-01T08:00:00Z"
    assert api.items[md5("2606:4700::/48")]["comment"] == "Shieldon"
    assert api.calls() == [
        "GET " + items,
        "DELETE " + items,
        "GET " + operations + f"{1:032x}",
        "GET " + operations + f"{1:032x}",
        "POST " + items,
        "GET " + operations + f"{2:032x}",
        "GET " + operations + f"{2:032x}",
    ]
    assert json.loads(api.requests[1].body) == {"items": [{"id": md5("7.7.7.7")}]}
    assert api.requests[1].headers["Content-Type"] == "application/json"
    assert pauses == [1000, 1000]
    assert [e.cidr for e in after.entries()] == ["6.6.6.6/32", "1.1.1.1/32", "2606:4700::/48"]


def test_sends_nothing_for_an_empty_batch_or_entries_it_holds_no_id_for() -> None:
    api = FakeCloudflare()

    after = cloudflare(api).apply(EdgeSet(), [], [EdgeEntry("7.7.7.7")])

    assert api.requests == []
    assert after.count() == 0


def test_syncs_a_list_with_the_sites_permanent_bans_end_to_end() -> None:
    clock = FrozenClock(1_765_000_000)
    rules = InMemoryRuleRepository(clock)
    rules.save(Rule.deny("1.1.1.1", Reason.MANUAL_BAN, clock.now()))
    rules.save(Rule.deny("2.2.2.2", Reason.SECONDLY_LIMIT, clock.now() - timedelta(hours=1)))
    api = FakeCloudflare()
    api.pending_polls = 0
    api.seed(["2.2.2.2", "3.3.3.3"])
    sync = EdgeSync(DesiredBlocklist(rules), {"cloudflare": cloudflare(api)})

    dry = sync.run(dry_run=True)["cloudflare"]
    requests = len(api.requests)

    assert dry.summary() == (
        "cloudflare (Cloudflare): dry run, would add 1 and remove 1, 1 unchanged"
    )
    assert api.ips() == ["2.2.2.2", "3.3.3.3"]
    assert {r.method for r in api.requests} == {"GET"}

    result = sync.run()["cloudflare"]

    assert result.summary() == "cloudflare (Cloudflare): 1 added, 1 removed, 1 unchanged"
    assert api.ips() == ["2.2.2.2", "1.1.1.1"]
    assert len(api.requests) > requests

    rules.delete("1.1.1.1")

    assert sync.run()["cloudflare"].summary() == (
        "cloudflare (Cloudflare): 0 added, 1 removed, 1 unchanged"
    )
    assert api.ips() == ["2.2.2.2"]


def test_reports_cloudflares_errors_with_the_token_redacted() -> None:
    http = ScriptedEdgeHttp(
        lambda method, url: fake_cloudflare.error(400, 10021, f"token {TOKEN} is not valid")
    )

    expect_edge_failure(
        lambda: cloudflare(http).read(),
        "Cloudflare answered with HTTP 400: 10021 token [redacted] is not valid",
    )


def test_reports_a_refused_token() -> None:
    ip_list = CloudflareIpList(FakeCloudflare(), ACCOUNT, LIST, "wrong-token")

    expect_edge_failure(
        ip_list.read, "Cloudflare answered with HTTP 403: 10000 Authentication error"
    )


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        pytest.param(
            EdgeResponse(502, "<html>Bad gateway</html>"),
            "Cloudflare answered with HTTP 502.",
            id="HTML error page",
        ),
        pytest.param(
            EdgeResponse(
                200, '{"success":false,"errors":[{"message":"no code"},"junk",{"code":1}]}'
            ),
            "Cloudflare answered with HTTP 200: no code",
            id="200 without success",
        ),
        pytest.param(
            EdgeResponse(200, '{"success":false,"errors":"bad"}'),
            "Cloudflare answered with HTTP 200.",
            id="errors not a list",
        ),
        pytest.param(
            EdgeResponse(200, '{"success":true,"result":null}'),
            "Cloudflare gave an unexpected answer: the list items are missing.",
            id="no result",
        ),
        pytest.param(
            ok([{"id": md5("a"), "asn": 13335}]),
            "Cloudflare gave an unexpected answer: an item without an IP address;"
            " the list must be an IP list of its own.",
            id="not an IP item",
        ),
        pytest.param(
            ok(["8.8.8.8"]),
            "Cloudflare gave an unexpected answer: an item without an IP address;"
            " the list must be an IP list of its own.",
            id="item not an object",
        ),
        pytest.param(
            ok([{"id": md5("a"), "ip": "not-an-ip"}]),
            "Cloudflare gave an unexpected answer: an item whose IP address cannot be read.",
            id="unreadable IP",
        ),
    ],
)
def test_refuses_answers_that_are_not_a_successful_api_result(
    answer: EdgeResponse, message: str
) -> None:
    http = ScriptedEdgeHttp(lambda method, url: answer)

    expect_edge_failure(lambda: cloudflare(http).read(), message)


def test_stops_when_cloudflare_hands_out_the_same_page_twice() -> None:
    http = ScriptedEdgeHttp(lambda method, url: ok([], {"cursors": {"after": "same"}}))

    expect_edge_failure(
        lambda: cloudflare(http).read(),
        "Cloudflare gave an unexpected answer: the same page of the list twice.",
    )
    assert len(http.requests) == 2


def test_stops_after_the_most_pages_any_account_can_hold() -> None:
    pages = iter(range(1, CloudflareIpList.MAX_PAGES + 2))
    http = ScriptedEdgeHttp(lambda method, url: ok([], {"cursors": {"after": f"p{next(pages)}"}}))

    expect_edge_failure(
        lambda: cloudflare(http).read(),
        "Cloudflare gave an unexpected answer: more than 1001 pages of list items.",
    )
    assert len(http.requests) == CloudflareIpList.MAX_PAGES


@pytest.mark.parametrize(
    ("statuses", "message", "polls"),
    [
        pytest.param(
            [{"status": "running"}, {"status": "failed", "error": "quota exceeded"}],
            "Cloudflare could not apply the change: quota exceeded",
            2,
            id="failed",
        ),
        pytest.param(
            [{"status": "failed"}],
            "Cloudflare could not apply the change.",
            1,
            id="failed without a reason",
        ),
        pytest.param(
            [{"status": "paused"}],
            "Cloudflare gave an unexpected answer: an unknown state of the change.",
            1,
            id="unknown status",
        ),
        pytest.param(
            [{}],
            "Cloudflare gave an unexpected answer: an unknown state of the change.",
            1,
            id="no status",
        ),
        pytest.param(
            [{"status": {"x": 1}}],
            "Cloudflare gave an unexpected answer: an unknown state of the change.",
            1,
            id="an object for a status",
        ),
        pytest.param(
            [{"status": ["pending"]}],
            "Cloudflare gave an unexpected answer: an unknown state of the change.",
            1,
            id="an array for a status",
        ),
        pytest.param(
            [],
            "Cloudflare was still applying the change after about 3 seconds;"
            " the next run picks up where it stands.",
            3,
            id="still pending",
        ),
    ],
)
def test_reports_a_bulk_operation_that_failed_is_unknown_or_stays_pending(
    statuses: list[dict[str, object]], message: str, polls: int
) -> None:
    answers = list(statuses)

    def answer(method: str, url: str) -> EdgeResponse:
        if method == "POST":
            return ok({"operation_id": "op-1"})

        return ok(answers.pop(0) if answers else {"status": "pending"})

    http = ScriptedEdgeHttp(answer)

    expect_edge_failure(
        lambda: cloudflare(http, [], max_polls=3).apply(EdgeSet(), [EdgeEntry("1.1.1.1")], []),
        message,
    )
    assert len(http.requests) == 1 + polls
    assert http.requests[-1].url.endswith("/rules/lists/bulk_operations/op-1")


@pytest.mark.parametrize(
    "result",
    [
        pytest.param({}, id="missing"),
        pytest.param({"operation_id": 42}, id="not a string"),
        pytest.param({"operation_id": "../../lists"}, id="a path"),
    ],
)
def test_refuses_a_change_without_a_usable_operation_id(result: dict[str, object]) -> None:
    http = ScriptedEdgeHttp(lambda method, url: ok(result))

    expect_edge_failure(
        lambda: cloudflare(http).apply(EdgeSet(), [EdgeEntry("1.1.1.1")], []),
        "Cloudflare gave an unexpected answer: no operation id for the change.",
    )
    assert len(http.requests) == 1


def test_waits_with_usleep_by_default() -> None:
    api = FakeCloudflare()
    ip_list = CloudflareIpList(api, ACCOUNT, LIST, TOKEN, poll_millis=1)

    ip_list.apply(EdgeSet(), [EdgeEntry("1.1.1.1")], [])

    assert api.ips() == ["1.1.1.1"]


@pytest.mark.parametrize(
    ("notation", "held"),
    [
        pytest.param("1.1.1.1", True, id="IPv4 address"),
        pytest.param("1.0.0.0/8", True, id="IPv4 /8"),
        pytest.param("0.0.0.0/7", False, id="IPv4 /7"),
        pytest.param("2606:4700::1", True, id="IPv6 address"),
        pytest.param("2600::/12", True, id="IPv6 /12"),
        pytest.param("2600::/11", False, id="IPv6 /11"),
    ],
)
def test_holds_the_ranges_a_cloudflare_ip_list_takes(notation: str, held: bool) -> None:
    ip_list = cloudflare(FakeCloudflare())
    entry = EdgeEntry(notation)

    assert ip_list.normalize(entry) is (entry if held else None)
    assert ip_list.provider() == "Cloudflare"
    assert ip_list.batch_size() == 1000


@pytest.mark.parametrize(
    ("args", "key"),
    [
        pytest.param(("not-an-id", LIST, TOKEN), "cloudflare_account_id", id="account id"),
        pytest.param((ACCOUNT, LIST.upper(), TOKEN), "cloudflare_list_id", id="upper-case list id"),
        pytest.param((ACCOUNT, LIST, "tok en"), "cloudflare_api_token", id="token with a space"),
        pytest.param((ACCOUNT, LIST, ""), "cloudflare_api_token", id="empty token"),
        pytest.param((ACCOUNT, LIST, TOKEN, 0), "cloudflare_batch_size", id="batch of zero"),
        pytest.param((ACCOUNT, LIST, TOKEN, 10_001), "cloudflare_batch_size", id="batch too large"),
        pytest.param(
            (ACCOUNT, LIST, TOKEN, 10, -1), "cloudflare_batch_size", id="negative interval"
        ),
        pytest.param((ACCOUNT, LIST, TOKEN, 10, 10, 0), "cloudflare_batch_size", id="no polls"),
    ],
)
def test_refuses_malformed_settings_without_quoting_the_token(
    args: tuple[object, ...], key: str
) -> None:
    with pytest.raises(InvalidEdgeSetting) as raised:
        CloudflareIpList(FakeCloudflare(), *args)  # type: ignore[arg-type]

    assert raised.value.key == key
    assert "tok en" not in str(raised.value)


def test_keeps_the_token_out_of_var_dump_and_serialize() -> None:
    ip_list = cloudflare(FakeCloudflare())

    assert TOKEN not in repr(ip_list)
    assert TOKEN not in repr(ip_list._token)
    assert "[redacted]" in repr(ip_list._token)

    with pytest.raises(TypeError):
        pickle.dumps(ip_list)
