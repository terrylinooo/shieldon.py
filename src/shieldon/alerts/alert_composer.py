"""Writes the alerts about the firewall's bans."""

import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timezone, tzinfo
from types import MappingProxyType
from typing import Final, final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from shieldon.alerts.alert import Alert
from shieldon.alerts.invalid_alert_setting import InvalidAlertSetting
from shieldon.alerts.suppressed import Suppressed
from shieldon.enums.alert_kind import AlertKind
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned

type Messages = Mapping[str, str]
# Picks the form of a "summary.<kind>" message for the count, given the
# message with its forms ("one|many"), the count and the message's key.
type Plural = Callable[[str, int, str], str]


@final
class AlertComposer:
    """Writes the alerts about the firewall's bans: in English, or in the messages you give it.

    ``MESSAGES`` lists every key: "subject.ban_escalated",
    "intro.manual_ban", "reason" and so on, with ":app" for the site's name
    and ":ip" for the address. "summary.<kind>" (for each ban kind) has
    ":count", written "one|many" when the plural differs; for a language
    with other plural forms (Russian has three, Arabic six), pass
    ``plural``, which picks the form for the count. The labels of the
    details ("ip", "reason", "time", "from", "site"...) should differ from
    one another; when two come out the same, the second has its English
    label added in brackets (and its key, if that is taken too), so no line
    is lost.
    """

    # The English messages.
    MESSAGES: Final[Messages] = MappingProxyType(
        {
            "subject.ban_escalated": ":app: :ip is now banned for good",
            "subject.temporary_ban": ":app: :ip is banned for a while",
            "subject.manual_ban": ":app: :ip was banned by an administrator",
            "subject.honeypot_ban": ":app: :ip requested a decoy URL and is banned",
            "subject.probe_ban": ":app: :ip kept probing for paths scanners try and is banned",
            "subject.stage_ban": ":app: :ip is banned by an inspection stage",
            "intro.ban_escalated": (
                "A temporarily banned visitor kept sending requests in quick succession,"
                " so the ban became permanent. It stays until you lift it."
            ),
            "intro.temporary_ban": (
                "A visitor tripped a filter. They are challenged until the ban expires"
                " or they solve the CAPTCHA."
            ),
            "intro.manual_ban": "An administrator banned this address.",
            "intro.honeypot_ban": (
                "A client requested one of the decoy URLs hidden in your scripts, which no"
                " person follows, so it was banned. The firewall log shows which one."
            ),
            "intro.probe_ban": (
                "A client kept requesting paths vulnerability scanners try (such as /.env or"
                " /wp-login.php) that no route of your app answers, so it was banned."
                " The firewall log shows which paths."
            ),
            "intro.stage_ban": (
                "A stage of the inspection pipeline denied this address and asked for a ban."
                " The firewall log shows the stage's reason."
            ),
            "summary.ban_escalated": (
                ":app: :count more ban made permanent during this period"
                "|:app: :count more bans made permanent during this period"
            ),
            "summary.temporary_ban": (
                ":app: :count more temporary ban during this period"
                "|:app: :count more temporary bans during this period"
            ),
            "summary.manual_ban": (
                ":app: :count more manual ban during this period"
                "|:app: :count more manual bans during this period"
            ),
            "summary.honeypot_ban": (
                ":app: :count more decoy URL ban during this period"
                "|:app: :count more decoy URL bans during this period"
            ),
            "summary.probe_ban": (
                ":app: :count more scanner probe ban during this period"
                "|:app: :count more scanner probe bans during this period"
            ),
            "summary.stage_ban": (
                ":app: :count more stage ban during this period"
                "|:app: :count more stage bans during this period"
            ),
            "summary_intro": (
                "Only the first alert of a kind in each period is sent, so a flood of bans"
                " does not flood this channel. These were held back; the firewall logs list"
                " every one."
            ),
            "test.subject": ":app: test alert",
            "test.intro": "Shieldon alerts reach this channel. Nothing was banned.",
            "ip": "IP address",
            "reason": "Reason",
            "attempts": "Requests in a row",
            "expires": "Expires",
            "never": "Never",
            "time": "Time",
            "from": "From",
            "until": "Until",
            "site": "Site",
        }
    )

    __slots__ = ("_messages", "_plural", "_site", "_timezone", "_url")

    def __init__(
        self,
        site: str = "",
        timezone: tzinfo | str = UTC,
        messages: Messages | Callable[[], Messages] | None = None,
        url: str = "",
        plural: Plural | None = None,
    ) -> None:
        """Raise InvalidAlertSetting when ``timezone`` is not a known time zone.

        - ``site``: your site's name or URL, to tell sites apart in a shared
          channel.
        - ``timezone``: the zone the times are written in, a ``tzinfo`` or an
          IANA name ("UTC" in any case needs no time zone database). Strict
          on purpose: pass a constant, or validate a zone that comes from a
          user's settings first.
        - ``messages``: messages to use instead of the English ones, by key
          (see above); missing keys stay English. A callable is called once
          per alert, when it is written, not before, for translations that
          are not loaded yet when the composer is built.
        - ``url``: your site's address, shown after its name in the "site"
          detail ("Shop (https://shop.example)") but not in the subject, so
          sites with the same name can be told apart.
        - ``plural``: picks the form of a "summary.<kind>" message for the
          count; None takes the first form for 1 and the second for any
          other count, as English does.
        """
        self._site = site
        self._messages = {} if messages is None else messages
        self._url = url
        self._plural = plural
        self._timezone = timezone if isinstance(timezone, tzinfo) else _zone(timezone)

    def for_ban(self, event: IpBanned | BanEscalated) -> Alert:
        messages = self._current_messages()
        kind = AlertKind.from_event(event)

        if isinstance(event, BanEscalated):
            ip = event.visitor.ip

            return self._alert(
                messages,
                kind,
                ip,
                {
                    "ip": ip,
                    "reason": event.reason.value,
                    "attempts": str(event.attempts),
                    "expires": self._message(messages, "never"),
                    "time": self._time(event.occurred_at),
                },
            )

        rule = event.rule

        return self._alert(
            messages,
            kind,
            rule.ip,
            {
                "ip": rule.ip,
                "reason": rule.reason.value,
                "expires": self._message(messages, "never")
                if rule.expires_at is None
                else self._time(rule.expires_at),
                "time": self._time(rule.created_at),
            },
        )

    def summary(self, suppressed: Suppressed) -> Alert:
        messages = self._current_messages()
        subject = self._plural_form(messages, f"summary.{suppressed.kind.value}", suppressed.count)

        return self._write(
            messages,
            suppressed.kind,
            self._replace(subject, {"count": str(suppressed.count)}),
            self._message(messages, "summary_intro"),
            {"from": self._time(suppressed.from_), "until": self._time(suppressed.until)},
        )

    def test(self, now: datetime) -> Alert:
        messages = self._current_messages()

        return self._write(
            messages,
            None,
            self._message(messages, "test.subject"),
            self._message(messages, "test.intro"),
            {"time": self._time(now)},
        )

    def _current_messages(self) -> Messages:
        """The messages for one alert: a callable is called once per alert.

        So every part of it comes from the same answer.
        """
        return self._messages() if callable(self._messages) else self._messages

    def _alert(
        self, messages: Messages, kind: AlertKind, ip: str, details: dict[str, str]
    ) -> Alert:
        return self._write(
            messages,
            kind,
            self._message(messages, f"subject.{kind.value}", {"ip": ip}),
            self._message(messages, f"intro.{kind.value}", {"ip": ip}),
            details,
            ip,
        )

    def _write(
        self,
        messages: Messages,
        kind: AlertKind | None,
        subject: str,
        intro: str,
        details: dict[str, str],
        ip: str | None = None,
    ) -> Alert:
        """``details``: values by message key."""
        if not self._url:
            site = self._site
        elif not self._site:
            site = self._url
        else:
            site = f"{self._site} ({self._url})"

        if site:
            details["site"] = site

        labelled: dict[str, str] = {}

        for key, value in details.items():
            label = self._message(messages, key)

            # Two labels that come out the same keep both lines: the English
            # label, then the key as often as needed, tell them apart.
            if label in labelled:
                label += f" ({self.MESSAGES[key]})"

            while label in labelled:
                label += f" ({key})"

            labelled[label] = value

        return Alert(kind, subject, intro, labelled, ip)

    def _message(
        self, messages: Messages, key: str, replace: Mapping[str, str] | None = None
    ) -> str:
        return self._replace(_raw(messages, key), replace or {})

    def _plural_form(self, messages: Messages, key: str, count: int) -> str:
        """The form of the message ``key`` for ``count``, before its placeholders are replaced."""
        message = _raw(messages, key)

        if self._plural is not None:
            return self._plural(message, count, key)

        forms = message.split("|")

        return forms[0] if count == 1 or len(forms) == 1 else forms[1]

    def _replace(self, text: str, replace: Mapping[str, str]) -> str:
        pairs = {":app": self._site or "Shieldon"}

        for name, value in replace.items():
            pairs[f":{name}"] = value

        return _strtr(text, pairs)

    def _time(self, time: datetime) -> str:
        local = time.astimezone(self._timezone)

        return f"{local.strftime('%Y-%m-%d %H:%M:%S')} {_abbreviation(local)}"


def _abbreviation(local: datetime) -> str:
    """PHP's ``T``: the zone's abbreviation, or "+08:00" for an offset zone.

    A ``datetime.timezone`` given no name of its own calls itself
    "UTC+08:00", where PHP writes "+08:00"; UTC itself stays "UTC".
    """
    name = local.strftime("%Z")
    zone, offset = local.tzinfo, local.utcoffset()

    if isinstance(zone, timezone) and offset and name == timezone(offset).tzname(None):
        return name.removeprefix("UTC")

    return name


def _zone(name: str) -> tzinfo:
    # PHP reads "UTC" in any case; datetime.UTC needs no time zone database,
    # which Windows and slim images lack without the tzdata package.
    if name.upper() == "UTC":
        return UTC

    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        msg = f'The alert time zone "{name}" is not a known time zone.'
        raise InvalidAlertSetting(msg, "timezone") from None


def _raw(messages: Messages, key: str) -> str:
    """The message ``key``, before its placeholders are replaced."""
    message = messages.get(key)

    return message if message is not None else AlertComposer.MESSAGES[key]


def _strtr(text: str, pairs: Mapping[str, str]) -> str:
    """PHP's ``strtr()`` with pairs: the longest key first, and nothing replaced twice.

    The keys are never empty: each starts with ":".
    """
    keys = sorted(pairs, key=len, reverse=True)
    pattern = re.compile("|".join(re.escape(key) for key in keys))

    return pattern.sub(lambda match: pairs[match.group(0)], text)
