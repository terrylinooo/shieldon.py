# Chặn, cho phép và dọn dẹp

[Tất cả tài liệu](README.md)

Những việc quản trị viên làm (chặn một địa chỉ, gỡ lệnh chặn, cho phép một địa
chỉ, xóa bớt những gì đã hết hạn) đều là một *action*: một lớp nhỏ mà bạn khởi
tạo một lần cùng các kho lưu trữ của nó và gọi với các giá trị của yêu cầu.
Các action phát ra một sự kiện cho mỗi thay đổi, nhờ đó
[cảnh báo](alerts.md), nhật ký và [đồng bộ edge](edge-firewalls.md) theo kịp.
Trang này trình bày việc chặn và cho phép, đọc các quy tắc đã lưu và nhật ký,
và việc dọn dẹp. Gói PHP cung cấp các chức năng tương tự qua bảng quản trị,
các lệnh Artisan và REST API; ở đây bạn gọi chúng từ các view quản trị, script
hoặc shell của riêng bạn.

## Chặn và cho phép {#bans-and-allows}

```python
from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp
from shieldon.dispatch.event_dispatcher import EventDispatcher

events = EventDispatcher()  # or the one your alerts listen to

BanIp(rules, clock, events)("203.0.113.7")  # for good
BanIp(rules, clock, events)("203.0.113.8", 86400)  # for a day
UnbanIp(rules, events)("203.0.113.8")  # the lifted ban, or None
AllowIp(rules, clock, events)("198.51.100.7")  # skips every later stage
RevokeAllow(rules, events)("198.51.100.7")  # the revoked allow, or None
ResetCounters(pipeline, events)("192.0.2.10")  # the filters start counting over
```

- Một lệnh chặn sẽ thay thế mọi quy tắc mà địa chỉ đó đang có, kể cả quy tắc
  cho phép, và ngược lại. `UnbanIp` không đụng tới quy tắc cho phép, và
  `RevokeAllow` không đụng tới lệnh chặn.
- Mỗi action đều ném ra `ValueError` khi địa chỉ không hợp lệ, hoặc khi thời
  hạn nằm ngoài khoảng từ một giây đến một trăm năm (bỏ trống để chặn vĩnh
  viễn).
- Một lệnh chặn thủ công sẽ từ chối thẳng, không thử thách: CAPTCHA không thể
  gỡ nó. Lệnh này được đẩy lên [tường lửa edge](edge-firewalls.md), dù có hay
  không có thời hạn.
- Sau `UnbanIp`, các bộ lọc vẫn có thể thử thách địa chỉ đó vì những gì chúng
  đã đếm; `ResetCounters` đặt lại các bộ đếm đó từ đầu.
- `KeepOffEdge(update)(["198.51.100.7"])` thêm các địa chỉ vào
  `edge.never_block`, để lần đồng bộ edge tiếp theo gỡ chúng khỏi mọi nhà cung
  cấp trong khi tường lửa vẫn chặn chúng.
- `ArrangePipeline` lưu một thứ tự mới cho các tầng; xem
  [Thành phần quy tắc](rule-components.md#changing-the-order-at-run-time).

## Các quy tắc đã lưu {#the-stored-rules}

Kho quy tắc liệt kê những gì nó đang giữ, phục vụ cho trang quản trị của riêng
bạn:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Ghi nhật ký các yêu cầu bị chặn {#logging-blocked-requests}

Shieldon không tự ghi nhật ký: `Firewall` phát ra `VisitorBlocked` cho mỗi
yêu cầu bị chặn, và bạn quyết định đưa nó đi đâu. Để lưu nhật ký giống như gói
PHP, trong cùng một bảng, hãy thêm một `LogEntry` vào `SqlLogRepository`:

```python
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

logs = SqlLogRepository(db)


def log_blocked(event: VisitorBlocked) -> None:
    logs.append(LogEntry.from_verdict(event.visitor, event.verdict, event.occurred_at))


events = EventDispatcher({VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

for entry in logs.query(LogQuery(ip="203.0.113.7", limit=20)):
    print(entry.occurred_at, entry.action.value, entry.reason, entry.path)
```

Listener chạy ngay trong quá trình xử lý yêu cầu. Khi bị tấn công, điều đó có
nghĩa là mỗi yêu cầu bị chặn tốn một lần ghi; để đưa việc này ra khỏi đường xử
lý yêu cầu, hãy chuyển sự kiện cho một hàng đợi hoặc một luồng của riêng bạn.

## Dọn dẹp {#the-clean-up}

Hãy lên lịch chạy nó trên một máy chủ, không bao giờ chạy trong đường xử lý
yêu cầu:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` giữ lại mọi mục nhật ký; nếu không, giá trị nằm trong khoảng
từ 1 đến 36,500. Nó phát ra `ExpiredPruned`. Khi có nhiều máy chủ, hãy chạy nó
trên một máy, hoặc tự giữ một khóa (lock) bao quanh nó; xem
[Chạy trên nhiều máy chủ](several-servers.md).

## Sự kiện {#events}

Mỗi action phát ra sự kiện của nó qua dispatcher mà bạn truyền vào:

| Sự kiện | Khi nào |
|---|---|
| `VisitorBlocked` | Tường lửa đã chặn một yêu cầu (bất kỳ phán quyết nào ngoài cho phép). |
| `IpBanned` | Một địa chỉ đã bị chặn: bởi `BanIp` (`manual` là true), một lệnh chặn tạm thời, hoặc một lệnh chặn do một tầng yêu cầu. |
| `BanEscalated` | Một lệnh chặn tạm thời đã trở thành vĩnh viễn ([nâng cấp mức chặn](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | Một người truy cập đã giải CAPTCHA (`ban_lifted` cho biết có lệnh chặn nào được gỡ hay không). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` đã lưu hoặc xóa các thiết lập. |
| `EdgeSynced` | `SyncEdge` đã chạy. |

`shieldon.dispatch.event_dispatcher.EventDispatcher` nhận các ánh xạ từ lớp sự
kiện tới listener, và chạy chúng theo thứ tự. Bất kỳ đối tượng nào có
`dispatch(event)` cũng dùng thay được, chẳng hạn một adapter tới signal của
framework bạn dùng.

## Xem thêm {#see-also}

- [Cảnh báo](alerts.md): các listener gửi cảnh báo chặn.
- [fail2ban](fail2ban.md): một listener ghi các lệnh chặn vĩnh viễn vào tệp
  nhật ký.
- [Lưu trữ](storage.md).
