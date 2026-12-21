# Bloquer sur le serveur avec fail2ban

[Toute la documentation](README.md)

Shieldon ne modifie pas le pare-feu du serveur lui-même (iptables, nftables).
Cette page montre comment un serveur unique que les visiteurs atteignent
directement peut tout de même rejeter les adresses bannies avant qu'elles
n'atteignent Python : un écouteur de votre cru écrit chaque bannissement
permanent dans un journal, et
[fail2ban](https://github.com/fail2ban/fail2ban) le lit.

## Quand l'utiliser {#when-to-use-it}

Modifier le pare-feu du serveur nécessite les droits root, que votre
application web ne doit jamais posséder, et derrière un CDN, un répartiteur
de charge ou un proxy inverse, le serveur ne voit que l'adresse du proxy ; un
bannissement à ce niveau bloquerait donc le proxy, et avec lui tous les
visiteurs. Derrière une périphérie, utilisez plutôt
[Pare-feux en périphérie](edge-firewalls.md).

fail2ban s'exécute en tant que root de son côté et lit un journal. Écrivez
une ligne par bannissement permanent dans un journal dédié. Les
bannissements temporaires en sont exclus volontairement : résoudre le
CAPTCHA les lève, ce qu'une connexion rejetée ne permettrait jamais.

## Écrire les bannissements dans un journal {#write-the-bans-to-a-log}

Écoutez `IpBanned` et `BanEscalated` avec le module `logging` de la
bibliothèque standard, sur le distributeur d'événements que vous donnez au `Firewall` et aux
actions :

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

`DesiredBlocklist.pushes()` est le test utilisé par la
[synchronisation en périphérie](edge-firewalls.md#what-is-pushed) : il accepte
les bannissements manuels et les bannissements demandés par une étape sans
expiration, et exclut les bannissements temporaires ainsi que les
bannissements d'étape qui expirent d'eux-mêmes, comme la durée d'un jour du
[pot de miel](honeypot.md) et des [sondes de scanners](scanner-probes.md).
Ceux-ci dureraient sinon le `bantime` de fail2ban (une semaine ci-dessous) au
lieu d'un jour. Un bannissement escaladé arrive sous forme de
`BanEscalated`. Donnez le même distributeur d'événements à `BanIp` afin que les
bannissements manuels soient eux aussi écrits.

Chaque bannissement écrit une ligne telle que
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`, dans l'heure locale
du serveur.

## Configurer fail2ban {#configure-fail2ban}

Sur le serveur, `/etc/fail2ban/filter.d/shieldon.conf` :

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

et `/etc/fail2ban/jail.d/shieldon.local` :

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

- `logging` écrit les heures dans le fuseau horaire local du serveur, celui
  que suppose fail2ban ; si votre application s'exécute dans un autre fuseau,
  ajoutez `logtimezone`.
- `backend = auto` lit le fichier ; sur les distributions où la valeur par
  défaut est `systemd`, la prison (jail) ne voit jamais le journal sans cette
  directive.
- `maxretry = 1` : une ligne équivaut à un bannissement. `bantime` est propre
  à fail2ban : une expiration définie dans Shieldon n'est pas transmise, et
  lever un bannissement dans Shieldon ne le lève pas dans fail2ban. Levez-le
  aussi là-bas : `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Placez vos propres adresses et celles de votre supervision dans
  `ignoreip`.
- Vérifiez le filtre avec
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` et la configuration
  avec `sudo fail2ban-client --test`.

## Voir aussi {#see-also}

- [Pare-feux en périphérie](edge-firewalls.md) : les mêmes bannissements
  poussés vers un CDN ou un WAF cloud.
- [Bannissements, autorisations et nettoyage](actions.md#events) : les
  événements émis par Shieldon.
