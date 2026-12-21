# Блокировки, разрешения и очистка

[Вся документация](README.md)

Всё, что делает администратор (блокирует адрес, снимает блокировку, разрешает
адрес, удаляет истёкшие записи), — это *действие* (action): небольшой класс,
который вы один раз создаёте с его хранилищами и вызываете со значениями из
запроса. Действия отправляют событие для каждого изменения, поэтому
[оповещения](alerts.md), журналы и
[синхронизация с периферией](edge-firewalls.md) следуют за ними. На этой странице
описаны блокировки и разрешения, чтение сохранённых правил и журналов, а также
очистка. PHP-пакет предоставляет то же самое через панель администратора,
Artisan-команды и REST API; здесь вы вызываете действия из собственных
административных представлений, скриптов или из оболочки.

## Блокировки и разрешения {#bans-and-allows}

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

- Блокировка заменяет любое правило, которое было у адреса, включая
  разрешение, и наоборот. `UnbanIp` не трогает разрешение, а `RevokeAllow` —
  блокировку.
- Каждое действие выбрасывает `ValueError` для некорректного адреса или для
  длительности вне диапазона от одной секунды до ста лет (для бессрочной
  блокировки не указывайте её).
- Ручная блокировка означает отказ, а не проверку: CAPTCHA не может её снять.
  Она передаётся на [периферийные файрволы](edge-firewalls.md) — со сроком действия
  или без него.
- После `UnbanIp` фильтры всё ещё могут отправлять адрес на проверку из-за
  того, что они успели насчитать; `ResetCounters` сбрасывает эти счётчики.
- `KeepOffEdge(update)(["198.51.100.7"])` добавляет адреса в
  `edge.never_block`, поэтому следующая синхронизация с периферией снимает их у
  каждого провайдера, хотя файрвол продолжает их блокировать.
- `ArrangePipeline` сохраняет новый порядок этапов; см.
  [Компоненты правил](rule-components.md#changing-the-order-at-run-time).

## Сохранённые правила {#the-stored-rules}

Репозиторий правил выводит список того, что в нём хранится, — для вашей
собственной административной страницы:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Журналирование заблокированных запросов {#logging-blocked-requests}

Сам по себе Shieldon журналов не пишет: `Firewall` отправляет событие
`VisitorBlocked` для каждого заблокированного запроса, а куда его направить,
решаете вы. Чтобы вести те же журналы, что и PHP-пакет, в той же таблице,
добавляйте `LogEntry` в `SqlLogRepository`:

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

Слушатель выполняется во время запроса. Во время атаки это одна запись на
каждый заблокированный запрос; чтобы вынести её из пути обработки запроса,
передавайте событие в собственную очередь или поток.

## Очистка {#the-clean-up}

Запускайте её по расписанию на одном сервере и никогда — в пути обработки
запроса:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` сохраняет все записи журнала; в остальных случаях значение — от
1 до 36 500. Действие отправляет событие `ExpiredPruned`. При нескольких
серверах запускайте его на одном из них или оборачивайте собственной
блокировкой (lock); см.
[Работа на нескольких серверах](several-servers.md).

## События {#events}

Каждое действие отправляет своё событие через переданный ему диспетчер:

| Событие | Когда |
|---|---|
| `VisitorBlocked` | Файрвол заблокировал запрос (любой вердикт, кроме allow). |
| `IpBanned` | Адрес заблокирован: через `BanIp` (`manual` равно true), временной блокировкой или блокировкой, которую запросил этап. |
| `BanEscalated` | Временная блокировка стала постоянной ([эскалация](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | Посетитель решил CAPTCHA (`ban_lifted` показывает, была ли снята блокировка). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` сохранил или удалил настройки. |
| `EdgeSynced` | Выполнен `SyncEdge`. |

`shieldon.dispatch.event_dispatcher.EventDispatcher` принимает словари,
сопоставляющие классы событий со слушателями, и вызывает слушателей по
порядку. Вместо него подойдёт любой объект с методом `dispatch(event)`,
например адаптер к сигналам вашего фреймворка.

## См. также {#see-also}

- [Оповещения](alerts.md): слушатели, отправляющие оповещения о блокировках.
- [fail2ban](fail2ban.md): слушатель, записывающий постоянные блокировки в
  журнал.
- [Хранилище](storage.md).
