# 警示通知

[所有文件](README.md)

Shieldon 會在封鎖位址時透過 Slack、Discord 或 Telegram 通知您，使用的是標準函式庫的 HTTP 用戶端，無需安裝任何額外套件。本頁說明如何設定通知管道、測試管道、選擇通知事件、大量通知防護機制、在回應送出後才發送警示，以及自訂通知管道。

## 設定通知管道 {#setting-up-the-channels}

請將 Webhook 網址與 Bot Token 放在您的設定或環境變數中，再以它們建立通知管道。`AlertChannels.from_settings()` 會略過設定值為空或缺少設定的管道：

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

接著將警示接上防火牆的事件：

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

若要檢查通知管道，請發送一則測試訊息。`channels.send()` 會回傳每個管道的失敗原因（成功送達時為 `None`），說明服務端回應了什麼，或是哪個設定格式有誤：

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## 事件 {#events}

`kinds` 列出會觸發警示的事件，可接受 `AlertKind` 成員或其值：

| 事件 | 觸發時機 |
|---|---|
| `ban_escalated` | 暫時封鎖升級為永久封鎖（[升級封鎖](how-it-works.md#bans)）。 |
| `temporary_ban` | 被要求驗證的訪客遭到暫時封鎖；在流量大的網站上會頻繁觸發。 |
| `manual_ban` | `BanIp` 封鎖了一個位址。 |
| `honeypot_ban` | 用戶端請求了[誘捕網址](honeypot.md)並遭到封鎖。 |
| `probe_ban` | 用戶端持續探測[掃描器嘗試的路徑](scanner-probes.md)並遭到封鎖；在任何公開網站上都會頻繁觸發。 |
| `stage_ban` | 您的[自訂階段](extending.md#asking-for-a-ban)拒絕了訪客並要求封鎖。 |

預設只有 `ban_escalated`。若您想讓管理員調整這份清單，執行期設定 `notifications.events` 保存的也是同一份清單。

## 警示發送機制 {#how-alerts-are-sent}

- **在請求期間發送。** `SendBanAlerts` 會在觸發封鎖的請求中執行，且絕不會將例外拋進該請求：某個管道失敗不會影響其他管道，失敗會交給 `report` 可呼叫物件 `(exception, channel) -> None` 處理（預設為 `shieldon.alerts` logger）。請記錄 `AlertLog.describe(exception)` 而非例外本身，因為前者絕不會引用網址或 Token。發送失敗不會重試。
- **大量通知防護。** 搭配 `AlertThrottle` 時，每個時間視窗內每種事件只會發送一則警示，預設視窗為 10 分鐘。之後發生的封鎖會被累計，並在時間視窗結束後以一則彙總通知說明共有多少次（「example.com: 37 more temporary bans during this period」）。彙總會隨著後續時間視窗的第一則警示一起送出；若要在沒有後續封鎖時也送出彙總，請在排程工作中以相同方式建立 `alerts`（相同的儲存區、`window`、`scope` 與 `kinds`），並在每個時間視窗內至少呼叫一次 `alerts.flush()`。時間視窗依時鐘劃分（10:00、10:10、...），而非從第一次封鎖開始計算。計數存放在計數器儲存區中，因此共用該儲存區的所有 worker 與伺服器都會共享同一份限制。
- **等待時間。** 搭配頻率限制時，每次封鎖在每個管道最多發送兩則訊息，因此觸發封鎖的請求最壞情況下約需等待 2 x 管道數 x 用戶端逾時時間。請將逾時時間設短，或在回應送出後才發送警示（見下方）。
- **機密保護。** Webhook 網址與 Bot Token 永遠不會出現在發送器拋出或回報的內容中，也不會出現在它們的 `repr()` 中，而且發送器拒絕被 pickle：發送器會將它們保存在 `shieldon.alerts.secret.Secret` 中。
- **啟動時檢查設定。** 當網址、Token 或 chat id 格式有誤時，發送器的建構子會引發 `InvalidAlertSetting`（一種 `ValueError`，其 `key` 指出是哪個設定）。`AlertChannels.from_settings()` 會攔截它：該管道會被略過，錯誤會交給其 `report` 可呼叫物件，其他管道則照常運作。`AlertComposer`、`AlertThrottle` 與 `SendBanAlerts` 遇到超出範圍的值時會刻意引發此例外，以免打錯字的值被悄悄取代：請在啟動時建立它們一次。
- **訊息文案。** `AlertComposer` 會以英文撰寫訊息，並帶上您網站的名稱與時區；傳入 `messages=` 即可改用其他語言撰寫（`AlertComposer.MESSAGES` 列出所有鍵值），若語言的複數形式超過兩種，請傳入 `plural=`。所有訊息皆為純文字。

## 在回應送出後發送警示 {#sending-alerts-after-the-response}

若要讓訪客完全不必等待通知管道，請使用 `DeferredAlerts` 暫存封鎖事件，待回應送出後再發送警示：

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` 會將目前為止暫存的所有事件的警示各發送一次，可從任何執行緒呼叫。呼叫它的 worker 會一直忙碌，直到警示發送完畢。

## Telegram {#telegram}

透過 @BotFather 建立機器人，將其加入群組或頻道（或直接與它開啟對話），並使用該聊天室的數字 ID（群組與頻道為 `-100...`）或公開頻道的 `@name`。`telegram_api_base` 可指向您自建的 Bot API 伺服器。Telegram 無法阻止訊息提及使用者，因此若您的網站名稱中含有 `@username`，將會通知該成員；Discord 則不會通知任何人。

## 其他通知管道 {#other-channels}

通知管道可以是任何具備 `send(alert)` 的物件（即 `AlertSender` 介面）；若要新增管道，請自行建立通知管道：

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

如有其他需求，每次封鎖都會派發一個事件供您監聽；請參閱[事件](actions.md#events)及 [fail2ban](fail2ban.md) 範例。

## 延伸閱讀 {#see-also}

- [封鎖、允許與清理](actions.md#events)：事件。
- [在多台伺服器上執行](several-servers.md)：頻率限制用來計數的共用計數器儲存區。
