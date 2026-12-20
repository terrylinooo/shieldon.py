import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.honeypot.trap import Trap
from shieldon.honeypot.trap_file import TrapFile
from shieldon.honeypot.trap_set import TrapSet
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.trusted_bot import TrustedBot
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor

TRAP = "/checkout/paypal/capture/b81d04f6a2"
TRAPS = TrapSet(
    [
        Trap(
            "/api/v2/payments/apple-pay/validate-merchant/7f3a9c2e",
            "apple-pay",
            "paymentsApplePayValidateMerchant",
        ),
        Trap(TRAP, "paypal", "checkoutPaypalCapture"),
    ],
    datetime(2026, 12, 13, 8, tzinfo=UTC),
)
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


def trap_visitor(
    user_agent: str = "curl/8.5", headers: dict[str, str] | None = None, path: str = TRAP
) -> Visitor:
    return Visitor("203.0.113.7", user_agent, headers or {}, path=path)


def verdict_of(stage: HoneypotRule, visitor: Visitor) -> Verdict:
    verdict = stage.inspect(visitor)
    assert verdict is not None
    return verdict


def test_describes_itself_as_a_rule_that_denies_and_asks_for_bans_checked_in_memory() -> None:
    stage = HoneypotRule.describe()

    assert stage.id == "honeypot"
    assert stage.kind is StageKind.RULE
    assert stage.verdicts == (Action.DENY,)
    assert stage.cost is StageCost.MEMORY
    assert stage.bans
    assert stage.settings == ("honeypot.",)


def test_denies_a_request_for_a_trap_and_asks_for_a_ban_of_a_day() -> None:
    visitor = Visitor(
        "203.0.113.7", "curl/8.5", method="POST", path="/Checkout/PayPal/capture/b81d04f6a2/?x=1"
    )
    verdict = verdict_of(HoneypotRule(TRAPS), visitor)

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.HONEYPOT
    assert verdict.detail == TRAP
    assert verdict.context == {}
    assert verdict.ban == BanRequest(86400)
    assert verdict.visible_context() == {}


@pytest.mark.parametrize(
    "seconds", [pytest.param(3600, id="an hour"), pytest.param(None, id="for good")]
)
def test_asks_for_the_ban_it_is_set_to_or_one_for_good(seconds: int | None) -> None:
    assert verdict_of(HoneypotRule(TRAPS, seconds), trap_visitor()).ban == BanRequest(seconds)


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/checkout/paypal/capture",
        "/api/v2/payments/apple-pay/validate-merchant",
        TRAP + "/more",
    ],
)
def test_lets_every_other_request_through(path: str) -> None:
    assert HoneypotRule(TRAPS).inspect(trap_visitor(path=path)) is None


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({}, id="no Sec-Fetch headers, as scanners send"),
        pytest.param(
            {"sec-fetch-site": "same-origin", "sec-fetch-dest": "empty", "sec-fetch-mode": "cors"},
            id="fetch() from the site",
        ),
        pytest.param(
            {
                "sec-fetch-site": "same-origin",
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "same-origin",
            },
            id="fetch() with mode same-origin",
        ),
        pytest.param(
            {"sec-fetch-site": "none", "sec-fetch-dest": "empty", "sec-fetch-mode": "cors"},
            id="fetch() typed in the console of a new tab",
        ),
        pytest.param(
            {
                "sec-fetch-site": " Same-Origin ",
                "sec-fetch-dest": "EMPTY",
                "sec-fetch-mode": "CORS",
            },
            id="any letter case and spaces",
        ),
    ],
)
def test_bans_a_request_a_script_of_the_site_made_or_one_without_sec_fetch_headers(
    headers: dict[str, str],
) -> None:
    verdict = verdict_of(HoneypotRule(TRAPS), trap_visitor("Mozilla/5.0", headers))

    assert verdict.ban == BanRequest(86400)


def _says(site: str, dest: str, mode: str, purpose: str | None = None) -> str:
    said = f"Sec-Fetch-Site {site}, Sec-Fetch-Dest {dest}, Sec-Fetch-Mode {mode}"
    return said if purpose is None else f"{said}, Sec-Purpose {purpose}"


@pytest.mark.parametrize(
    ("headers", "says"),
    [
        pytest.param(
            {
                "sec-fetch-site": "cross-site",
                "sec-fetch-dest": "image",
                "sec-fetch-mode": "no-cors",
            },
            _says("cross-site", "image", "no-cors"),
            id="an <img> on another site",
        ),
        pytest.param(
            {
                "sec-fetch-site": "cross-site",
                "sec-fetch-dest": "document",
                "sec-fetch-mode": "navigate",
            },
            _says("cross-site", "document", "navigate"),
            id="a link followed from another site",
        ),
        pytest.param(
            {"sec-fetch-site": "same-site", "sec-fetch-dest": "empty", "sec-fetch-mode": "cors"},
            _says("same-site", "empty", "cors"),
            id="fetch() from a sibling subdomain",
        ),
        pytest.param(
            {
                "sec-fetch-site": "same-origin",
                "sec-fetch-dest": "image",
                "sec-fetch-mode": "no-cors",
            },
            _says("same-origin", "image", "no-cors"),
            id="an <img> in a comment on the site",
        ),
        pytest.param(
            {
                "sec-fetch-site": "same-origin",
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "no-cors",
            },
            _says("same-origin", "empty", "no-cors"),
            id="an <a ping> in a comment on the site",
        ),
        pytest.param(
            {
                "sec-fetch-site": "same-origin",
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "cors",
                "sec-purpose": "prefetch",
            },
            _says("same-origin", "empty", "cors", "prefetch"),
            id="a <link rel=prefetch> on the site",
        ),
        pytest.param(
            {"sec-purpose": "prefetch"},
            _says("-", "-", "-", "prefetch"),
            id="a prefetch without Sec-Fetch headers",
        ),
        pytest.param(
            {"sec-fetch-site": "none", "sec-fetch-dest": "document", "sec-fetch-mode": "navigate"},
            _says("none", "document", "navigate"),
            id="a link opened from a mail",
        ),
        pytest.param(
            {"sec-fetch-site": "same-origin", "sec-fetch-dest": "empty"},
            _says("same-origin", "empty", "-"),
            id="no mode",
        ),
        pytest.param(
            {"sec-fetch-dest": "script"}, _says("-", "script", "-"), id="a destination alone"
        ),
        pytest.param(
            {"sec-fetch-site": "cross-site"}, _says("cross-site", "-", "-"), id="a site alone"
        ),
        pytest.param({"sec-fetch-mode": "cors"}, _says("-", "-", "cors"), id="a mode alone"),
        # The trade-off: a scanner saying so escapes the ban, not the denial.
        pytest.param(
            {"sec-fetch-site": "cross-site"},
            _says("cross-site", "-", "-"),
            id="a scanner forging cross-site",
        ),
    ],
)
def test_denies_without_a_ban_what_a_browser_fetched_for_another_site_a_ping_or_a_prefetch(
    headers: dict[str, str], says: str
) -> None:
    verdict = verdict_of(HoneypotRule(TRAPS), trap_visitor("Mozilla/5.0", headers))

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.HONEYPOT
    assert verdict.ban is None
    assert verdict.detail == f"{TRAP}, {says}: a browser's request, not banned"


def test_bans_what_a_browser_fetched_for_another_site_once_set_to() -> None:
    embedded = trap_visitor(
        "Mozilla/5.0",
        {"sec-fetch-site": "cross-site", "sec-fetch-dest": "image", "sec-fetch-mode": "no-cors"},
    )
    sibling = trap_visitor(
        "Mozilla/5.0",
        {"sec-fetch-site": "same-site", "sec-fetch-dest": "empty", "sec-fetch-mode": "cors"},
    )
    comment = trap_visitor(
        "Mozilla/5.0",
        {"sec-fetch-site": "same-origin", "sec-fetch-dest": "image", "sec-fetch-mode": "no-cors"},
    )
    on = HoneypotRule(TRAPS, ban_cross_site=True)
    banned = verdict_of(on, embedded)

    assert verdict_of(HoneypotRule(TRAPS), embedded).ban is None
    assert banned.detail == TRAP
    assert banned.ban == BanRequest(86400)
    assert verdict_of(on, sibling).ban == BanRequest(86400)
    # A page of the site itself is not another site's.
    assert verdict_of(on, comment).ban is None


@pytest.mark.parametrize(
    ("seconds", "asked"),
    [
        pytest.param(86400, HoneypotRule.CLAIMED_CRAWLER_SECONDS, id="a day set"),
        pytest.param(None, HoneypotRule.CLAIMED_CRAWLER_SECONDS, id="for good set"),
        pytest.param(60, 60, id="less set"),
    ],
)
def test_bans_a_client_claiming_to_be_a_trusted_crawler_for_10_minutes_at_most(
    seconds: int | None, asked: int
) -> None:
    verdict = verdict_of(
        HoneypotRule(TRAPS, seconds, TrustedBot.defaults()), trap_visitor(GOOGLEBOT)
    )

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.HONEYPOT
    assert verdict.detail == f"{TRAP}, claims google unverified"
    assert verdict.ban == BanRequest(asked)


def test_exempts_no_crawler_unless_given_a_claimed_googlebot_is_banned_a_full_day() -> None:
    verdict = verdict_of(HoneypotRule(TRAPS), trap_visitor(GOOGLEBOT))

    assert verdict.detail == TRAP
    assert verdict.ban == BanRequest(86400)


def test_takes_the_crawlers_it_is_given_and_none_spares_no_one() -> None:
    stage = HoneypotRule(TRAPS, crawlers=[TrustedBot("uptime", ["UptimeBot"], ["uptime.example"])])
    nobody = HoneypotRule(TRAPS, crawlers=[])

    assert verdict_of(stage, trap_visitor("UptimeBot/1.0")).ban == BanRequest(600)
    assert verdict_of(stage, trap_visitor("Googlebot/2.1")).ban == BanRequest(86400)
    assert verdict_of(nobody, trap_visitor("Googlebot/2.1")).ban == BanRequest(86400)


def test_reads_the_trap_file_when_a_request_reaches_it_and_does_nothing_without_one(
    tmp_path: Path,
) -> None:
    path = tmp_path / "shieldon-honeypot.json"
    file = TrapFile(path)
    stage = HoneypotRule(file)

    assert stage.inspect(trap_visitor()) is None

    file.write(TRAPS)

    assert verdict_of(stage, trap_visitor()).reason is Reason.HONEYPOT

    path.write_text('{"version": 1', encoding="utf-8")

    assert stage.inspect(trap_visitor()) is None


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        pytest.param(
            [0], "between 1 and 3153600000 seconds (None for good), 0 given", id="no time"
        ),
        pytest.param([3_153_600_001], "between 1 and 3153600000", id="over a hundred years"),
        pytest.param(
            [86400, ["google"]],
            "must be shieldon.inspection.rules.trusted_bot.TrustedBot instances",
            id="a crawler name",
        ),
    ],
)
def test_refuses_a_ban_out_of_range_or_a_crawler_that_is_not_one(
    arguments: list[Any], message: str
) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        HoneypotRule(TRAPS, *arguments)


@pytest.mark.parametrize("seconds", [0, -5, 3_153_600_001])
def test_refuses_a_ban_request_out_of_range(seconds: int) -> None:
    message = f"A ban must last between 1 and 3153600000 seconds (None for good), {seconds} given."

    with pytest.raises(ValueError, match=re.escape(message)):
        BanRequest.for_seconds(seconds)


def test_makes_ban_requests_for_a_while_and_for_good() -> None:
    assert BanRequest.for_seconds(60).seconds == 60
    assert BanRequest.for_good().seconds is None
    assert BanRequest.for_seconds(60).after == 1
    assert BanRequest.for_seconds(60).within is None


def test_makes_a_ban_request_that_waits_for_several_requests_within_a_window() -> None:
    waiting = BanRequest.for_seconds(60).waiting_for(3, 600)
    longest = BanRequest.for_good().waiting_for(BanRequest.MAX_AFTER, BanRequest.MAX_WITHIN)

    assert (waiting.seconds, waiting.after, waiting.within) == (60, 3, 600)
    # A ban at the first request has no window to count in.
    assert BanRequest(60, 1, 600).within is None
    assert (longest.after, longest.within) == (100, 86400)


@pytest.mark.parametrize(
    ("after", "within", "message"),
    [
        pytest.param(
            0, 600, "A ban may wait for between 1 and 100 requests, 0 given.", id="no request"
        ),
        pytest.param(
            101, 600, "A ban may wait for between 1 and 100 requests, 101 given.", id="too many"
        ),
        pytest.param(
            3,
            None,
            "A ban that waits for 3 requests needs a window of between 1 and 86400 seconds, "
            "none given.",
            id="no window",
        ),
        pytest.param(
            3,
            0,
            "needs a window of between 1 and 86400 seconds, 0 given.",
            id="a window of nothing",
        ),
        pytest.param(
            2,
            86401,
            "needs a window of between 1 and 86400 seconds, 86401 given.",
            id="a window over a day",
        ),
    ],
)
def test_refuses_a_wait_out_of_range(after: int, within: int | None, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        BanRequest(60, after, within)
