# 告警通知

[全部文档](README.md)

Shieldon 会在封禁某个地址时向你发送通知：支持 Slack、Discord 或 Telegram，使用标准库的 HTTP 客户端发送，无需额外安装包。本页介绍如何配置通知渠道、测试发送、选择触发事件、防洪泛保护、在响应之后发送告警，以及自定义渠道。

## 配置通知渠道 {#setting-up-the-channels}

将 Webhook URL 和 Bot Token 保存在你的配置或环境变量中，并据此构建通知渠道。`AlertChannels.from_settings()` 会忽略设置为空或缺失的渠道：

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

接着将告警接入防火墙的事件：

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

要检查渠道是否可用，请发送一条测试消息。`channels.send()` 会返回每个渠道的失败信息，送达时则为 `None`；失败信息会说明服务商的响应内容或哪个设置项格式有误：

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## 事件 {#events}

`kinds` 列出了会触发告警的事件，可以传入 `AlertKind` 成员或其值：

| 类型 | 触发时机 |
|---|---|
| `ban_escalated` | 临时封禁升级为永久封禁（[封禁升级](how-it-works.md#bans)）。 |
| `temporary_ban` | 被质询的访客受到临时封禁；在流量较大的站点上会较为频繁。 |
| `manual_ban` | `BanIp` 封禁了某个地址。 |
| `honeypot_ban` | 客户端请求了[诱饵 URL](honeypot.md)并被封禁。 |
| `probe_ban` | 客户端持续探测[扫描器常尝试的路径](scanner-probes.md)并被封禁；在任何公开站点上都会比较频繁。 |
| `stage_ban` | 你的[自定义阶段](extending.md#asking-for-a-ban)拒绝了访客并请求封禁。 |

默认只启用 `ban_escalated`。如果你希望让管理员修改该列表，运行时设置 `notifications.events` 保存的也是同一份列表。

## 告警发送机制 {#how-alerts-are-sent}

- **在请求期间发送。** `SendBanAlerts` 在触发封禁的请求中运行，且绝不会向该请求抛出异常：某个渠道失败不会影响其他渠道，失败信息会交给 `report` 可调用对象 `(exception, channel) -> None`（默认为 `shieldon.alerts` logger）。请记录 `AlertLog.describe(exception)` 而不是异常本身，前者绝不会包含 URL 或 Token。发送失败不会重试。
- **防洪泛保护。** 使用 `AlertThrottle` 时，每个时间窗口内每种类型只发送一条告警，默认窗口为 10 分钟。之后的封禁会被计数，并在时间窗口结束后发送一条汇总消息，说明期间新增了多少次封禁（"example.com: 37 more temporary bans during this period"）。该汇总会随后续时间窗口中的第一条告警一并发送；如果希望在没有后续封禁时也能发送汇总，请在定时任务中至少每个窗口调用一次 `alerts.flush()`，且该 `alerts` 必须以相同方式构建（相同的存储、`window`、`scope` 和 `kinds`）。时间窗口按时钟对齐（10:00、10:10……），而非从第一次封禁开始计算。计数保存在计数器存储中，因此共享该存储的所有 Worker 和服务器共用同一个限流额度。
- **等待时间。** 启用限流后，每次封禁在每个渠道上最多发送两条消息，因此触发封禁的请求最坏情况下需要等待约 2 × 渠道数 × 客户端超时时间。请将超时时间设得短一些，或在响应之后发送告警（见下文）。
- **密钥安全。** Webhook URL 和 Bot Token 绝不会出现在发送器抛出或报告的内容中，也不会出现在它们的 `repr()` 中，而且发送器拒绝被 pickle 序列化：发送器将它们保存在 `shieldon.alerts.secret.Secret` 中。
- **启动时检查设置。** 当 URL、Token 或 chat id 格式有误时，发送器的构造函数会抛出 `InvalidAlertSetting`（一种 `ValueError`，其 `key` 指明对应的设置项）。`AlertChannels.from_settings()` 会捕获该异常：该渠道会被忽略，错误交给它的 `report` 可调用对象，其他渠道照常工作。`AlertComposer`、`AlertThrottle` 和 `SendBanAlerts` 会针对超出范围的值有意抛出该异常，这样拼写错误绝不会被悄悄替换掉：请在启动时一次性构建它们。
- **消息文案。** `AlertComposer` 以英文撰写消息，并带上你的站点名称和时区；传入 `messages=` 即可用其他语言撰写（`AlertComposer.MESSAGES` 列出了所有键），对于复数形式超过两种的语言，还需传入 `plural=`。所有渠道的消息均为纯文本格式。

## 在响应之后发送告警 {#sending-alerts-after-the-response}

如果完全不想让访客等待渠道响应，可以用 `DeferredAlerts` 暂存封禁事件，在响应发出之后再发送对应的告警：

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` 会发送目前已暂存的所有事件的告警，可以在任意线程中调用，每条只发送一次。调用它的 Worker 会一直处于忙碌状态，直到告警发送完毕。

## Telegram {#telegram}

通过 @BotFather 创建一个 Bot，将其添加到群组或频道（或直接与它发起私聊），然后使用该聊天的数字 ID（群组和频道以 `-100...` 开头）或公开频道的 `@name`。`telegram_api_base` 可用于指向你自己的 Bot API 服务器。Telegram 无法禁止消息中的提及提醒，因此如果你的站点名称中包含 `@username`，该成员将会收到提醒；Discord 则不会提醒任何人。

## 其他渠道 {#other-channels}

渠道可以是任何具有 `send(alert)` 方法的对象（即 `AlertSender` 约定）；如需添加渠道，请自行构建渠道集合：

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

对于其他自定义需求，每次封禁都会派发可监听的事件；请参阅[事件](actions.md#events)及 [fail2ban](fail2ban.md) 示例。

## 另请参阅 {#see-also}

- [封禁、放行与清理](actions.md#events)：各类事件。
- [在多台服务器上运行](several-servers.md)：限流计数所使用的共享计数器存储。
