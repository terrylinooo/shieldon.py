# Blocco sul server con fail2ban

[Tutta la documentazione](README.md)

Shieldon non modifica il firewall del server stesso (iptables, nftables).
Questa pagina mostra come un singolo server raggiunto direttamente dai
visitatori possa comunque bloccare gli indirizzi bannati prima che
arrivino a Python: un tuo listener scrive ogni ban permanente in un log e
[fail2ban](https://github.com/fail2ban/fail2ban) lo legge.

## Quando usarlo {#when-to-use-it}

Modificare il firewall del server richiede i privilegi di root, che la
tua applicazione web non deve mai avere; inoltre, dietro una CDN, un load
balancer o un reverse proxy il server vede soltanto l'indirizzo del
proxy, quindi un ban a quel livello bloccherebbe il proxy e, con esso,
ogni visitatore. Dietro un edge, usa invece i
[Firewall edge](edge-firewalls.md).

fail2ban viene eseguito come root per conto suo e legge un log. Scrivi
una riga per ogni ban permanente in un log dedicato. I ban temporanei
vengono tralasciati di proposito: risolvere il CAPTCHA li rimuove, cosa
che una connessione bloccata non potrebbe mai permettere.

## Scrivere i ban in un log {#write-the-bans-to-a-log}

Ascolta `IpBanned` e `BanEscalated` con il `logging` della libreria
standard, sul dispatcher che passi al `Firewall` e alle azioni:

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

`DesiredBlocklist.pushes()` è la stessa verifica usata dalla
[sincronizzazione edge](edge-firewalls.md#what-is-pushed): lascia passare
i ban manuali e i ban senza scadenza richiesti da una fase, e tralascia
i ban temporanei e i ban di una fase che scadono da soli, come il ban di un
giorno dell'[honeypot](honeypot.md) e delle [sonde degli scanner](scanner-probes.md).
Altrimenti questi durerebbero il `bantime` di fail2ban (una settimana,
nell'esempio sotto) invece di un giorno. Un ban convertito tramite
escalation arriva come `BanEscalated`. Passa lo stesso dispatcher a
`BanIp`, così vengono scritti anche i ban manuali.

Ogni ban scrive una riga come
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`, nell'ora
locale del server.

## Configurare fail2ban {#configure-fail2ban}

Sul server, `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

e `/etc/fail2ban/jail.d/shieldon.local`:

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

- `logging` scrive gli orari nel fuso orario locale del server, che è
  quello presunto da fail2ban; se la tua applicazione usa un altro fuso
  orario, aggiungi `logtimezone`.
- `backend = auto` legge il file; nelle distribuzioni in cui il valore
  predefinito è `systemd`, senza questa riga la jail non vede mai il log.
- `maxretry = 1`: una riga equivale a un ban. `bantime` è quello di
  fail2ban: una scadenza impostata in Shieldon non viene trasmessa, e
  revocare un ban in Shieldon non lo revoca in fail2ban. Revocalo anche
  lì: `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Inserisci in `ignoreip` i tuoi indirizzi e quelli del tuo sistema di
  monitoraggio.
- Verifica il filtro con
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` e la
  configurazione con `sudo fail2ban-client --test`.

## Vedi anche {#see-also}

- [Firewall edge](edge-firewalls.md): gli stessi ban inviati a una CDN o
  a un WAF cloud.
- [Ban, consensi e pulizia](actions.md#events): gli eventi emessi da
  Shieldon.
