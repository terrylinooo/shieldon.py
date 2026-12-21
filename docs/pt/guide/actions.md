# Banimentos, permissões e a limpeza

[Toda a documentação](README.md)

O que um administrador faz (banir um endereço, suspender um banimento,
permitir um endereço, remover o que expirou) é uma *ação*: uma pequena classe
que você constrói uma vez com seus armazenamentos e chama com os valores da
requisição. As ações disparam um evento para cada alteração, de modo que
[alertas](alerts.md), logs e a [sincronização com a borda](edge-firewalls.md)
acompanham. Esta página trata de banimentos e permissões, da leitura das
regras armazenadas e dos logs, e da limpeza. O pacote PHP oferece o mesmo pelo
painel administrativo, pelos comandos Artisan e pela API REST; aqui você as
chama a partir das suas próprias views de administração, de scripts ou de um
shell.

## Banimentos e permissões {#bans-and-allows}

```python
from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp
from shieldon.dispatch.event_dispatcher import EventDispatcher

events = EventDispatcher()  # or the one your alerts listen to

BanIp(rules, clock, events)("203.0.113.7")  # for good
BanIp(rules, clock, events)("203.0.113.8", 86400)  # for a day
UnbanIp(rules, events)("203.0.113.8")  # the lifted ban, or None
AllowIp(rules, clock, events)("198.51.100.7")  # skips every later stage
RevokeAllow(rules, events)("198.51.100.7")  # the revoked allow, or None
ResetCounters(pipeline, events)("192.0.2.10")  # the filters start counting over
```

- Um banimento substitui qualquer regra que o endereço tinha, inclusive uma
  permissão, e vice-versa. `UnbanIp` não mexe em uma permissão, e
  `RevokeAllow` não mexe em um banimento.
- Cada uma lança `ValueError` para um endereço inválido ou para uma duração
  fora do intervalo de um segundo a cem anos (omita-a para um banimento
  permanente).
- Um banimento manual é recusado, não desafiado: um CAPTCHA não consegue
  suspendê-lo. Ele é enviado aos [firewalls de borda](edge-firewalls.md), com
  ou sem expiração.
- Depois de `UnbanIp`, os filtros ainda podem desafiar o endereço pelo que já
  contaram; `ResetCounters` zera essas contagens.
- `KeepOffEdge(update)(["198.51.100.7"])` adiciona endereços a
  `edge.never_block`, de modo que a próxima sincronização com a borda os
  remove de todos os provedores enquanto o firewall continua a bani-los.
- `ArrangePipeline` armazena uma nova ordem dos estágios; veja
  [Componentes de regras](rule-components.md#changing-the-order-at-run-time).

## As regras armazenadas {#the-stored-rules}

O repositório de regras lista o que contém, para uma página de administração
sua:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Registro das requisições bloqueadas {#logging-blocked-requests}

O Shieldon não grava nenhum log por conta própria: o `Firewall` dispara
`VisitorBlocked` para cada requisição bloqueada, e você decide para onde ele
vai. Para manter os mesmos logs que o pacote PHP mantém, na mesma tabela,
adicione um `LogEntry` a um `SqlLogRepository`:

```python
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

logs = SqlLogRepository(db)


def log_blocked(event: VisitorBlocked) -> None:
    logs.append(LogEntry.from_verdict(event.visitor, event.verdict, event.occurred_at))


events = EventDispatcher({VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

for entry in logs.query(LogQuery(ip="203.0.113.7", limit=20)):
    print(entry.occurred_at, entry.action.value, entry.reason, entry.path)
```

O listener é executado durante a requisição. Durante um ataque, isso significa
uma escrita por requisição bloqueada; para tirá-lo do caminho da requisição,
repasse o evento a uma fila ou a uma thread sua.

## A limpeza {#the-clean-up}

Agende-a em um único servidor, nunca no caminho da requisição:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` mantém todas as entradas de log; caso contrário, o valor vai
de 1 a 36.500. Ela dispara `ExpiredPruned`. Com vários servidores, execute-a
em apenas um ou envolva-a com um lock seu; veja
[Execução em vários servidores](several-servers.md).

## Eventos {#events}

Toda ação dispara seu evento pelo dispatcher que você lhe passa:

| Evento | Quando |
|---|---|
| `VisitorBlocked` | O firewall bloqueou uma requisição (qualquer veredicto exceto permitir). |
| `IpBanned` | Um endereço foi banido: por `BanIp` (`manual` é verdadeiro), por um banimento temporário ou por um banimento solicitado por um estágio. |
| `BanEscalated` | Um banimento temporário se tornou permanente ([escalonamento](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | Um visitante resolveu o CAPTCHA (`ban_lifted` indica se um banimento foi suspenso). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` armazenou ou descartou configurações. |
| `EdgeSynced` | `SyncEdge` foi executado. |

`shieldon.dispatch.event_dispatcher.EventDispatcher` recebe mapas de classes de
evento para listeners e os executa em ordem. Qualquer objeto com
`dispatch(event)` serve no lugar dele, como um adaptador para os signals do seu
framework.

## Veja também {#see-also}

- [Alertas](alerts.md): os listeners que enviam alertas de banimento.
- [fail2ban](fail2ban.md): um listener que grava banimentos permanentes em um
  log.
- [Armazenamento](storage.md).
