# Auf dem Server mit fail2ban blockieren

[Gesamte Dokumentation](README.md)

Shieldon verändert die eigene Firewall des Servers (iptables, nftables)
nicht. Diese Seite zeigt, wie ein einzelner, für Besucher direkt
erreichbarer Server gesperrte Adressen dennoch verwerfen kann, noch bevor
sie Python erreichen: Ein eigener Listener schreibt jede dauerhafte Sperre
in ein Log, und [fail2ban](https://github.com/fail2ban/fail2ban) liest es
aus.

## Wann es sinnvoll ist {#when-to-use-it}

Das Ändern der Server-Firewall erfordert Root-Rechte, die Ihre
Webanwendung niemals haben darf; und hinter einem CDN, einem Load
Balancer oder einem Reverse-Proxy sieht der Server nur die Adresse des
Proxys, sodass eine Sperre dort den Proxy und damit jeden Besucher
blockieren würde. Nutzen Sie hinter einem Edge stattdessen
[Edge-Firewalls](edge-firewalls.md).

fail2ban läuft eigenständig als root und liest eine Logdatei. Schreiben
Sie eine Zeile pro dauerhafter Sperre in ein eigenes Log. Temporäre
Sperren bleiben bewusst außen vor: Das Lösen des CAPTCHAs hebt sie auf,
was bei einer verworfenen Verbindung niemals möglich wäre.

## Sperren in ein Log schreiben {#write-the-bans-to-a-log}

Lauschen Sie mit `logging` aus der Standardbibliothek auf `IpBanned` und
`BanEscalated`, und zwar auf dem Dispatcher, den Sie der `Firewall` und
den Aktionen übergeben:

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

`DesiredBlocklist.pushes()` ist dieselbe Prüfung, die auch die
[Edge-Synchronisierung](edge-firewalls.md#what-is-pushed) verwendet: Sie
lässt manuelle Sperren und von einer Stufe angeforderte Sperren ohne
Ablaufzeit durch und ignoriert temporäre Sperren sowie Sperren von Stufen, die
von selbst ablaufen, wie etwa die eintägigen Sperren von
[Honeypot](honeypot.md) und [Scanner-Probes](scanner-probes.md). Diese
würden sonst für die `bantime` von fail2ban (im Beispiel unten eine
Woche) statt für einen Tag bestehen bleiben. Eine eskalierte Sperre trifft
als `BanEscalated` ein. Übergeben Sie `BanIp` denselben Dispatcher, damit
auch manuelle Sperren geschrieben werden.

Jede Sperre schreibt eine Zeile wie
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`, in der lokalen
Zeit des Servers.

## fail2ban konfigurieren {#configure-fail2ban}

Auf dem Server `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

und `/etc/fail2ban/jail.d/shieldon.local`:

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

- `logging` schreibt die Zeiten in der lokalen Zeitzone des Servers, von
  der fail2ban ausgeht; läuft Ihre Anwendung in einer anderen Zeitzone,
  ergänzen Sie `logtimezone`.
- `backend = auto` liest die Datei aus; auf Distributionen, auf denen
  `systemd` der Standard ist, sieht die Jail das Log ohne diese Angabe
  nicht.
- `maxretry = 1`: Eine Zeile bedeutet eine Sperre. `bantime` gehört
  fail2ban allein: Eine in Shieldon gesetzte Ablaufzeit wird nicht
  übernommen, und das Aufheben einer Sperre in Shieldon hebt sie in
  fail2ban nicht auf. Heben Sie sie auch dort auf:
  `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Tragen Sie Ihre eigenen Adressen sowie die Ihres Monitorings in
  `ignoreip` ein.
- Prüfen Sie den Filter mit
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` und die
  Konfiguration mit `sudo fail2ban-client --test`.

## Siehe auch {#see-also}

- [Edge-Firewalls](edge-firewalls.md): dieselben Sperren an ein CDN oder
  eine Cloud-WAF übertragen.
- [Sperren, Freigaben und die Bereinigung](actions.md#events): die
  Ereignisse, die Shieldon auslöst.
