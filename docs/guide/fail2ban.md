# Blocking on the server with fail2ban

[All documentation](README.md)

Shieldon does not change the server's own firewall (iptables, nftables).
This page shows how a single server that visitors reach directly can still
drop banned addresses before they reach Python: a listener of yours
writes each permanent ban to a log, and
[fail2ban](https://github.com/fail2ban/fail2ban) reads it.

## When to use it

Changing the server's firewall needs root, which your web application
must never have, and behind a CDN, a load balancer or a reverse proxy the
server only sees the proxy's address, so a ban there would block the
proxy, and with it every visitor. Behind an edge, use
[Edge firewalls](edge-firewalls.md) instead.

fail2ban runs as root on its own and reads a log. Write one line per
permanent ban to a log of its own. Temporary bans are left out on
purpose: solving the CAPTCHA lifts them, which a dropped connection never
could.

## Write the bans to a log

Listen to `IpBanned` and `BanEscalated` with the standard library's
`logging`, on the dispatcher you give the `Firewall` and the actions:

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

`DesiredBlocklist.pushes()` is the test the
[edge sync](edge-firewalls.md#what-is-pushed) uses: it passes manual bans
and bans a stage asked for without an expiry, and leaves out temporary
bans and a stage's bans that expire on their own, such as the
[honeypot](honeypot.md)'s and the [scanner probes](scanner-probes.md)'
day. Those would otherwise last fail2ban's `bantime` (a week below)
instead of a day. An escalated ban comes as `BanEscalated`. Give
`BanIp` the same dispatcher so manual bans are written too.

Each ban writes a line such as
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`, in the
server's local time.

## Configure fail2ban

On the server, `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

and `/etc/fail2ban/jail.d/shieldon.local`:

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

- `logging` writes the times in the server's local time zone, which
  fail2ban assumes; if your app runs in another zone, add `logtimezone`.
- `backend = auto` reads the file; on distributions where the default is
  `systemd`, without it the jail never sees the log.
- `maxretry = 1`: one line is one ban. `bantime` is fail2ban's own: an
  expiry set in Shieldon is not passed on, and lifting a ban in Shieldon
  does not lift it in fail2ban. Lift it there too:
  `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Put your own and your monitoring's addresses in `ignoreip`.
- Check the filter with
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` and the setup
  with `sudo fail2ban-client --test`.

## See also

- [Edge firewalls](edge-firewalls.md): the same bans pushed to a CDN or a
  cloud WAF.
- [Bans, allows and the clean-up](actions.md#events): the events
  Shieldon dispatches.
