# Alerts

[All documentation](README.md)

Shieldon tells you when it bans an address: on Slack, on Discord or on
Telegram, through the standard library's HTTP client, with no extra
package. This page covers setting up the channels, testing them, choosing
the events, the flood protection, sending alerts after the response, and
channels of your own.

## Setting up the channels

Keep the webhook URLs and the bot token in your configuration or the
environment, and build the channels from them. `AlertChannels.from_settings()`
leaves out a channel whose settings are empty or missing:

```python
import os

from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.urllib_webhook_poster import UrllibWebhookPoster
from shieldon.http_client.urllib_client import UrllibClient

# A short timeout: the request that caused the ban waits for the channels.
poster = UrllibWebhookPoster(UrllibClient(timeout=3))

channels = AlertChannels.from_settings(
    poster,
    {
        "slack_webhook_url": os.environ.get("SHIELDON_SLACK_WEBHOOK_URL"),
        "discord_webhook_url": os.environ.get("SHIELDON_DISCORD_WEBHOOK_URL"),
        "telegram_bot_token": os.environ.get("SHIELDON_TELEGRAM_BOT_TOKEN"),
        "telegram_chat_id": os.environ.get("SHIELDON_TELEGRAM_CHAT_ID"),
    },
)
print(channels.names())  # the channels built
```

Then wire the alerts into the firewall's events:

```python
from shieldon.actions.ban_ip import BanIp
from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.enums.alert_kind import AlertKind
from shieldon.events.visitor_blocked import VisitorBlocked

alerts = SendBanAlerts.throttled(
    channels,
    # One alert per kind every 10 minutes, then "N more bans during this period".
    AlertThrottle(counters, clock, window=600),
    AlertComposer(site="example.com", timezone="Asia/Taipei"),
    kinds=[AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN, AlertKind.MANUAL_BAN],
)


def log_blocked(event: VisitorBlocked) -> None:
    print("Shieldon blocked", event.visitor.ip)


events = EventDispatcher(alerts.listeners(), {VisitorBlocked: [log_blocked]})

firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
ban = BanIp(rules, clock, events)  # manual bans alert too
```

To check the channels, send a test message. `channels.send()` returns
each channel's failure, or `None` when it was delivered, saying what the
service answered or which setting is malformed:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## Events

`kinds` lists the events that send an alert. It takes `AlertKind` members
or their values:

| Kind | When |
|---|---|
| `ban_escalated` | A temporary ban became permanent ([escalation](how-it-works.md#bans)). |
| `temporary_ban` | A challenged visitor was banned for a while; frequent on a busy site. |
| `manual_ban` | `BanIp` banned an address. |
| `honeypot_ban` | A client requested a [decoy URL](honeypot.md) and was banned. |
| `probe_ban` | A client kept probing for [paths scanners try](scanner-probes.md) and was banned; frequent on any public site. |
| `stage_ban` | A [stage of your own](extending.md#asking-for-a-ban) denied a visitor and asked for a ban. |

The default is `ban_escalated` alone. The run-time setting
`notifications.events` holds the same list, should you let an
administrator change it.

## How alerts are sent

- **During the request.** `SendBanAlerts` runs in the request that
  caused the ban, and never raises into it: a channel that fails does
  not stop the others, and the failure goes to the `report` callable,
  `(exception, channel) -> None` (the `shieldon.alerts` logger by
  default). Log `AlertLog.describe(exception)`, which never quotes a URL
  or a token, rather than the exception itself. Nothing is retried.
- **Flood protection.** With an `AlertThrottle`, one alert of each kind
  goes out per window, 10 minutes by default. The bans after it are
  counted, and once the window is over, one summary says how many there
  were ("example.com: 37 more temporary bans during this period"). The
  summary goes out with the first alert of a later window; to send it
  even when no ban follows, call `alerts.flush()` from a scheduled job at
  least once per window, with `alerts` built the same way (the same
  store, `window`, `scope` and `kinds`). Windows follow the clock (10:00,
  10:10, ...), not the first ban. The count lives in the counter store,
  so every worker and server sharing it shares the limit.
- **Waiting.** With the throttle, a ban sends at most two messages per
  channel, so the request that caused it waits at worst about 2 x
  channels x the client's timeout. Keep the timeout short, or send the
  alerts after the response (below).
- **Secrets.** The webhook URLs and the bot token never appear in what
  the senders raise or report, nor in `repr()` of them, and pickling
  refuses them: the senders keep them in a `shieldon.alerts.secret.Secret`.
- **Settings checked at start-up.** A sender's constructor raises
  `InvalidAlertSetting` (a `ValueError` whose `key` names the setting)
  when its URL, token or chat id is malformed.
  `AlertChannels.from_settings()` catches that: the channel is left out,
  the error goes to its `report` callable, and the other channels carry
  on. `AlertComposer`, `AlertThrottle` and `SendBanAlerts` raise it for a
  value out of bounds, on purpose, so a typo is never quietly replaced:
  build them once, at start-up.
- **Wording.** `AlertComposer` writes the messages in English, with your
  site's name and time zone; pass `messages=` to word them in another
  language (`AlertComposer.MESSAGES` lists every key), and `plural=` for
  a language with more than two plural forms. They are plain text
  everywhere.

## Sending alerts after the response

To keep the visitor from waiting for the channels at all, hold the ban
events with `DeferredAlerts` and send their alerts once the response is
out:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` sends the alerts of every event held so far, from any thread,
once. The worker that calls it stays busy until they are sent.

## Telegram

Create a bot with @BotFather, add it to the group or channel (or start a
chat with it), and use the chat's numeric id (`-100...` for groups and
channels) or a public channel's `@name`. `telegram_api_base` points at
your own Bot API server. Telegram cannot keep a message from pinging, so
an `@username` in your site's name notifies that member; Discord pings no
one.

## Other channels

A channel is any object with `send(alert)` (the `AlertSender`
contract); build the channels yourself to add one:

```python
from shieldon.alerts.alert import Alert
from shieldon.alerts.slack_webhook_sender import SlackWebhookSender


class LogSender:
    """Writes each alert to the application's log."""

    def send(self, alert: Alert) -> None:
        print(alert.subject, alert.intro, dict(alert.details))


channels = AlertChannels(
    {
        "log": LogSender(),
        "slack": SlackWebhookSender(poster, "https://hooks.slack.com/services/T000/B000/XXXX"),
    }
)
```

For anything else, every ban dispatches an event you can listen to; see
[Events](actions.md#events) and the [fail2ban](fail2ban.md) example.

## See also

- [Bans, allows and the clean-up](actions.md#events): the events.
- [Running on several servers](several-servers.md): the shared counter
  store the throttle counts in.
