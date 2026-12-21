# fail2ban によるサーバー側ブロック

[すべてのドキュメント](README.md)

Shieldon はサーバー自身のファイアウォール（iptables、nftables）を変更しません。このページでは、訪問者が直接アクセスする単一サーバー構成でも、BAN されたアドレスを Python に到達する前に遮断する方法を紹介します。具体的には、独自のリスナーが永久 BAN をログに書き出し、[fail2ban](https://github.com/fail2ban/fail2ban) がそれを読み取ります。

## どのような場合に使うか {#when-to-use-it}

サーバーのファイアウォールを変更するには root 権限が必要ですが、Web アプリケーションに root 権限を絶対に与えるべきではありません。また、CDN・ロードバランサー・リバースプロキシの背後では、サーバーはプロキシのアドレスしか認識できないため、そこで BAN するとプロキシ自体を、ひいてはすべての訪問者をブロックしてしまいます。エッジの背後にある場合は、代わりに[エッジファイアウォール](edge-firewalls.md)を使用してください。

fail2ban は独立して root 権限で動作し、ログを読み取ります。永久 BAN ごとに専用のログへ 1 行ずつ書き出すようにします。一時的な BAN は意図的に除外しています。一時的な BAN は CAPTCHA を解くことで解除できますが、接続が遮断されるとそれは決してできないためです。

## BAN をログに書き出す {#write-the-bans-to-a-log}

`Firewall` とアクションに渡すディスパッチャー上で、標準ライブラリの `logging` を使って `IpBanned` と `BanEscalated` をリッスンします。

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

`DesiredBlocklist.pushes()` は[エッジ同期](edge-firewalls.md#what-is-pushed)でも使われている判定です。手動 BAN および有効期限なしでステージが要求した BAN を通過させ、一時的な BAN や、[ハニーポット](honeypot.md)や[スキャナープローブ](scanner-probes.md)の 1 日間 BAN のように自動で期限切れになるステージの BAN を除外します。これらを除外しないと、1 日ではなく fail2ban の `bantime`（下の例では 1 週間）の間ブロックされ続けてしまいます。エスカレーションによる BAN は `BanEscalated` として届きます。手動 BAN も書き出されるよう、`BanIp` にも同じディスパッチャーを渡してください。

各 BAN によって、`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7` のような行がサーバーのローカル時刻で出力されます。

## fail2ban を設定する {#configure-fail2ban}

サーバー上に `/etc/fail2ban/filter.d/shieldon.conf` を作成します。

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

次に `/etc/fail2ban/jail.d/shieldon.local` を作成します。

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

- `logging` は時刻をサーバーのローカルタイムゾーンで書き出し、fail2ban もそれを前提とします。アプリケーションが別のタイムゾーンで動作している場合は `logtimezone` を追加してください。
- `backend = auto` はファイルを読み取ります。デフォルトが `systemd` になっているディストリビューションでは、この指定がないと jail がログを認識しません。
- `maxretry = 1`：1 行で 1 回の BAN となります。`bantime` は fail2ban 独自の設定です。Shieldon 側で設定した有効期限は引き継がれず、Shieldon 側で BAN を解除しても fail2ban 側の BAN は解除されません。fail2ban 側でも解除してください：`sudo fail2ban-client set shieldon unbanip 203.0.113.7`。
- `ignoreip` には自分自身や監視サービスのアドレスを入れておいてください。
- フィルターの確認は `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` で、設定全体の確認は `sudo fail2ban-client --test` で行えます。

## 関連項目 {#see-also}

- [エッジファイアウォール](edge-firewalls.md)：同じ BAN を CDN やクラウド WAF にプッシュする方法。
- [BAN、許可、クリーンアップ](actions.md#events)：Shieldon がディスパッチするイベント。
