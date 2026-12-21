# Bloqueos, autorizaciones y la limpieza

[Toda la documentación](README.md)

Lo que hace un administrador (bloquear una dirección, levantar un bloqueo,
autorizar una dirección, depurar lo que ha caducado) es una *acción*: una
pequeña clase que se construye una vez con sus almacenes y se llama con los
valores de la petición. Las acciones emiten un evento por cada cambio, de
modo que las [alertas](alerts.md), los registros y la
[sincronización perimetral](edge-firewalls.md) se mantienen al día. Esta
página cubre los bloqueos y las autorizaciones, la lectura de las reglas
almacenadas y de los registros, y la limpieza. El paquete PHP ofrece lo
mismo a través de su panel de administración, sus comandos Artisan y su API
REST; aquí usted las llama desde sus propias vistas de administración,
scripts o una shell.

## Bloqueos y autorizaciones {#bans-and-allows}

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

- Un bloqueo sustituye cualquier regla que tuviera la dirección, incluida
  una autorización, y viceversa. `UnbanIp` no toca una autorización y
  `RevokeAllow` no toca un bloqueo.
- Cada una lanza `ValueError` ante una dirección no válida o una duración
  fuera del intervalo de un segundo a cien años (omítala para un bloqueo
  permanente).
- Un bloqueo manual se rechaza, no se desafía: un CAPTCHA no puede
  levantarlo. Se envía a los [firewalls perimetrales](edge-firewalls.md),
  tenga o no caducidad.
- Después de `UnbanIp`, los filtros aún pueden desafiar a la dirección por
  lo que ya contaron; `ResetCounters` reinicia esos contadores.
- `KeepOffEdge(update)(["198.51.100.7"])` añade direcciones a
  `edge.never_block`, de modo que la siguiente sincronización perimetral las
  retira de todos los proveedores mientras el firewall las sigue
  bloqueando.
- `ArrangePipeline` almacena un nuevo orden de las etapas; consulte
  [Componentes de reglas](rule-components.md#changing-the-order-at-run-time).

## Las reglas almacenadas {#the-stored-rules}

El repositorio de reglas enumera lo que contiene, para una página de
administración propia:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Registrar las peticiones bloqueadas {#logging-blocked-requests}

Shieldon no escribe ningún registro por sí mismo: el `Firewall` emite
`VisitorBlocked` por cada petición bloqueada, y usted decide adónde va.
Para conservar los registros que guarda el paquete PHP, en la misma tabla,
añada una `LogEntry` a un `SqlLogRepository`:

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

El listener se ejecuta durante la petición. Durante un ataque eso supone
una escritura por cada petición bloqueada; para sacarlo de la ruta de la
petición, entregue el evento a una cola o a un hilo propio.

## La limpieza {#the-clean-up}

Prográmela en un solo servidor, nunca en la ruta de la petición:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` conserva todas las entradas del registro; si no, el valor
va de 1 a 36.500. Emite `ExpiredPruned`. Con varios servidores, ejecútela
en uno solo o rodéela con un bloqueo propio; consulte
[Ejecución en varios servidores](several-servers.md).

## Eventos {#events}

Cada acción emite su evento a través del dispatcher que usted le pasa:

| Evento | Cuándo |
|---|---|
| `VisitorBlocked` | El firewall bloqueó una petición (cualquier veredicto salvo permitir). |
| `IpBanned` | Se bloqueó una dirección: con `BanIp` (`manual` es verdadero), con un bloqueo temporal o con un bloqueo que pidió una etapa. |
| `BanEscalated` | Un bloqueo temporal pasó a ser permanente ([escalada](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | Un visitante resolvió el CAPTCHA (`ban_lifted` indica si se levantó un bloqueo). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` almacenó u olvidó ajustes. |
| `EdgeSynced` | Se ejecutó `SyncEdge`. |

`shieldon.dispatch.event_dispatcher.EventDispatcher` acepta mapas de
clases de evento a listeners y los ejecuta en orden. Sirve también
cualquier objeto con `dispatch(event)`, como un adaptador a las señales de
su framework.

## Véase también {#see-also}

- [Alertas](alerts.md): los listeners que envían las alertas de bloqueo.
- [fail2ban](fail2ban.md): un listener que escribe los bloqueos
  permanentes en un registro.
- [Almacenamiento](storage.md).
