# Archiviazione

[Tutta la documentazione](README.md)

Shieldon conserva due tipi di stato: i record che devono durare (regole,
log, impostazioni, lo stato della sincronizzazione edge) in un database
SQL, e i contatori che vanno e vengono (i conteggi dei filtri, i token
CAPTCHA, i budget di lookup) in uno store dei contatori condiviso da tutti
i worker. Questa pagina tratta gli store SQL su ciascun database, gli
store dei contatori, una cache personalizzata e le tabelle.

## Gli store SQL {#the-sql-stores}

Ogni store SQL accetta un `Database`: una connessione DB-API 2.0 con il
prefisso delle tabelle condiviso dagli store. Il dialetto e lo stile dei
placeholder vengono letti dal driver:

| Database | Driver |
|---|---|
| SQLite 3.24+ | `sqlite3`, nella libreria standard. |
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

Su MySQL o PostgreSQL, apri la connessione con il tuo driver; il resto è
identico:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **Transazioni.** La connessione non deve essere in modalità autocommit:
  `Database` esegue il commit di ogni istruzione man mano che la esegue, e
  ne raggruppa alcune in un'unica transazione (`db.atomically()`). Lascia
  a lui le transazioni della connessione, e passa agli store una
  connessione dedicata anziché quella della tua applicazione.
- **Thread.** Ogni istruzione acquisisce un lock, quindi i thread di uno
  stesso processo possono condividere la connessione quando il driver lo
  consente (`sqlite3.connect(check_same_thread=False)`). Il middleware
  ASGI esegue il firewall in thread worker, quindi lì questo conta; con un
  driver le cui connessioni devono restare in un solo thread, dai a ogni
  thread la propria.
- **MySQL.** `SqlCounterStore` legge il nuovo valore tramite
  `LAST_INSERT_ID()` sulla stessa connessione: dai allo store dei
  contatori una connessione dedicata. L'upsert usa `VALUES(column)`,
  deprecato da MySQL 8.0.20 ma ancora supportato, così MariaDB e MySQL 5.7
  continuano a funzionare.
- **Un unico database per tutti i server.** Esegui
  `SqlSchema(db).create()` una volta per deploy; consulta
  [Esecuzione su più server](several-servers.md).

`SqlSchema(db).statements()` restituisce l'SQL che eseguirebbe, per un
tuo strumento di migrazione; `drop()` rimuove le tabelle.

## Le tabelle {#the-tables}

Le tabelle sono quelle del pacchetto PHP, con il prefisso che passi a
`Database` (`shieldon_` per impostazione predefinita), così un'app Python
e un'app PHP possono condividere lo stesso database:

| Tabella | Contenuto | Store |
|---|---|---|
| `shieldon_rules` | Ban, consensi, ban temporanei e i relativi tentativi di escalation. | `SqlRuleRepository` |
| `shieldon_logs` | Richieste bloccate, se le registri (consulta [Registrare le richieste bloccate](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Impostazioni di runtime. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Contatori e pool di sessioni. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | L'ultima esecuzione della sincronizzazione edge e ciò che contiene ciascun provider. | `SqlEdgeStateRepository` |

Gli orari sono timestamp Unix, quindi non entra in gioco alcun fuso orario
del database. Gli ID di sessione sono salvati come hash SHA-256, mai in
chiaro.

## Store dei contatori {#counter-stores}

I filtri, i token CAPTCHA, il limite di errori dello slider, i budget di
lookup dei crawler attendibili, i conteggi delle sonde degli scanner e il
throttle degli avvisi risiedono tutti in un `CounterStore`, che ogni
worker e server deve condividere, altrimenti ciascuno conta per conto
proprio:

| Store | Quando |
|---|---|
| `SqlCounterStore(db, clock)` | Il database: atomico, condiviso da ogni processo che lo usa. Pianifica `counters.prune()` per eliminare le righe scadute. |
| `CacheCounterStore(cache, clock)` | Una tua cache (Redis, Memcached) dietro il contratto `Cache`. Ogni aggiornamento è una lettura seguita da una scrittura, quindi richieste concorrenti sullo stesso contatore possono perdere un conteggio; la scadenza propria della cache si occupa della pulizia. |
| `InMemoryCounterStore(clock)` | Un solo processo, per test e script: ogni worker conta per conto proprio. |

## Una cache personalizzata {#a-cache-of-your-own}

`CacheCounterStore` e `CachedResolver` (la cache DNS di cui ha bisogno
`RdnsRule`) accettano qualsiasi oggetto con `get`, `set`, `delete` e
`has`, la parte di PSR-16 usata da Shieldon. I valori sono stringhe,
interi, e liste e dizionari di questi. Ad esempio, su Redis:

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

Una cache usata solo per le risposte DNS non deve essere condivisa: una
cache per singolo server si limita a ripetere il lookup.

## Vedi anche {#see-also}

- [Installazione](installation.md#create-the-tables).
- [Esecuzione su più server](several-servers.md): cosa deve essere condiviso.
- [Estensione](extending.md#other-stores): store personalizzati.
