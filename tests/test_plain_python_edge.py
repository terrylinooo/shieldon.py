"""PlainPhpEdgeTest.php: the edge firewall sync without a framework, wired as the docs show it.

``edge_example()`` is the docs' cron script; only the HTTP client (one
that answers as Cloudflare), the database (an in-memory SQLite connection)
and the clock differ.
"""

import os
import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from datetime import timedelta
from io import StringIO
from typing import final

import pytest
from tests.fakes.fake_cloudflare import ACCOUNT, LIST, TOKEN, FakeCloudflare

from shieldon.clock.frozen_clock import FrozenClock
from shieldon.contracts.http_client import HttpClient
from shieldon.contracts.rule_repository import RuleRepository
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.enums.reason import Reason
from shieldon.http_client.message import HttpRequest, HttpResponse
from shieldon.rules.rule import Rule
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

ENV = (
    "SHIELDON_CLOUDFLARE_API_TOKEN",
    "SHIELDON_CLOUDFLARE_ACCOUNT_ID",
    "SHIELDON_CLOUDFLARE_LIST_ID",
)


def edge_example(
    rules: RuleRepository,
    client: HttpClient,
    argv: Sequence[str],
    config: Mapping[str, list[str]],
) -> str:
    """The docs' cron script, printing to a string. ``client`` stands for UrllibClient()."""
    out = StringIO()
    http = UrllibEdgeHttp(client)

    sync = EdgeSync(
        DesiredBlocklist(
            rules,
            # Never pushed: your own servers and load balancers, and the list IpRule allows.
            EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config["ip_allow"]),
            max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
        ),
        EdgeProviders.from_settings(
            http,
            {
                "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN") or None,
                "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID") or None,
                "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID") or None,
            },
        ),
    )

    # python shieldon_edge.py --dry-run shows the difference and changes nothing.
    for result in sync.run(dry_run="--dry-run" in argv).values():
        print(result.summary(), file=out)

    return out.getvalue()


@final
class CloudflareClient:
    """An HttpClient that hands each request to FakeCloudflare."""

    def __init__(self, cloudflare: FakeCloudflare) -> None:
        self._cloudflare = cloudflare

    def send(self, request: HttpRequest) -> HttpResponse:
        answer = self._cloudflare.send(
            "Cloudflare",
            request.method,
            request.url,
            dict(request.headers),
            request.body.decode(),
        )

        return HttpResponse(answer.status, tuple(answer.headers.items()), answer.body.encode())


CONFIG = {"ip_allow": ["127.0.0.1", "5.5.5.5"]}


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(1_765_000_000)


@pytest.fixture
def rules(clock: FrozenClock) -> Iterator[SqlRuleRepository]:
    connection = sqlite3.connect(":memory:")
    db = Database(connection)
    SqlSchema(db).create()
    yield SqlRuleRepository(db, clock)
    connection.close()


@pytest.fixture
def cloudflare(monkeypatch: pytest.MonkeyPatch) -> FakeCloudflare:
    monkeypatch.setenv("SHIELDON_CLOUDFLARE_API_TOKEN", TOKEN)
    monkeypatch.setenv("SHIELDON_CLOUDFLARE_ACCOUNT_ID", ACCOUNT)
    monkeypatch.setenv("SHIELDON_CLOUDFLARE_LIST_ID", LIST)
    api = FakeCloudflare()
    api.pending_polls = 0
    return api


def test_pushes_the_permanent_bans_to_cloudflare_leaving_out_the_protected_ones(
    rules: SqlRuleRepository, clock: FrozenClock, cloudflare: FakeCloudflare
) -> None:
    now = clock.now()
    rules.save(Rule.deny("1.1.1.1", Reason.MANUAL_BAN, now))
    rules.save(Rule.deny("8.8.8.8", Reason.SECONDLY_LIMIT, now - timedelta(minutes=1)))
    rules.save(Rule.deny("198.51.100.10", Reason.MANUAL_BAN, now))
    rules.save(Rule.deny("5.5.5.5", Reason.MANUAL_BAN, now))
    rules.save(Rule.temporary_deny("9.9.9.9", Reason.SECONDLY_LIMIT, now, now + timedelta(hours=1)))
    cloudflare.seed(["4.4.4.4"])
    client = CloudflareClient(cloudflare)

    dry = edge_example(rules, client, ["shieldon_edge.py", "--dry-run"], CONFIG)

    assert dry == (
        "cloudflare (Cloudflare): dry run, would add 2 and remove 1, 0 unchanged;"
        " left out: 1 reserved, 1 allowed\n"
    )
    assert cloudflare.ips() == ["4.4.4.4"]

    run = edge_example(rules, client, ["shieldon_edge.py"], CONFIG)

    assert run == (
        "cloudflare (Cloudflare): 2 added, 1 removed, 0 unchanged;"
        " left out: 1 reserved, 1 allowed\n"
    )
    assert cloudflare.ips() == ["1.1.1.1", "8.8.8.8"]


def test_reports_a_failure_with_the_token_redacted_and_pushes_nothing_without_settings(
    rules: SqlRuleRepository,
    clock: FrozenClock,
    cloudflare: FakeCloudflare,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rules.save(Rule.deny("1.1.1.1", Reason.MANUAL_BAN, clock.now()))
    monkeypatch.setenv("SHIELDON_CLOUDFLARE_API_TOKEN", "wrong-token")
    client = CloudflareClient(cloudflare)

    assert edge_example(rules, client, ["shieldon_edge.py"], CONFIG) == (
        "cloudflare (Cloudflare): 0 added, 0 removed, 0 unchanged; failed: Cloudflare answered"
        " with HTTP 403: 10000 Authentication error\n"
    )

    for name in ENV:
        monkeypatch.delenv(name)

    assert edge_example(rules, client, ["shieldon_edge.py"], CONFIG) == ""
    assert len(cloudflare.requests) == 1
