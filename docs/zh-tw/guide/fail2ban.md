# 使用 fail2ban 在伺服器上進行封鎖

[所有文件](README.md)

Shieldon 不會修改伺服器本身的防火牆（iptables、nftables）。本頁說明當訪客直接連線至單台伺服器時，如何仍能在請求抵達 Python 之前就將已封鎖的位址攔截下來：由您自己的監聽器將每筆永久封鎖寫入日誌檔，再由 [fail2ban](https://github.com/fail2ban/fail2ban) 讀取該日誌。

## 適用時機 {#when-to-use-it}

修改伺服器防火牆需要 root 權限，而您的網頁應用程式絕不應該擁有 root 權限；此外，在 CDN、負載平衡器或反向代理後方時，伺服器只會看到代理伺服器的位址，因此在伺服器上封鎖會擋下該代理，連帶擋下所有訪客。位於邊緣服務後方時，請改用[邊緣防火牆](edge-firewalls.md)。

fail2ban 會自行以 root 權限執行並讀取日誌檔。請將每筆永久封鎖以單行格式寫入專用的日誌檔中。暫時封鎖會刻意排除在外：暫時封鎖可透過解開 CAPTCHA 解除，而被直接丟棄的連線永遠無法做到這一點。

## 將封鎖寫入日誌 {#write-the-bans-to-a-log}

使用標準函式庫的 `logging`，在您交給 `Firewall` 與各項動作的 dispatcher 上監聽 `IpBanned` 與 `BanEscalated`：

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

`DesiredBlocklist.pushes()` 即為[邊緣同步](edge-firewalls.md#what-is-pushed)所使用的判斷依據：它會放行手動封鎖與階段所要求的無期限封鎖，並排除暫時封鎖及會自動過期的階段封鎖（例如[蜜罐](honeypot.md)與[掃描器探測](scanner-probes.md)為期一天的封鎖）。若未排除，這些封鎖在 fail2ban 中會持續整個 `bantime`（下方範例為一週），而非原本的一天。由暫時封鎖升級而成的封鎖則以 `BanEscalated` 事件送達。請將同一個 dispatcher 也交給 `BanIp`，手動封鎖才會一併寫入。

每筆封鎖會以伺服器的當地時間寫入如下的一行紀錄：`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`。

## 設定 fail2ban {#configure-fail2ban}

在伺服器上建立 `/etc/fail2ban/filter.d/shieldon.conf`：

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

- `logging` 會以伺服器的當地時區寫入時間，這也是 fail2ban 預設採用的時區；若您的應用程式在其他時區執行，請加上 `logtimezone`。
- `backend = auto` 用於讀取檔案；在預設使用 `systemd` 的發行版上，若未設定此項，jail 將永遠讀不到該日誌檔。
- `maxretry = 1`：一行即代表一筆封鎖。`bantime` 由 fail2ban 自行控制：Shieldon 內設定的到期時間不會傳遞過去，而在 Shieldon 中解除封鎖也不會解除 fail2ban 的封鎖。請同時在 fail2ban 中解除：`sudo fail2ban-client set shieldon unbanip 203.0.113.7`。
- 請將您自己的位址與監控服務的位址加入 `ignoreip`。
- 使用 `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` 檢查過濾規則，並使用 `sudo fail2ban-client --test` 檢查整體設定。

## 延伸閱讀 {#see-also}

- [邊緣防火牆](edge-firewalls.md)：將相同的封鎖推送至 CDN 或雲端 WAF。
- [封鎖、允許與清理](actions.md#events)：Shieldon 派送的各項事件。
