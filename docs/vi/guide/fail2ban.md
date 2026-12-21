# Chặn trên máy chủ với fail2ban

[Tất cả tài liệu](README.md)

Shieldon không thay đổi tường lửa của chính máy chủ (iptables, nftables).
Trang này hướng dẫn cách một máy chủ đơn lẻ mà người truy cập kết nối trực
tiếp vẫn có thể loại bỏ các địa chỉ bị chặn trước khi chúng tới được Python:
một listener do bạn viết sẽ ghi từng lệnh chặn vĩnh viễn vào một tệp log, và
[fail2ban](https://github.com/fail2ban/fail2ban) đọc tệp đó.

## Khi nào nên dùng {#when-to-use-it}

Thay đổi tường lửa của máy chủ cần quyền root, thứ mà ứng dụng web của bạn
không bao giờ được có; và phía sau một CDN, bộ cân bằng tải hay reverse proxy,
máy chủ chỉ thấy địa chỉ của proxy, nên một lệnh chặn ở đó sẽ chặn chính
proxy, và kéo theo mọi người truy cập. Phía sau một biên, hãy dùng
[Tường lửa biên](edge-firewalls.md) thay thế.

fail2ban tự chạy với quyền root và đọc một tệp log. Hãy ghi mỗi lệnh chặn
vĩnh viễn thành một dòng vào một tệp log riêng cho nó. Các lệnh chặn tạm thời
được cố ý bỏ ra: giải CAPTCHA sẽ gỡ chúng, điều mà một kết nối bị loại bỏ
không bao giờ làm được.

## Ghi các lệnh chặn vào log {#write-the-bans-to-a-log}

Lắng nghe `IpBanned` và `BanEscalated` bằng `logging` của thư viện chuẩn,
trên dispatcher mà bạn truyền cho `Firewall` và các action:

```python
import logging

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned

fail2ban = logging.getLogger("shieldon.fail2ban")
fail2ban.propagate = False
handler = logging.FileHandler("/var/log/myapp/fail2ban.log")
handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
fail2ban.addHandler(handler)
fail2ban.setLevel(logging.INFO)


def on_ban(event: IpBanned) -> None:
    if DesiredBlocklist.pushes(event.rule):
        fail2ban.warning("Shieldon ban %s", event.rule.ip)


def on_escalation(event: BanEscalated) -> None:
    fail2ban.warning("Shieldon ban %s", event.visitor.ip)


events = EventDispatcher({IpBanned: [on_ban], BanEscalated: [on_escalation]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
```

`DesiredBlocklist.pushes()` là phép kiểm tra mà
[đồng bộ biên](edge-firewalls.md#what-is-pushed) sử dụng: nó cho qua các
lệnh chặn thủ công và các lệnh chặn do một tầng yêu cầu mà không có thời hạn,
đồng thời bỏ ra các lệnh chặn tạm thời và các lệnh chặn của một tầng tự hết
hạn, chẳng hạn lệnh chặn một ngày của [honeypot](honeypot.md) và của
[thăm dò của trình quét](scanner-probes.md). Nếu không, các lệnh chặn đó sẽ
kéo dài bằng `bantime` của fail2ban (một tuần trong ví dụ bên dưới) thay vì
một ngày. Một lệnh chặn được nâng cấp sẽ đến dưới dạng `BanEscalated`. Hãy
truyền cùng dispatcher đó cho `BanIp` để các lệnh chặn thủ công cũng được ghi
lại.

Mỗi lệnh chặn ghi một dòng như
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`, theo giờ địa
phương của máy chủ.

## Cấu hình fail2ban {#configure-fail2ban}

Trên máy chủ, `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

và `/etc/fail2ban/jail.d/shieldon.local`:

```ini
[shieldon]
enabled     = true
filter      = shieldon
logpath     = /var/log/myapp/fail2ban.log
backend     = auto
maxretry    = 1
bantime     = 1w
port        = http,https
banaction   = nftables-multiport
ignoreip    = 127.0.0.1/8 ::1
```

- `logging` ghi thời gian theo múi giờ địa phương của máy chủ, đúng như
  fail2ban giả định; nếu ứng dụng của bạn chạy ở múi giờ khác, hãy thêm
  `logtimezone`.
- `backend = auto` đọc tệp; trên các bản phân phối có mặc định là
  `systemd`, thiếu dòng này thì jail sẽ không bao giờ thấy tệp log.
- `maxretry = 1`: một dòng là một lệnh chặn. `bantime` là của riêng
  fail2ban: thời hạn đặt trong Shieldon không được chuyển sang, và gỡ một
  lệnh chặn trong Shieldon không gỡ nó trong fail2ban. Hãy gỡ cả ở đó:
  `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Đưa địa chỉ của bạn và của hệ thống giám sát vào `ignoreip`.
- Kiểm tra filter bằng
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` và kiểm tra thiết
  lập bằng `sudo fail2ban-client --test`.

## Xem thêm {#see-also}

- [Tường lửa biên](edge-firewalls.md): cùng các lệnh chặn đó được đẩy lên
  CDN hoặc cloud WAF.
- [Lệnh chặn, lệnh cho phép và việc dọn dẹp](actions.md#events): các sự kiện
  mà Shieldon phát ra.
