# Ban, consensi e pulizia

[Tutta la documentazione](README.md)

Ciò che fa un amministratore (bannare un indirizzo, rimuovere un ban,
consentirne uno, eliminare ciò che è scaduto) è un'*azione*: una piccola
classe che costruisci una volta con i suoi store e chiami con i valori
della richiesta. Le azioni emettono un evento per ogni modifica, così
[avvisi](alerts.md), log e la [sincronizzazione edge](edge-firewalls.md)
si adeguano. Questa pagina tratta ban e consensi, la lettura delle
regole salvate e dei log, e la pulizia. Il pacchetto PHP offre le stesse
funzioni tramite il pannello di amministrazione, i comandi Artisan e
l'API REST; qui le richiami dalle tue viste di amministrazione, dai tuoi
script o da una shell.

## Ban e consensi {#bans-and-allows}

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

- Un ban sostituisce qualsiasi regola avesse l'indirizzo, compreso un
  consenso, e viceversa. `UnbanIp` non tocca un consenso e
  `RevokeAllow` non tocca un ban.
- Ciascuna solleva `ValueError` per un indirizzo non valido o per una
  durata al di fuori dell'intervallo da un secondo a cento anni (omettila
  per un ban definitivo).
- Un indirizzo bannato manualmente viene rifiutato, non sottoposto a una
  sfida: un CAPTCHA non può rimuovere il ban. Viene inviato ai [firewall edge](edge-firewalls.md),
  con o senza scadenza.
- Dopo `UnbanIp` i filtri possono ancora sottoporre a una sfida l'indirizzo
  per ciò che hanno conteggiato; `ResetCounters` azzera quei conteggi.
- `KeepOffEdge(update)(["198.51.100.7"])` aggiunge indirizzi a
  `edge.never_block`, così la successiva sincronizzazione edge li rimuove
  da ogni provider mentre il firewall continua a bannarli.
- `ArrangePipeline` salva un nuovo ordine delle fasi; consulta
  [Componenti delle regole](rule-components.md#changing-the-order-at-run-time).

## Le regole salvate {#the-stored-rules}

Il repository delle regole elenca ciò che contiene, per una tua pagina di
amministrazione:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Registrare le richieste bloccate {#logging-blocked-requests}

Shieldon non scrive alcun log da solo: il `Firewall` emette
`VisitorBlocked` per ogni richiesta bloccata e sei tu a decidere dove va.
Per conservare i log che conserva il pacchetto PHP, nella stessa tabella,
aggiungi una `LogEntry` a un `SqlLogRepository`:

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

Il listener viene eseguito durante la richiesta. Durante un attacco ciò
significa una scrittura per ogni richiesta bloccata; per tenerla fuori dal
percorso della richiesta, passa invece l'evento a una tua coda o a un tuo
thread.

## La pulizia {#the-clean-up}

Pianificala su un solo server, mai nel percorso della richiesta:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` conserva ogni voce di log; altrimenti il valore va da 1 a
36.500. Emette `ExpiredPruned`. Con più server, eseguila su uno solo,
oppure proteggila con un tuo lock; consulta
[Esecuzione su più server](several-servers.md).

## Eventi {#events}

Ogni azione emette il proprio evento tramite il dispatcher che le passi:

| Evento | Quando |
|---|---|
| `VisitorBlocked` | Il firewall ha bloccato una richiesta (qualsiasi verdetto tranne allow). |
| `IpBanned` | Un indirizzo è stato bannato: da `BanIp` (`manual` è true), da un ban temporaneo o da un ban richiesto da una fase. |
| `BanEscalated` | Un ban temporaneo è diventato permanente ([escalation](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | Un visitatore ha risolto il CAPTCHA (`ban_lifted` indica se è stato rimosso un ban). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` ha salvato o dimenticato impostazioni. |
| `EdgeSynced` | `SyncEdge` è stato eseguito. |

`shieldon.dispatch.event_dispatcher.EventDispatcher` accetta mappe da
classi di eventi a listener e li esegue in ordine. In alternativa va bene
qualsiasi oggetto con `dispatch(event)`, ad esempio un adattatore per i
segnali del tuo framework.

## Vedi anche {#see-also}

- [Avvisi](alerts.md): i listener che inviano gli avvisi sui ban.
- [fail2ban](fail2ban.md): un listener che scrive i ban permanenti in un
  log.
- [Archiviazione](storage.md).
