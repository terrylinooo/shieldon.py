# 使用 fail2ban 在服务器上封禁

[全部文档](README.md)

Shieldon 不会修改服务器自身的防火墙（iptables、nftables）。本页介绍访客直接访问的单台服务器如何仍能在请求到达 Python 之前就丢弃已封禁的地址：由你编写的监听器将每条永久封禁写入日志，再由 [fail2ban](https://github.com/fail2ban/fail2ban) 读取。

## 适用场景 {#when-to-use-it}

修改服务器防火墙需要 root 权限，而你的 Web 应用绝不应拥有 root 权限；此外，在 CDN、负载均衡器或反向代理之后，服务器只能看到代理的地址，在那里封禁会拦截代理本身，进而拦截所有访客。在边缘节点之后时，请改用[边缘防火墙](edge-firewalls.md)。

fail2ban 自身以 root 身份独立运行并读取日志。只需将每条永久封禁作为一行写入专用的日志即可。临时封禁被刻意排除在外：完成验证码即可解除临时封禁，而被直接丢弃的连接永远做不到这一点。

## 将封禁写入日志 {#write-the-bans-to-a-log}

在你传给 `Firewall` 和各项操作的事件派发器上，使用标准库的 `logging` 监听 `IpBanned` 和 `BanEscalated`：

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

`DesiredBlocklist.pushes()` 与[边缘同步](edge-firewalls.md#what-is-pushed)使用相同的判定条件：它放行手动封禁以及某个阶段请求的无过期时间的封禁，排除临时封禁以及阶段自带过期时间的封禁，例如[蜜罐](honeypot.md)和[扫描器探测](scanner-probes.md)为期一天的封禁。否则，这些封禁在 fail2ban 中会持续整个 `bantime`（下文示例为一周），而不是一天。升级而来的封禁会以 `BanEscalated` 事件送达。请把同一个事件派发器也传给 `BanIp`，这样手动封禁也会被写入日志。

每次封禁会写入一行，例如 `[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`，时间为服务器的本地时间。

## 配置 fail2ban {#configure-fail2ban}

在服务器上创建 `/etc/fail2ban/filter.d/shieldon.conf`：

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

以及 `/etc/fail2ban/jail.d/shieldon.local`：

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

- `logging` 以服务器的本地时区写入时间，这也是 fail2ban 默认假定的时区；如果你的应用运行在其他时区，请添加 `logtimezone`。
- `backend = auto` 用于读取日志文件；在默认后端为 `systemd` 的发行版上，缺少该配置会导致 jail 永远读不到这个日志。
- `maxretry = 1`：一行即一次封禁。`bantime` 由 fail2ban 自行控制：在 Shieldon 中设置的过期时间不会传递过去，在 Shieldon 中解除封禁也不会解除 fail2ban 中的封禁。需要在 fail2ban 中一并解除：`sudo fail2ban-client set shieldon unbanip 203.0.113.7`。
- 请将你自己的地址以及监控服务的地址加入 `ignoreip`。
- 可通过 `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` 验证过滤器，并通过 `sudo fail2ban-client --test` 检查整体配置。

## 另请参阅 {#see-also}

- [边缘防火墙](edge-firewalls.md)：将相同的封禁推送至 CDN 或云 WAF。
- [封禁、白名单与清理](actions.md#events)：Shieldon 派发的事件。
