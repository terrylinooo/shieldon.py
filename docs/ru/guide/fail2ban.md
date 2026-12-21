# Блокировка на сервере с помощью fail2ban

[Вся документация](README.md)

Shieldon не изменяет собственный фаервол сервера (iptables, nftables). На этой
странице показано, как одиночный сервер, к которому посетители подключаются
напрямую, всё равно может отбрасывать заблокированные адреса до того, как они
дойдут до Python: ваш обработчик событий записывает каждую постоянную
блокировку в журнал, а [fail2ban](https://github.com/fail2ban/fail2ban)
считывает его.

## Когда это использовать {#when-to-use-it}

Для изменения фаервола сервера требуются права root, которых у вашего
веб-приложения никогда не должно быть, а за CDN, балансировщиком нагрузки или
обратным прокси сервер видит только адрес прокси, поэтому блокировка на
сервере заблокировала бы сам прокси и вместе с ним всех посетителей. За
периферией используйте вместо этого [Периферийные фаерволы](edge-firewalls.md).

fail2ban работает от имени root самостоятельно и читает файл журнала.
Записывайте по одной строке на каждую постоянную блокировку в отдельный
журнал. Временные блокировки намеренно не включаются: прохождение CAPTCHA
снимает их, чего сброшенное соединение никогда не позволило бы сделать.

## Запись блокировок в журнал {#write-the-bans-to-a-log}

Подпишитесь на `IpBanned` и `BanEscalated` с помощью `logging` из стандартной
библиотеки — в диспетчере событий, который вы передаёте `Firewall` и действиям:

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

`DesiredBlocklist.pushes()` — та же проверка, которую использует
[синхронизация с периферией](edge-firewalls.md#what-is-pushed): она пропускает
ручные блокировки и блокировки без срока действия, запрошенные этапом, и
отсеивает временные блокировки и блокировки этапов с собственным сроком
истечения, например суточную блокировку от [ловушки honeypot](honeypot.md) и
[проверок сканеров](scanner-probes.md). В противном случае они действовали бы
весь `bantime` fail2ban (неделю в примере ниже) вместо одних суток.
Эскалированная блокировка приходит как событие `BanEscalated`. Передайте
`BanIp` тот же диспетчер, чтобы ручные блокировки тоже записывались.

Каждая блокировка записывает строку вида
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7` в локальном времени
сервера.

## Настройка fail2ban {#configure-fail2ban}

На сервере создайте `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

и `/etc/fail2ban/jail.d/shieldon.local`:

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

- `logging` записывает время в локальном часовом поясе сервера, который и
  предполагает fail2ban; если ваше приложение работает в другом поясе,
  добавьте `logtimezone`.
- `backend = auto` заставляет читать файл; в дистрибутивах, где по умолчанию
  используется `systemd`, без этого параметра jail никогда не увидит журнал.
- `maxretry = 1`: одна строка — одна блокировка. `bantime` задаётся самим
  fail2ban: срок действия, установленный в Shieldon, сюда не передаётся, и
  снятие блокировки в Shieldon не снимает её в fail2ban. Снимите её и там:
  `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Добавьте свои адреса и адреса систем мониторинга в `ignoreip`.
- Проверьте фильтр командой
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` и конфигурацию
  командой `sudo fail2ban-client --test`.

## Смотрите также {#see-also}

- [Периферийные фаерволы](edge-firewalls.md): отправка тех же блокировок в CDN
  или облачный WAF.
- [Блокировки, разрешения и очистка](actions.md#events): события, которые
  отправляет Shieldon.
