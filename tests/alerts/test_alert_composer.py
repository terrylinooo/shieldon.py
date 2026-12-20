"""AlertComposerTest.php."""

# The Chinese messages use the full-width colon, as Chinese text does.
# ruff: noqa: RUF001

from datetime import UTC, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.alerts.suppressed import Suppressed
from shieldon.clock.timestamp import Timestamp
from shieldon.enums.alert_kind import AlertKind
from shieldon.enums.reason import Reason
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned
from shieldon.inspection.visitor import Visitor
from shieldon.rules.rule import Rule


def escalated(at: int = 1_700_000_000) -> BanEscalated:
    return BanEscalated(Visitor("192.0.2.1"), Reason.SECONDLY_LIMIT, 10, Timestamp.at(at))


def test_writes_an_escalated_ban() -> None:
    alert = AlertComposer("example.com", "Asia/Taipei").for_ban(escalated())

    assert alert.kind is AlertKind.BAN_ESCALATED
    assert alert.ip == "192.0.2.1"
    assert alert.subject == "example.com: 192.0.2.1 is now banned for good"
    assert list(alert.details.items()) == [
        ("IP address", "192.0.2.1"),
        ("Reason", "secondly_limit"),
        ("Requests in a row", "10"),
        ("Expires", "Never"),
        ("Time", "2023-11-15 06:13:20 CST"),
        ("Site", "example.com"),
    ]


def test_writes_temporary_and_manual_bans() -> None:
    composer = AlertComposer(timezone=UTC)
    now = Timestamp.at(1_700_000_000)

    temporary = composer.for_ban(
        IpBanned(
            Rule.temporary_deny(
                "192.0.2.2", Reason.MINUTELY_LIMIT, now, Timestamp.at(1_700_003_600)
            ),
            manual=False,
        )
    )
    manual = composer.for_ban(IpBanned(Rule.deny("192.0.2.3", Reason.MANUAL_BAN, now), manual=True))

    assert temporary.kind is AlertKind.TEMPORARY_BAN
    assert temporary.subject == "Shieldon: 192.0.2.2 is banned for a while"
    assert list(temporary.details.items()) == [
        ("IP address", "192.0.2.2"),
        ("Reason", "minutely_limit"),
        ("Expires", "2023-11-14 23:13:20 UTC"),
        ("Time", "2023-11-14 22:13:20 UTC"),
    ]
    assert manual.kind is AlertKind.MANUAL_BAN
    assert manual.subject == "Shieldon: 192.0.2.3 was banned by an administrator"
    assert manual.details["Expires"] == "Never"


def test_writes_the_ban_of_a_client_that_requested_a_decoy_url() -> None:
    now = Timestamp.at(1_700_000_000)
    alert = AlertComposer(timezone="UTC").for_ban(
        IpBanned(
            Rule.deny("192.0.2.4", Reason.HONEYPOT, now, Timestamp.at(1_700_086_400)),
            manual=False,
        )
    )

    assert alert.kind is AlertKind.HONEYPOT_BAN
    assert alert.subject == "Shieldon: 192.0.2.4 requested a decoy URL and is banned"
    assert "decoy URLs hidden in your scripts" in alert.intro
    assert list(alert.details.items()) == [
        ("IP address", "192.0.2.4"),
        ("Reason", "honeypot"),
        ("Expires", "2023-11-15 22:13:20 UTC"),
        ("Time", "2023-11-14 22:13:20 UTC"),
    ]


def test_writes_the_ban_of_a_client_that_kept_probing_for_paths_scanners_try() -> None:
    now = Timestamp.at(1_700_000_000)
    alert = AlertComposer(timezone="UTC").for_ban(
        IpBanned(
            Rule.deny("192.0.2.5", Reason.SCAN_PROBE, now, Timestamp.at(1_700_086_400)),
            manual=False,
        )
    )

    assert alert.kind is AlertKind.PROBE_BAN
    assert alert.subject == "Shieldon: 192.0.2.5 kept probing for paths scanners try and is banned"
    assert "/.env or /wp-login.php" in alert.intro
    assert alert.details["Reason"] == "scan_probe"


@pytest.mark.parametrize(
    ("kind", "count", "subject"),
    [
        (AlertKind.BAN_ESCALATED, 1, "Shieldon: 1 more ban made permanent during this period"),
        (AlertKind.BAN_ESCALATED, 5, "Shieldon: 5 more bans made permanent during this period"),
        (AlertKind.TEMPORARY_BAN, 2, "Shieldon: 2 more temporary bans during this period"),
        (AlertKind.MANUAL_BAN, 3, "Shieldon: 3 more manual bans during this period"),
        (AlertKind.HONEYPOT_BAN, 1, "Shieldon: 1 more decoy URL ban during this period"),
        (AlertKind.HONEYPOT_BAN, 4, "Shieldon: 4 more decoy URL bans during this period"),
        (AlertKind.PROBE_BAN, 1, "Shieldon: 1 more scanner probe ban during this period"),
        (AlertKind.PROBE_BAN, 6, "Shieldon: 6 more scanner probe bans during this period"),
        (AlertKind.STAGE_BAN, 2, "Shieldon: 2 more stage bans during this period"),
    ],
)
def test_writes_the_summary_of_held_back_alerts(kind: AlertKind, count: int, subject: str) -> None:
    alert = AlertComposer().summary(
        Suppressed(kind, count, Timestamp.at(1_700_000_400), Timestamp.at(1_700_001_000))
    )

    assert alert.kind is kind
    assert alert.subject == subject
    assert alert.ip is None
    assert list(alert.details.items()) == [
        ("From", "2023-11-14 22:20:00 UTC"),
        ("Until", "2023-11-14 22:30:00 UTC"),
    ]


@pytest.mark.parametrize("zone", ["Mars/Olympus_Mons", "", "../etc/passwd", "zone.tab"])
def test_refuses_an_unknown_time_zone_with_an_alert_setting_error(zone: str) -> None:
    with pytest.raises(InvalidAlertSetting) as caught:
        AlertComposer(timezone=zone)

    assert caught.value.key == "timezone"
    assert str(caught.value) == f'The alert time zone "{zone}" is not a known time zone.'
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


def test_asks_a_messages_closure_for_the_messages_once_per_alert_when_it_writes_one() -> None:
    calls = 0

    def messages() -> dict[str, str]:
        nonlocal calls
        calls += 1
        return {"test.subject": ":app：測試"}

    composer = AlertComposer("example.com", messages=messages)

    assert calls == 0

    alert = composer.test(Timestamp.at(1_700_000_000))

    assert calls == 1
    assert alert.subject == "example.com：測試"
    assert alert.intro == AlertComposer.MESSAGES["test.intro"]

    composer.for_ban(escalated())
    assert calls == 2

    now = Timestamp.at(1_700_000_000)
    composer.for_ban(IpBanned(Rule.deny("192.0.2.3", Reason.MANUAL_BAN, now), manual=True))
    assert calls == 3

    composer.summary(Suppressed(AlertKind.MANUAL_BAN, 2, Timestamp.at(0), Timestamp.at(600)))
    assert calls == 4


def test_keeps_every_detail_when_a_label_is_taken_even_with_its_english_one_added() -> None:
    alert = AlertComposer(
        messages={"ip": "X (Requests in a row)", "reason": "X", "attempts": "X"}
    ).for_ban(escalated())

    assert list(alert.details.items())[:3] == [
        ("X (Requests in a row)", "192.0.2.1"),
        ("X", "secondly_limit"),
        ("X (Requests in a row) (attempts)", "10"),
    ]


def test_has_no_summary_of_nothing() -> None:
    with pytest.raises(
        ValueError, match=r"^A summary counts at least one alert held back, 0 given\.$"
    ):
        Suppressed(
            AlertKind.MANUAL_BAN, 0, Timestamp.at(1_700_000_000), Timestamp.at(1_700_000_600)
        )


def test_keeps_every_detail_when_two_labels_are_worded_the_same() -> None:
    alert = AlertComposer("example.com", messages={"from": "Zeit", "until": "Zeit"}).summary(
        Suppressed(
            AlertKind.MANUAL_BAN, 2, Timestamp.at(1_700_000_400), Timestamp.at(1_700_000_600)
        )
    )

    assert list(alert.details.items()) == [
        ("Zeit", "2023-11-14 22:20:00 UTC"),
        ("Zeit (Until)", "2023-11-14 22:23:20 UTC"),
        ("Site", "example.com"),
    ]


def test_writes_a_test_alert() -> None:
    alert = AlertComposer("example.com").test(Timestamp.at(1_700_000_000))

    assert alert.kind is None
    assert alert.subject == "example.com: test alert"
    assert list(alert.details.items()) == [
        ("Time", "2023-11-14 22:13:20 UTC"),
        ("Site", "example.com"),
    ]


@pytest.mark.parametrize(
    ("site", "line", "subject"),
    [
        pytest.param("Shop", "Shop (https://shop.example)", "Shop: test alert", id="with a name"),
        pytest.param("", "https://shop.example", "Shieldon: test alert", id="without one"),
    ],
)
def test_adds_the_sites_address_to_its_line_not_to_the_subject(
    site: str, line: str, subject: str
) -> None:
    alert = AlertComposer(site, url="https://shop.example").test(Timestamp.at(1_700_000_000))

    assert alert.subject == subject
    assert alert.details["Site"] == line


def test_words_the_alerts_in_the_messages_it_is_given_keyed_as_the_laravel_translations_are() -> (
    None
):
    composer = AlertComposer(
        "範例網站",
        "Asia/Taipei",
        {
            "subject.ban_escalated": ":app：:ip 已永久封鎖",
            "intro.ban_escalated": ":ip 持續快速送出請求。",
            "summary.ban_escalated": ":app：這段期間另有 :count 次永久封鎖",
            "ip": "IP 位址",
            "never": "永不",
            "site": "網站",
        },
    )

    alert = composer.for_ban(escalated())
    one = composer.summary(
        Suppressed(AlertKind.BAN_ESCALATED, 1, Timestamp.at(0), Timestamp.at(600))
    )
    many = composer.summary(
        Suppressed(AlertKind.BAN_ESCALATED, 3, Timestamp.at(0), Timestamp.at(600))
    )

    assert alert.subject == "範例網站：192.0.2.1 已永久封鎖"
    assert alert.intro == "192.0.2.1 持續快速送出請求。"
    assert list(alert.details.items()) == [
        ("IP 位址", "192.0.2.1"),
        ("Reason", "secondly_limit"),
        ("Requests in a row", "10"),
        ("Expires", "永不"),
        ("Time", "2023-11-15 06:13:20 CST"),
        ("網站", "範例網站"),
    ]
    assert one.subject == "範例網站：這段期間另有 1 次永久封鎖"
    assert many.subject == "範例網站：這段期間另有 3 次永久封鎖"


def test_lets_the_plural_rule_of_the_messages_language_pick_a_summarys_form() -> None:
    asked: list[str] = []

    def plural(message: str, count: int, key: str) -> str:
        asked.append(key)
        forms = message.split("|")

        if count % 10 == 1 and count % 100 != 11:
            return forms[0]
        if 2 <= count % 10 <= 4 and (count % 100 < 10 or count % 100 >= 20):
            return forms[1]
        return forms[2]

    composer = AlertComposer(
        "Shop",
        "UTC",
        {
            "summary.manual_ban": (
                ":app: ещё :count блокировка"
                "|:app: ещё :count блокировки"
                "|:app: ещё :count блокировок"
            )
        },
        plural=plural,
    )

    def subject(count: int) -> str:
        return composer.summary(
            Suppressed(AlertKind.MANUAL_BAN, count, Timestamp.at(0), Timestamp.at(600))
        ).subject

    assert [subject(1), subject(3), subject(5), subject(21)] == [
        "Shop: ещё 1 блокировка",
        "Shop: ещё 3 блокировки",
        "Shop: ещё 5 блокировок",
        "Shop: ещё 21 блокировка",
    ]
    assert asked == ["summary.manual_ban"] * 4


def test_tells_the_kind_of_alert_a_ban_calls_for() -> None:
    now = Timestamp.at(1_700_000_000)
    hour_later = Timestamp.at(1_700_003_600)

    def banned(reason: Reason, *, manual: bool) -> AlertKind:
        return AlertKind.from_event(IpBanned(Rule.deny("192.0.2.1", reason, now), manual=manual))

    assert AlertKind.from_event(escalated()) is AlertKind.BAN_ESCALATED
    assert banned(Reason.MANUAL_BAN, manual=True) is AlertKind.MANUAL_BAN
    assert (
        AlertKind.from_event(
            IpBanned(
                Rule.temporary_deny("192.0.2.1", Reason.SECONDLY_LIMIT, now, hour_later),
                manual=False,
            )
        )
        is AlertKind.TEMPORARY_BAN
    )
    # A deny an app's stage asked for, with a reason of its own choosing.
    assert banned(Reason.SECONDLY_LIMIT, manual=False) is AlertKind.STAGE_BAN
    assert banned(Reason.HONEYPOT, manual=False) is AlertKind.HONEYPOT_BAN
    assert banned(Reason.SCAN_PROBE, manual=False) is AlertKind.PROBE_BAN
    assert banned(Reason.SCAN_PROBE, manual=True) is AlertKind.MANUAL_BAN
    # An administrator's ban stays one, whatever reason it carries.
    assert banned(Reason.HONEYPOT, manual=True) is AlertKind.MANUAL_BAN


# -- Python-only cases ---------------------------------------------------------


def test_takes_a_tzinfo_and_writes_times_in_it() -> None:
    alert = AlertComposer(timezone=ZoneInfo("Asia/Taipei")).test(
        datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC)
    )

    assert alert.details["Time"] == "2023-11-15 06:13:20 CST"


@pytest.mark.parametrize(
    ("zone", "time"),
    [
        (timezone(timedelta(hours=8)), "2023-11-15 06:13:20 +08:00"),
        (timezone(timedelta(hours=-5, minutes=-30)), "2023-11-14 16:43:20 -05:30"),
        (timezone(timedelta(0)), "2023-11-14 22:13:20 UTC"),
        (UTC, "2023-11-14 22:13:20 UTC"),
        # A zone given a name of its own keeps it.
        (timezone(timedelta(hours=8), "Taipei"), "2023-11-15 06:13:20 Taipei"),
    ],
)
def test_writes_an_offset_zone_as_php_writes_it(zone: timezone, time: str) -> None:
    # PHP: (new DateTimeZone('+08:00')) written with 'T' is "+08:00".
    alert = AlertComposer(timezone=zone).test(datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC))

    assert alert.details["Time"] == time


def test_writes_utc_without_a_time_zone_database(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_database(name: str) -> ZoneInfo:
        raise ZoneInfoNotFoundError(name)

    monkeypatch.setattr("shieldon.alerts.alert_composer.ZoneInfo", no_database)
    now = datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC)

    for composer in [AlertComposer(), AlertComposer(timezone="UTC"), AlertComposer(timezone="utc")]:
        assert composer.test(now).details["Time"] == "2023-11-14 22:13:20 UTC"

    with pytest.raises(InvalidAlertSetting):
        AlertComposer(timezone="Asia/Taipei")


def test_replaces_each_placeholder_once_the_longest_first() -> None:
    composer = AlertComposer(":ip", messages={"subject.ban_escalated": ":app :ip :ipx :count"})

    # ":app" becomes the site's name, which is not read again for ":ip".
    assert composer.for_ban(escalated()).subject == ":ip 192.0.2.1 192.0.2.1x :count"


def test_keeps_the_english_messages_read_only() -> None:
    with pytest.raises(TypeError):
        AlertComposer.MESSAGES["ip"] = "x"  # type: ignore[index]
