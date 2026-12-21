# Cảnh báo

[Tất cả tài liệu](README.md)

Shieldon thông báo cho bạn khi chặn một địa chỉ: trên Slack, trên Discord hoặc
trên Telegram, thông qua HTTP client của thư viện chuẩn, mà không cần cài thêm
gói nào. Trang này hướng dẫn cách thiết lập các kênh gửi, kiểm tra chúng, chọn
sự kiện, cơ chế chống gửi tràn ngập, gửi cảnh báo sau khi đã trả phản hồi, và
các kênh của riêng bạn.

## Thiết lập kênh gửi {#setting-up-the-channels}

Hãy giữ các URL webhook và bot token trong cấu hình hoặc biến môi trường của
bạn, rồi tạo các kênh từ đó. `AlertChannels.from_settings()` bỏ qua kênh nào
có thiết lập trống hoặc bị thiếu:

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

Sau đó kết nối các cảnh báo vào sự kiện của tường lửa:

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

Để kiểm tra các kênh, hãy gửi một tin nhắn thử nghiệm. `channels.send()` trả
về lỗi của từng kênh, hoặc `None` khi đã gửi thành công, cho biết dịch vụ đích
đã trả lời gì hoặc thiết lập nào bị sai định dạng:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## Sự kiện {#events}

`kinds` liệt kê các sự kiện sẽ kích hoạt cảnh báo. Nó nhận các thành viên của
`AlertKind` hoặc giá trị của chúng:

| Loại | Khi nào |
|---|---|
| `ban_escalated` | Một lệnh chặn tạm thời trở thành vĩnh viễn ([nâng cấp mức chặn](how-it-works.md#bans)). |
| `temporary_ban` | Một người truy cập bị thử thách bị chặn tạm thời; xảy ra thường xuyên trên trang đông người dùng. |
| `manual_ban` | `BanIp` chặn một địa chỉ. |
| `honeypot_ban` | Một client yêu cầu [URL mồi nhử](honeypot.md) và bị chặn. |
| `probe_ban` | Một client liên tục dò tìm [các đường dẫn trình quét hay thử](scanner-probes.md) và bị chặn; xảy ra thường xuyên trên bất kỳ trang công khai nào. |
| `stage_ban` | Một [tầng của riêng bạn](extending.md#asking-for-a-ban) từ chối người truy cập và yêu cầu chặn. |

Mặc định chỉ có `ban_escalated`. Thiết lập lúc chạy `notifications.events`
giữ cùng danh sách này, phòng khi bạn muốn cho quản trị viên thay đổi nó.

## Cách cảnh báo được gửi {#how-alerts-are-sent}

- **Trong lúc xử lý yêu cầu.** `SendBanAlerts` chạy trong chính yêu cầu đã gây
  ra lệnh chặn, và không bao giờ ném ngoại lệ vào yêu cầu đó: một kênh thất
  bại không làm dừng các kênh khác, và lỗi được chuyển tới hàm `report`,
  `(exception, channel) -> None` (mặc định là logger `shieldon.alerts`). Hãy
  ghi nhật ký `AlertLog.describe(exception)`, vốn không bao giờ trích dẫn URL
  hay token, thay vì ghi chính ngoại lệ. Không có gì được thử lại.
- **Chống gửi tràn ngập.** Với một `AlertThrottle`, mỗi loại sự kiện chỉ gửi
  đi một cảnh báo trong mỗi cửa sổ thời gian, mặc định 10 phút. Các lệnh chặn
  sau đó sẽ được đếm lại, và khi cửa sổ kết thúc, một bản tóm tắt duy nhất sẽ
  báo có bao nhiêu lệnh chặn đã diễn ra ("example.com: 37 more temporary bans
  during this period"). Bản tóm tắt được gửi cùng cảnh báo đầu tiên của một
  cửa sổ sau đó; để gửi nó ngay cả khi không có lệnh chặn nào tiếp theo, hãy
  gọi `alerts.flush()` từ một job được lên lịch ít nhất một lần cho mỗi cửa
  sổ, với `alerts` được tạo theo cùng cách (cùng kho, `window`, `scope` và
  `kinds`). Các cửa sổ chạy theo đồng hồ (10:00, 10:10, ...), không tính từ
  lệnh chặn đầu tiên. Số đếm nằm trong kho đếm, nên mọi worker và máy chủ dùng
  chung kho này đều chia sẻ chung giới hạn.
- **Thời gian chờ.** Với cơ chế điều tiết, một lệnh chặn gửi tối đa hai tin
  nhắn cho mỗi kênh, nên yêu cầu gây ra nó phải chờ trong trường hợp xấu nhất
  khoảng 2 x số kênh x timeout của client. Hãy giữ timeout ngắn, hoặc gửi cảnh
  báo sau khi đã trả phản hồi (bên dưới).
- **Bí mật.** Các URL webhook và bot token không bao giờ xuất hiện trong những
  gì các sender ném ra hoặc báo cáo, cũng như trong `repr()` của chúng, và
  pickle sẽ từ chối chúng: các sender giữ chúng trong một
  `shieldon.alerts.secret.Secret`.
- **Thiết lập được kiểm tra lúc khởi động.** Hàm khởi tạo của một sender ném
  ra `InvalidAlertSetting` (một `ValueError` có `key` cho biết tên thiết lập)
  khi URL, token hoặc chat id của nó sai định dạng.
  `AlertChannels.from_settings()` bắt lỗi đó: kênh bị bỏ qua, lỗi được chuyển
  tới hàm `report` của nó, và các kênh khác vẫn tiếp tục. `AlertComposer`,
  `AlertThrottle` và `SendBanAlerts` cố ý ném lỗi này khi một giá trị nằm
  ngoài giới hạn, để một lỗi gõ nhầm không bao giờ bị âm thầm thay thế: hãy
  tạo chúng một lần, lúc khởi động.
- **Câu chữ.** `AlertComposer` viết tin nhắn bằng tiếng Anh, kèm tên và múi
  giờ của trang web bạn; truyền `messages=` để viết bằng ngôn ngữ khác
  (`AlertComposer.MESSAGES` liệt kê mọi khóa), và `plural=` cho ngôn ngữ có
  nhiều hơn hai dạng số nhiều. Ở mọi kênh, tin nhắn đều là văn bản thuần.

## Gửi cảnh báo sau khi đã trả phản hồi {#sending-alerts-after-the-response}

Để người truy cập hoàn toàn không phải chờ các kênh, hãy giữ lại các sự kiện
chặn bằng `DeferredAlerts` và gửi cảnh báo của chúng sau khi phản hồi đã được
trả đi:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` gửi cảnh báo của mọi sự kiện đã giữ lại cho tới lúc đó, từ bất kỳ
luồng nào, một lần duy nhất. Worker gọi nó sẽ bận cho tới khi gửi xong.

## Telegram {#telegram}

Tạo một bot bằng @BotFather, thêm bot vào nhóm hoặc kênh (hoặc bắt đầu trò
chuyện với bot), và dùng ID dạng số của cuộc trò chuyện (`-100...` cho nhóm
và kênh) hoặc `@name` của kênh công khai. `telegram_api_base` trỏ tới máy chủ
Bot API của riêng bạn. Telegram không có cách ngăn tin nhắn ping, nên một
`@username` trong tên trang web của bạn sẽ gửi thông báo tới thành viên đó;
Discord thì không ping ai cả.

## Các kênh khác {#other-channels}

Một kênh là bất kỳ đối tượng nào có `send(alert)` (hợp đồng `AlertSender`);
hãy tự tạo các kênh để thêm một kênh mới:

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

Với mọi nhu cầu khác, mỗi lệnh chặn đều phát ra một sự kiện để bạn lắng nghe;
xem [Sự kiện](actions.md#events) và ví dụ [fail2ban](fail2ban.md).

## Xem thêm {#see-also}

- [Chặn, cho phép và dọn dẹp](actions.md#events): các sự kiện.
- [Chạy trên nhiều máy chủ](several-servers.md): kho đếm dùng chung mà cơ chế
  điều tiết dùng để đếm.
