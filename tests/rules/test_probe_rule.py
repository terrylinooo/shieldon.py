import re
from typing import Any

import pytest

from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot import TrustedBot
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.probes.probe_catalogue import ProbeCatalogue

CATALOGUE = ProbeCatalogue(
    {"dotfiles": ["**/.env", "**/.git/"], "server_info": ["/info.php"]},
    ["/docs/.env"],
)


def probe_visitor(
    path: str, headers: dict[str, str] | None = None, user_agent: str = "curl/8.5"
) -> Visitor:
    return Visitor("203.0.113.7", user_agent, headers or {}, path=path)


def verdict_of(stage: ProbeRule, visitor: Visitor) -> Verdict:
    verdict = stage.inspect(visitor)
    assert verdict is not None
    return verdict


class AppRoutesList:
    """The app's routes as a list of the paths they answer."""

    def __init__(self, *paths: str) -> None:
        self.paths = paths
        self.asked = 0

    def answering(self, visitor: Visitor) -> str | None:
        self.asked += 1
        return visitor.normalized_path if visitor.normalized_path in self.paths else None


def test_describes_itself_as_a_rule_that_denies_and_asks_for_bans_checked_in_memory() -> None:
    stage = ProbeRule.describe()

    assert stage.id == "probes"
    assert stage.name == "Scanner probes"
    assert stage.kind is StageKind.RULE
    assert stage.verdicts == (Action.DENY,)
    assert stage.cost is StageCost.MEMORY
    assert stage.bans
    assert stage.settings == ("probes.",)


def test_denies_a_probe_and_asks_for_a_ban_of_a_day_at_the_third_within_10_minutes() -> None:
    verdict = verdict_of(ProbeRule(CATALOGUE), probe_visitor("/laravel/%2eENV"))

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.SCAN_PROBE
    assert verdict.detail == "/laravel/.env (dotfiles: **/.env)"
    assert verdict.ban == BanRequest(86400, 3, 600)


@pytest.mark.parametrize(
    ("seconds", "after", "window", "ban"),
    [
        pytest.param(3600, 1, 600, BanRequest.for_seconds(3600), id="at the first, for an hour"),
        pytest.param(
            None,
            5,
            60,
            BanRequest.for_good().waiting_for(5, 60),
            id="at the fifth in a minute, for good",
        ),
    ],
)
def test_asks_for_the_ban_it_is_set_to(
    seconds: int | None, after: int, window: int, ban: BanRequest
) -> None:
    stage = ProbeRule(CATALOGUE, seconds, after, window)

    assert verdict_of(stage, probe_visitor("/.git/config")).ban == ban


@pytest.mark.parametrize("path", ["/", "/about", "/environment", "/docs/.env", "/info.php/x"])
def test_lets_through_what_is_no_probe_or_one_an_exception_covers(path: str) -> None:
    assert ProbeRule(CATALOGUE).inspect(probe_visitor(path)) is None


def test_lets_the_apps_own_route_win_asking_it_only_of_a_probe() -> None:
    routes = AppRoutesList("/info.php")
    stage = ProbeRule(CATALOGUE, routes=routes)

    assert stage.inspect(probe_visitor("/info.php")) is None
    assert stage.inspect(probe_visitor("/about")) is None
    assert stage.inspect(probe_visitor("/docs/.env")) is None
    assert routes.asked == 1
    assert verdict_of(stage, probe_visitor("/.env")).reason is Reason.SCAN_PROBE
    assert routes.asked == 2


def test_denies_without_a_ban_what_a_browser_fetched_for_another_site_unless_set_to_ban_it() -> (
    None
):
    embedded = probe_visitor(
        "/.env",
        {"sec-fetch-site": "cross-site", "sec-fetch-dest": "image", "sec-fetch-mode": "no-cors"},
        "Mozilla/5.0",
    )
    verdict = verdict_of(ProbeRule(CATALOGUE), embedded)

    assert verdict.action is Action.DENY
    assert verdict.ban is None
    assert verdict.detail == (
        "/.env (dotfiles: **/.env), Sec-Fetch-Site cross-site, Sec-Fetch-Dest image, "
        "Sec-Fetch-Mode no-cors: a browser's request, not banned"
    )
    assert verdict_of(ProbeRule(CATALOGUE, ban_cross_site=True), embedded).ban == BanRequest(
        86400, 3, 600
    )


def test_bans_a_client_claiming_to_be_a_trusted_crawler_for_10_minutes_at_most() -> None:
    stage = ProbeRule(CATALOGUE, crawlers=TrustedBot.defaults())
    verdict = verdict_of(
        stage, probe_visitor("/.env", user_agent="Mozilla/5.0 (compatible; Googlebot/2.1)")
    )

    assert verdict.detail == "/.env (dotfiles: **/.env), claims google unverified"
    assert verdict.ban == BanRequest(600, 3, 600)


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        pytest.param(
            [0], "between 1 and 3153600000 seconds (None for good), 0 given", id="no time"
        ),
        pytest.param([3600, 0], "between 1 and 100 requests, 0 given", id="no request"),
        pytest.param([3600, 101], "between 1 and 100 requests, 101 given", id="too many requests"),
        pytest.param(
            [3600, 3, 0],
            "A ban that waits for 3 requests needs a window of between 1 and 86400 seconds, "
            "0 given.",
            id="no window",
        ),
        pytest.param(
            [3600, 3, 86401], "between 1 and 86400 seconds, 86401 given", id="a window over a day"
        ),
    ],
)
def test_refuses_ban_settings_out_of_range(arguments: list[Any], message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        ProbeRule(CATALOGUE, *arguments)
