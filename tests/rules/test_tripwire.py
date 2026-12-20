import pytest

from shieldon.enums.action import Action
from shieldon.enums.reason import Reason
from shieldon.inspection.ban_request import BanRequest
from shieldon.inspection.rules.trusted_bot import TrustedBot
from shieldon.inspection.tripwire import Tripwire
from shieldon.inspection.visitor import Visitor


def wire_visitor(headers: dict[str, str] | None = None, user_agent: str = "Mozilla/5.0") -> Visitor:
    return Visitor("203.0.113.7", user_agent, headers or {}, path="/.env")


# What a browser sends for each way a page on another site can make it request a URL.
CROSS_SITE_REQUESTS = [
    pytest.param(
        {"sec-fetch-site": "cross-site", "sec-fetch-dest": "image", "sec-fetch-mode": "no-cors"},
        id="an <img> on another site",
    ),
    pytest.param(
        {
            "sec-fetch-site": "cross-site",
            "sec-fetch-dest": "document",
            "sec-fetch-mode": "navigate",
        },
        id="a link followed from another site",
    ),
    pytest.param(
        {
            "sec-fetch-site": "cross-site",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "no-cors",
            "sec-purpose": "prefetch",
        },
        id="a prefetch from another site",
    ),
    pytest.param(
        {"sec-fetch-site": "same-site", "sec-fetch-dest": "empty", "sec-fetch-mode": "cors"},
        id="fetch() from a sibling subdomain",
    ),
    pytest.param({"sec-fetch-site": "cross-site"}, id="a scanner forging cross-site alone"),
    pytest.param({"sec-fetch-site": " Cross-Site "}, id="in another letter case"),
]


@pytest.mark.parametrize("headers", CROSS_SITE_REQUESTS)
def test_denies_without_a_ban_a_request_a_browser_made_for_another_site_while_the_toggle_is_off(
    headers: dict[str, str],
) -> None:
    verdict = Tripwire(BanRequest.for_seconds(3600)).trip(
        wire_visitor(headers), Reason.SCAN_PROBE, "/.env"
    )

    assert verdict.action is Action.DENY
    assert verdict.reason is Reason.SCAN_PROBE
    assert verdict.ban is None
    assert (verdict.detail or "").endswith(": a browser's request, not banned")
    assert not Tripwire.bannable(wire_visitor(headers))


@pytest.mark.parametrize("headers", CROSS_SITE_REQUESTS)
def test_bans_a_request_made_for_another_site_whatever_its_other_headers_while_the_toggle_is_on(
    headers: dict[str, str],
) -> None:
    verdict = Tripwire(BanRequest.for_seconds(3600), ban_cross_site=True).trip(
        wire_visitor(headers), Reason.SCAN_PROBE, "/.env"
    )

    assert verdict.detail == "/.env"
    assert verdict.ban == BanRequest.for_seconds(3600)
    assert Tripwire.bannable(wire_visitor(headers), True)


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param(
            {
                "sec-fetch-site": "same-origin",
                "sec-fetch-dest": "image",
                "sec-fetch-mode": "no-cors",
            },
            id="an <img> in a comment on the site",
        ),
        pytest.param(
            {"sec-fetch-site": "none", "sec-fetch-dest": "document", "sec-fetch-mode": "navigate"},
            id="a link opened from a mail",
        ),
        pytest.param({"sec-purpose": "prefetch"}, id="a prefetch without Sec-Fetch headers"),
        pytest.param({"sec-fetch-dest": "script"}, id="a destination alone"),
    ],
)
def test_changes_nothing_else_with_the_toggle_on_what_the_sites_own_pages_make_stays_unbanned(
    headers: dict[str, str],
) -> None:
    assert not Tripwire.bannable(wire_visitor(headers), True)


@pytest.mark.parametrize("toggle", [pytest.param(False, id="off"), pytest.param(True, id="on")])
def test_bans_a_scanner_and_the_sites_own_script_either_way(toggle: bool) -> None:
    script = {"sec-fetch-site": "same-origin", "sec-fetch-dest": "empty", "sec-fetch-mode": "cors"}

    assert Tripwire.bannable(wire_visitor(), toggle)
    assert Tripwire.bannable(wire_visitor(script), toggle)


def test_keeps_the_wait_of_the_ban_for_a_claimed_crawler_shortening_only_its_length() -> None:
    wire = Tripwire(BanRequest.for_good().waiting_for(3, 600), TrustedBot.defaults())
    verdict = wire.trip(
        wire_visitor(user_agent="Mozilla/5.0 (compatible; Googlebot/2.1)"),
        Reason.SCAN_PROBE,
        "/.env (dotfiles: **/.env)",
    )

    assert verdict.detail == "/.env (dotfiles: **/.env), claims google unverified"
    assert verdict.ban == BanRequest(Tripwire.CLAIMED_CRAWLER_SECONDS, 3, 600)
    assert len(wire.crawlers) == len(TrustedBot.defaults())


def test_refuses_a_crawler_that_is_not_a_trusted_bot() -> None:
    message = (
        "^Trusted crawlers must be shieldon.inspection.rules.trusted_bot.TrustedBot instances.$"
    )

    with pytest.raises(ValueError, match=message):
        Tripwire(BanRequest.for_seconds(60), ["google"])  # type: ignore[list-item]


def test_shows_a_header_sent_blank_as_sent() -> None:
    verdict = Tripwire(BanRequest.for_seconds(60)).trip(
        wire_visitor({"sec-fetch-site": "", "sec-fetch-dest": "image"}), Reason.SCAN_PROBE, "/x"
    )

    assert verdict.detail == (
        "/x, Sec-Fetch-Site , Sec-Fetch-Dest image, Sec-Fetch-Mode -: a browser's request, "
        "not banned"
    )


def test_exposes_its_settings_read_only() -> None:
    wire = Tripwire(BanRequest.for_seconds(60), TrustedBot.defaults(), ban_cross_site=True)

    assert wire.ban == BanRequest.for_seconds(60)
    assert wire.ban_cross_site

    with pytest.raises(AttributeError):
        wire.ban = BanRequest.for_good()  # type: ignore[misc]
    with pytest.raises(AttributeError):
        wire.ban_cross_site = False  # type: ignore[misc]
    with pytest.raises(AttributeError):
        wire.crawlers = ()  # type: ignore[misc]
