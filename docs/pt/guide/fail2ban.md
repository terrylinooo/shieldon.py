# Bloqueio no servidor com fail2ban

[Toda a documentação](README.md)

O Shieldon não altera o firewall do próprio servidor (iptables, nftables).
Esta página mostra como um único servidor acessado diretamente pelos
visitantes ainda pode descartar endereços banidos antes que cheguem ao
Python: um listener seu grava cada banimento permanente em um log, e o
[fail2ban](https://github.com/fail2ban/fail2ban) o lê.

## Quando usar {#when-to-use-it}

Alterar o firewall do servidor exige root, que a sua aplicação web nunca
deve ter, e atrás de uma CDN, de um balanceador de carga ou de um proxy
reverso o servidor só vê o endereço do proxy, de modo que um banimento ali
bloquearia o proxy e, com ele, todos os visitantes. Atrás de uma borda, use
[Firewalls de borda](edge-firewalls.md) em vez disso.

O fail2ban roda como root por conta própria e lê um log. Grave uma linha
por banimento permanente em um log exclusivo para isso. Banimentos
temporários ficam de fora de propósito: resolver o CAPTCHA os remove, o que
uma conexão descartada nunca conseguiria fazer.

## Grave os banimentos em um log {#write-the-bans-to-a-log}

Escute `IpBanned` e `BanEscalated` com o `logging` da biblioteca padrão, no
dispatcher que você passa ao `Firewall` e às ações:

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

`DesiredBlocklist.pushes()` é o teste que a
[sincronização com a borda](edge-firewalls.md#what-is-pushed) usa: ele
aceita banimentos manuais e banimentos solicitados por um estágio sem
expiração, e deixa de fora banimentos temporários e os banimentos de um
estágio que expiram sozinhos, como o dia do [honeypot](honeypot.md) e das
[sondas de scanner](scanner-probes.md). Caso contrário, eles durariam o
`bantime` do fail2ban (uma semana, abaixo) em vez de um dia. Um banimento
escalonado chega como `BanEscalated`. Passe o mesmo dispatcher a `BanIp`
para que os banimentos manuais também sejam gravados.

Cada banimento grava uma linha como
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`, no horário
local do servidor.

## Configure o fail2ban {#configure-fail2ban}

No servidor, `/etc/fail2ban/filter.d/shieldon.conf`:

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

- O `logging` grava os horários no fuso horário local do servidor, que é o
  que o fail2ban pressupõe; se a sua aplicação roda em outro fuso,
  adicione `logtimezone`.
- `backend = auto` lê o arquivo; em distribuições cujo padrão é `systemd`,
  sem isso a jail nunca vê o log.
- `maxretry = 1`: uma linha é um banimento. O `bantime` é do próprio
  fail2ban: uma expiração definida no Shieldon não é repassada, e remover
  um banimento no Shieldon não o remove no fail2ban. Remova-o lá também:
  `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- Coloque os seus próprios endereços e os do seu monitoramento em
  `ignoreip`.
- Verifique o filtro com
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` e a configuração
  com `sudo fail2ban-client --test`.

## Veja também {#see-also}

- [Firewalls de borda](edge-firewalls.md): os mesmos banimentos enviados a
  uma CDN ou a um WAF de nuvem.
- [Banimentos, permissões e a limpeza](actions.md#events): os eventos que o
  Shieldon dispara.
