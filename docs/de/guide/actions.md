# Sperren, Freigaben und die Bereinigung

[Gesamte Dokumentation](README.md)

Was ein Administrator tut (eine Adresse sperren, eine Sperre aufheben,
eine Adresse freigeben, Abgelaufenes bereinigen), ist eine *Aktion*: eine
kleine Klasse, die Sie einmal mit ihren Speichern erzeugen und mit den
Werten der Anfrage aufrufen. Die Aktionen lösen bei jeder Änderung ein
Ereignis aus, sodass [Benachrichtigungen](alerts.md), Protokolle und der
[Edge-Abgleich](edge-firewalls.md) folgen. Diese Seite behandelt Sperren
und Freigaben, das Auslesen der gespeicherten Regeln und der Protokolle
sowie die Bereinigung. Das PHP-Paket bietet dasselbe über sein
Admin-Panel, Artisan-Befehle und seine REST-API; hier rufen Sie die
Aktionen aus Ihren eigenen Admin-Views, Skripten oder einer Shell auf.

## Sperren und Freigaben {#bans-and-allows}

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

- Eine Sperre ersetzt jede Regel, die die Adresse hatte, auch eine
  Freigabe, und umgekehrt. `UnbanIp` lässt eine Freigabe unangetastet,
  `RevokeAllow` eine Sperre.
- Jede Aktion löst `ValueError` aus, wenn die Adresse ungültig ist oder die
  Dauer außerhalb von einer Sekunde bis hundert Jahren liegt (lassen Sie
  sie für eine dauerhafte Sperre weg).
- Eine manuelle Sperre wird abgewiesen, nicht mit einer Challenge
  beantwortet: Ein CAPTCHA kann sie nicht aufheben. Sie wird an die
  [Edge-Firewalls](edge-firewalls.md) übertragen, mit oder ohne Ablauf.
- Nach `UnbanIp` können die Filter die Adresse aufgrund ihrer bisherigen
  Zählung weiterhin herausfordern; `ResetCounters` setzt diese Zähler
  zurück.
- `KeepOffEdge(update)(["198.51.100.7"])` fügt Adressen zu
  `edge.never_block` hinzu, sodass der nächste Edge-Abgleich sie bei jedem
  Anbieter entfernt, während die Firewall sie weiterhin sperrt.
- `ArrangePipeline` speichert eine neue Reihenfolge der Stufen; siehe
  [Regelkomponenten](rule-components.md#changing-the-order-at-run-time).

## Die gespeicherten Regeln {#the-stored-rules}

Das Regel-Repository listet auf, was es enthält – etwa für eine eigene
Admin-Seite:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Blockierte Anfragen protokollieren {#logging-blocked-requests}

Shieldon schreibt von sich aus kein Protokoll: Die `Firewall` löst für
jede blockierte Anfrage `VisitorBlocked` aus, und Sie entscheiden, wohin
das Ereignis geht. Um dieselben Protokolle wie das PHP-Paket in derselben
Tabelle zu führen, hängen Sie einen `LogEntry` an ein `SqlLogRepository`
an:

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

Der Listener läuft während der Anfrage. Bei einem Angriff bedeutet das
einen Schreibvorgang pro blockierter Anfrage; um ihn aus dem
Anfragepfad herauszuhalten, übergeben Sie das Ereignis stattdessen an eine
eigene Queue oder einen eigenen Thread.

## Die Bereinigung {#the-clean-up}

Planen Sie sie auf einem Server ein, niemals im Anfragepfad:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` behält jeden Protokolleintrag; andernfalls liegt der Wert
zwischen 1 und 36.500. Die Aktion löst `ExpiredPruned` aus. Bei mehreren
Servern führen Sie sie auf einem davon aus oder halten selbst eine Sperre
(Lock) darum; siehe
[Betrieb auf mehreren Servern](several-servers.md).

## Ereignisse {#events}

Jede Aktion löst ihr Ereignis über den Dispatcher aus, den Sie ihr
übergeben:

| Ereignis | Wann |
|---|---|
| `VisitorBlocked` | Die Firewall hat eine Anfrage blockiert (jede Entscheidung außer allow). |
| `IpBanned` | Eine Adresse wurde gesperrt: durch `BanIp` (`manual` ist true), eine temporäre Sperre oder eine von einer Stufe angeforderte Sperre. |
| `BanEscalated` | Eine temporäre Sperre wurde dauerhaft ([Eskalation](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | Ein Besucher hat das CAPTCHA gelöst (`ban_lifted` gibt an, ob eine Sperre aufgehoben wurde). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` hat Einstellungen gespeichert oder verworfen. |
| `EdgeSynced` | `SyncEdge` wurde ausgeführt. |

`shieldon.dispatch.event_dispatcher.EventDispatcher` nimmt Zuordnungen von
Ereignisklassen zu Listenern entgegen und führt diese der Reihe nach aus.
Stattdessen genügt jedes Objekt mit `dispatch(event)`, etwa ein Adapter
zu den Signalen Ihres Frameworks.

## Siehe auch {#see-also}

- [Benachrichtigungen](alerts.md): die Listener, die
  Sperrbenachrichtigungen senden.
- [fail2ban](fail2ban.md): ein Listener, der dauerhafte Sperren in ein
  Protokoll schreibt.
- [Speicher](storage.md).
