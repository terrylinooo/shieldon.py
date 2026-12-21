# Bloqueo en el servidor con fail2ban

[Toda la documentación](README.md)

Shieldon no modifica el cortafuegos propio del servidor (iptables,
nftables). Esta página muestra cómo un único servidor al que los
visitantes acceden directamente puede, aun así, descartar las direcciones
bloqueadas antes de que lleguen a Python: un listener propio escribe cada
bloqueo permanente en un registro, y
[fail2ban](https://github.com/fail2ban/fail2ban) lo lee.

## Cuándo usarlo {#when-to-use-it}

Modificar el cortafuegos del servidor requiere privilegios de root, que su
aplicación web nunca debe tener, y detrás de una CDN, un balanceador de
carga o un proxy inverso el servidor solo ve la dirección del proxy, por lo
que un bloqueo allí bloquearía al proxy y, con él, a todos los visitantes.
Detrás de un perímetro, use [Cortafuegos perimetrales](edge-firewalls.md)
en su lugar.

fail2ban se ejecuta como root por su cuenta y lee un registro. Escriba una
línea por cada bloqueo permanente en un registro dedicado. Los bloqueos
temporales se dejan fuera a propósito: resolver el CAPTCHA los levanta,
algo que una conexión descartada nunca podría hacer.

## Escribir los bloqueos en un registro {#write-the-bans-to-a-log}

Escuche `IpBanned` y `BanEscalated` con el módulo `logging` de la
biblioteca estándar, en el despachador que entrega al `Firewall` y a las
acciones:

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

`DesiredBlocklist.pushes()` es la comprobación que utiliza la
[sincronización perimetral](edge-firewalls.md#what-is-pushed): deja pasar
los bloqueos manuales y los bloqueos sin caducidad solicitados por una
etapa, y deja fuera los bloqueos temporales y los bloqueos de una etapa que
caducan por sí solos, como el día de bloqueo del [honeypot](honeypot.md) y
de las [sondas de escáner](scanner-probes.md). De otro modo, estos últimos
durarían el `bantime` de fail2ban (una semana, más abajo) en lugar de un
día. Un bloqueo escalado llega como `BanEscalated`. Entregue a `BanIp` el
mismo despachador para que también se escriban los bloqueos manuales.

Cada bloqueo escribe una línea como
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`, en la hora
local del servidor.

## Configurar fail2ban {#configure-fail2ban}

En el servidor, `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

y `/etc/fail2ban/jail.d/shieldon.local`:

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

- `logging` escribe las horas en la zona horaria local del servidor, que es
  la que fail2ban supone; si su aplicación se ejecuta en otra zona, añada
  `logtimezone`.
- `backend = auto` lee el archivo; en distribuciones donde el valor por
  defecto es `systemd`, sin él la jail nunca ve el registro.
- `maxretry = 1`: una línea equivale a un bloqueo. `bantime` es propio de
  fail2ban: una caducidad fijada en Shieldon no se transmite, y levantar un
  bloqueo en Shieldon no lo levanta en fail2ban. Levántelo allí también:
  `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Añada sus propias direcciones y las de su sistema de monitorización en
  `ignoreip`.
- Compruebe el filtro con
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` y la configuración
  con `sudo fail2ban-client --test`.

## Véase también {#see-also}

- [Cortafuegos perimetrales](edge-firewalls.md): los mismos bloqueos
  enviados a una CDN o a un WAF en la nube.
- [Bloqueos, permisos y la limpieza](actions.md#events): los eventos que
  despacha Shieldon.
