"""PlainPhpSetupTest.php: the front controller without a framework, wired as the docs show it.

Only the database (an in-memory SQLite connection) and the clock differ.
"""

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from tests.fakes.fake_captcha import FakeCaptcha

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.clock.frozen_clock import FrozenClock
from shieldon.enums.action import Action
from shieldon.enums.rule_type import RuleType
from shieldon.firewall import Firewall
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.inspection.visitor import Visitor
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema


@dataclass
class Setup:
    clock: FrozenClock
    rules: SqlRuleRepository
    pipeline: InspectionPipeline
    firewall: Firewall
    visitor: Visitor


@pytest.fixture
def setup() -> Iterator[Setup]:
    clock = FrozenClock(1_700_000_000)
    connection = sqlite3.connect(":memory:")
    db = Database(connection)
    SqlSchema(db).create()

    rules = SqlRuleRepository(db, clock)
    counters = SqlCounterStore(db, clock)

    pipeline = InspectionPipeline(
        [
            IpRule(allow=["127.0.0.1"]),
            RuleListRule(rules, clock),
            UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
            FrequencyFilter(counters, clock, per_second=5, per_minute=60),
        ]
    )

    firewall = Firewall(
        pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600), clock=clock
    )

    visitor = VisitorFactory().from_server_params(
        {
            "REMOTE_ADDR": "192.0.2.10",
            "HTTP_USER_AGENT": "Mozilla/5.0",
            "REQUEST_METHOD": "GET",
            "REQUEST_URI": "/",
        }
    )

    yield Setup(clock, rules, pipeline, firewall, visitor)
    connection.close()


def test_lets_a_visitor_through_until_a_limit_trips_then_keeps_them_challenged(
    setup: Setup,
) -> None:
    for _ in range(5):
        assert setup.firewall.inspect(setup.visitor).is_allowed()

    verdict = setup.firewall.inspect(setup.visitor)

    assert verdict.action is Action.CHALLENGE
    assert verdict.visible_context() == {"retry_after": 3600}
    rule = setup.rules.find("192.0.2.10")
    assert rule is not None
    assert rule.type is RuleType.TEMPORARY_DENY

    # A minute later the filter window is over, but the ban is not.
    setup.clock.advance(60)

    assert setup.firewall.inspect(setup.visitor).action is Action.CHALLENGE


def test_lets_the_visitor_back_in_once_they_solve_the_challenge(setup: Setup) -> None:
    for _ in range(6):
        setup.firewall.inspect(setup.visitor)

    ResolveChallenge(setup.rules, setup.pipeline)(setup.visitor, FakeCaptcha(), {"answer": "human"})

    assert setup.firewall.inspect(setup.visitor).is_allowed()


def test_denies_a_listed_crawler_and_never_challenges_the_allowed_address(setup: Setup) -> None:
    factory = VisitorFactory()

    crawler = factory.from_server_params(
        {"REMOTE_ADDR": "192.0.2.11", "HTTP_USER_AGENT": "Mozilla/5.0 (compatible; AhrefsBot/7.0)"}
    )
    local = factory.from_server_params({"REMOTE_ADDR": "127.0.0.1"})

    assert setup.firewall.inspect(crawler).action is Action.DENY

    for _ in range(10):
        assert setup.firewall.inspect(local).is_allowed()
