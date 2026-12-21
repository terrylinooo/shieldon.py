# Speicher

[Gesamte Dokumentation](README.md)

Shieldon verwaltet zwei Arten von Zustand: Datensätze, die bestehen
bleiben müssen (Regeln, Protokolle, Einstellungen, der Zustand des
Edge-Abgleichs), in einer SQL-Datenbank, und kurzlebige Zähler (die
Zählungen der Filter, CAPTCHA-Token, Lookup-Budgets) in einem
Zählerspeicher, den alle Worker gemeinsam nutzen. Diese Seite behandelt
die SQL-Speicher für jede Datenbank, die Zählerspeicher, einen eigenen
Cache und die Tabellen.

## Die SQL-Speicher {#the-sql-stores}

Jeder SQL-Speicher erwartet eine `Database`: eine DB-API-2.0-Verbindung
mit dem Tabellenpräfix, das sich die Speicher teilen. Dialekt und
Platzhalterstil werden aus dem Treiber ermittelt:

| Datenbank | Treiber |
|---|---|
| SQLite 3.24+ | `sqlite3`, aus der Standardbibliothek. |
| MySQL 5.7+, MariaDB 10.3+ | PyMySQL, mysqlclient (`MySQLdb`), MySQL Connector, MariaDB Connector. |
| PostgreSQL 10+ | psycopg (3), psycopg2, pg8000. |

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository
from shieldon.storage.sql.sql_log_repository import SqlLogRepository
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()

rules = SqlRuleRepository(db, clock)
logs = SqlLogRepository(db)
settings_store = SqlSettingsRepository(db)
edge_state = SqlEdgeStateRepository(db)
counters = SqlCounterStore(db, clock)
```

Bei MySQL oder PostgreSQL öffnen Sie die Verbindung mit Ihrem Treiber;
alles Weitere bleibt gleich:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **Transaktionen.** Die Verbindung darf nicht im Autocommit-Modus sein:
  `Database` committet jede Anweisung bei ihrer Ausführung und fasst
  manche in einer Transaktion zusammen (`db.atomically()`). Überlassen Sie
  ihr die Transaktionen der Verbindung und geben Sie den Speichern eine
  eigene Verbindung statt der Ihrer Anwendung.
- **Threads.** Jede Anweisung hält einen Lock, sodass die Threads eines
  Prozesses die Verbindung gemeinsam nutzen können, sofern der Treiber das
  erlaubt (`sqlite3.connect(check_same_thread=False)`). Die
  ASGI-Middleware führt die Firewall in Worker-Threads aus, dort ist das
  also relevant; bei einem Treiber, dessen Verbindungen in einem Thread
  bleiben müssen, geben Sie jedem Thread eine eigene.
- **MySQL.** `SqlCounterStore` liest seinen neuen Wert über
  `LAST_INSERT_ID()` auf derselben Verbindung: Geben Sie dem
  Zählerspeicher eine eigene Verbindung. Der Upsert verwendet
  `VALUES(column)`, das seit MySQL 8.0.20 als veraltet gilt, aber weiterhin
  unterstützt wird, sodass MariaDB und MySQL 5.7 weiter funktionieren.
- **Eine Datenbank für alle Server.** Führen Sie `SqlSchema(db).create()`
  einmal pro Deployment aus; siehe
  [Betrieb auf mehreren Servern](several-servers.md).

`SqlSchema(db).statements()` gibt das SQL zurück, das ausgeführt würde –
für ein eigenes Migrationswerkzeug; `drop()` entfernt die Tabellen.

## Die Tabellen {#the-tables}

Die Tabellen sind die des PHP-Pakets, mit dem Präfix, das Sie `Database`
übergeben (standardmäßig `shieldon_`), sodass sich eine Python-App und
eine PHP-App eine Datenbank teilen können:

| Tabelle | Inhalt | Speicher |
|---|---|---|
| `shieldon_rules` | Sperren, Freigaben, temporäre Sperren und deren Eskalationsversuche. | `SqlRuleRepository` |
| `shieldon_logs` | Blockierte Anfragen, sofern Sie sie protokollieren (siehe [Blockierte Anfragen protokollieren](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Laufzeiteinstellungen. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Zähler und die Session-Pools. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | Der letzte Lauf des Edge-Abgleichs und was jeder Anbieter enthält. | `SqlEdgeStateRepository` |

Zeitangaben sind Unix-Zeitstempel, sodass keine Zeitzone der Datenbank im
Spiel ist. Session-IDs werden als SHA-256-Hashes gespeichert, niemals im
Klartext.

## Zählerspeicher {#counter-stores}

Die Filter, die CAPTCHA-Token, das Fehlerlimit des Sliders, die
Lookup-Budgets der vertrauenswürdigen Crawler, die Zählungen der
Scanner-Probes und die Drosselung der Benachrichtigungen liegen alle in
einem `CounterStore`, den jeder Worker und jeder Server gemeinsam nutzen
muss – andernfalls zählt jeder für sich:

| Speicher | Wann |
|---|---|
| `SqlCounterStore(db, clock)` | Die Datenbank: atomar, gemeinsam genutzt von jedem Prozess, der sie verwendet. Planen Sie `counters.prune()` ein, um abgelaufene Zeilen zu löschen. |
| `CacheCounterStore(cache, clock)` | Ein eigener Cache (Redis, Memcached) hinter dem `Cache`-Vertrag. Jede Aktualisierung ist ein Lesen gefolgt von einem Schreiben, sodass bei gleichzeitigen Anfragen auf denselben Zähler eine Zählung verloren gehen kann; der Ablauf des Caches räumt selbst auf. |
| `InMemoryCounterStore(clock)` | Nur ein Prozess, für Tests und Skripte: Jeder Worker zählt für sich. |

## Ein eigener Cache {#a-cache-of-your-own}

`CacheCounterStore` und `CachedResolver` (der DNS-Cache, den `RdnsRule`
benötigt) akzeptieren jedes Objekt mit `get`, `set`, `delete` und `has` –
dem Teil von PSR-16, den Shieldon nutzt. Werte sind Strings, Ganzzahlen
sowie Listen und Dicts daraus. Zum Beispiel über Redis:

```python
import json

import redis

from shieldon.dns.cached_resolver import CachedResolver
from shieldon.dns.system_resolver import SystemResolver
from shieldon.inspection.rules.rdns_rule import RdnsRule
from shieldon.storage.cache.cache_counter_store import CacheCounterStore


class RedisCache:
    """Shieldon's Cache contract over redis-py, values kept as JSON."""

    def __init__(self, client: redis.Redis) -> None:
        self._redis = client

    def get(self, key: str, default: object = None) -> object:
        value = self._redis.get(key)
        return default if value is None else json.loads(value)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        return bool(self._redis.set(key, json.dumps(value), ex=ttl if ttl and ttl > 0 else None))

    def delete(self, key: str) -> bool:
        self._redis.delete(key)
        return True

    def has(self, key: str) -> bool:
        return bool(self._redis.exists(key))


cache = RedisCache(redis.Redis(host="127.0.0.1", port=6379))
counters = CacheCounterStore(cache, clock)
rdns = RdnsRule(CachedResolver(SystemResolver(), cache), deny=["example-bad-host.net"])
```

Ein Cache nur für DNS-Antworten muss nicht gemeinsam genutzt werden: Ein
Cache pro Server führt lediglich erneut einen Lookup durch.

## Siehe auch {#see-also}

- [Installation](installation.md#create-the-tables).
- [Betrieb auf mehreren Servern](several-servers.md): was gemeinsam
  genutzt werden muss.
- [Erweitern](extending.md#other-stores): eigene Speicher.
