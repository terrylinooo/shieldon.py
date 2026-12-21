# Almacenamiento

[Toda la documentación](README.md)

Shieldon guarda dos tipos de estado: los registros que deben perdurar
(reglas, registros de actividad, ajustes, el estado de la sincronización
perimetral) en una base de datos SQL, y los contadores que van y vienen
(los recuentos de los filtros, los tokens de CAPTCHA, los presupuestos de
consultas) en un almacén de contadores que comparten todos los workers.
Esta página cubre los almacenes SQL en cada base de datos, los almacenes
de contadores, una caché propia y las tablas.

## Los almacenes SQL {#the-sql-stores}

Cada almacén SQL recibe un `Database`: una conexión DB-API 2.0 con el
prefijo de tabla que comparten los almacenes. El dialecto y el estilo de
marcadores de posición se leen del driver:

| Base de datos | Drivers |
|---|---|
| SQLite 3.24+ | `sqlite3`, en la biblioteca estándar. |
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

En MySQL o PostgreSQL, abra la conexión con su driver; el resto es igual:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **Transacciones.** La conexión no debe estar en modo autocommit:
  `Database` confirma cada sentencia a medida que se ejecuta y agrupa
  algunas en una sola transacción (`db.atomically()`). Déjele a él las
  transacciones de la conexión y dé a los almacenes una conexión propia en
  lugar de la de su aplicación.
- **Hilos.** Cada sentencia mantiene un bloqueo, de modo que los hilos de
  un proceso pueden compartir la conexión cuando el driver lo permite
  (`sqlite3.connect(check_same_thread=False)`). El middleware ASGI ejecuta
  el firewall en hilos de trabajo, así que esto importa ahí; con un driver
  cuyas conexiones deban permanecer en un solo hilo, dé a cada hilo la
  suya.
- **MySQL.** `SqlCounterStore` lee su nuevo valor mediante
  `LAST_INSERT_ID()` en la misma conexión: dé al almacén de contadores una
  conexión propia. El upsert usa `VALUES(column)`, obsoleto desde MySQL
  8.0.20 pero aún admitido, de modo que MariaDB y MySQL 5.7 siguen
  funcionando.
- **Una sola base de datos para todos los servidores.** Ejecute
  `SqlSchema(db).create()` una vez por despliegue; consulte
  [Ejecución en varios servidores](several-servers.md).

`SqlSchema(db).statements()` devuelve el SQL que ejecutaría, para una
herramienta de migraciones propia; `drop()` elimina las tablas.

## Las tablas {#the-tables}

Las tablas son las del paquete PHP, con el prefijo que usted pasa a
`Database` (`shieldon_` por defecto), de modo que una aplicación Python y
una aplicación PHP pueden compartir una base de datos:

| Tabla | Qué contiene | Almacén |
|---|---|---|
| `shieldon_rules` | Bloqueos, autorizaciones, bloqueos temporales y sus intentos de escalada. | `SqlRuleRepository` |
| `shieldon_logs` | Peticiones bloqueadas, si las registra (consulte [Registrar las peticiones bloqueadas](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Ajustes en tiempo de ejecución. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Contadores y los grupos de sesiones. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | La última ejecución de la sincronización perimetral y lo que contiene cada proveedor. | `SqlEdgeStateRepository` |

Las horas son marcas de tiempo Unix, por lo que no interviene ninguna zona
horaria de la base de datos. Los identificadores de sesión se almacenan
como hashes SHA-256, nunca tal cual.

## Almacenes de contadores {#counter-stores}

Los filtros, los tokens de CAPTCHA, el límite de fallos del rompecabezas deslizante, los
presupuestos de consultas de los rastreadores de confianza, los recuentos
de las sondas de escáneres y la limitación de las alertas residen en un
`CounterStore`, que todos los workers y servidores deben compartir; de lo
contrario, cada uno cuenta por su cuenta:

| Almacén | Cuándo |
|---|---|
| `SqlCounterStore(db, clock)` | La base de datos: atómico, compartido por todos los procesos que lo usan. Programe `counters.prune()` para eliminar las filas caducadas. |
| `CacheCounterStore(cache, clock)` | Una caché propia (Redis, Memcached) detrás del contrato `Cache`. Cada actualización es una lectura seguida de una escritura, por lo que peticiones simultáneas sobre el mismo contador pueden perder un recuento; la propia caducidad de la caché se encarga de la limpieza. |
| `InMemoryCounterStore(clock)` | Un solo proceso, para pruebas y scripts: cada worker cuenta por su cuenta. |

## Una caché propia {#a-cache-of-your-own}

`CacheCounterStore` y `CachedResolver` (la caché DNS que necesita
`RdnsRule`) aceptan cualquier objeto con `get`, `set`, `delete` y `has`, la
parte de PSR-16 que usa Shieldon. Los valores son cadenas, enteros, y
listas y diccionarios de ellos. Sobre Redis, por ejemplo:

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

Una caché solo para respuestas DNS no necesita compartirse: una caché por
servidor simplemente vuelve a consultar.

## Véase también {#see-also}

- [Instalación](installation.md#create-the-tables).
- [Ejecución en varios servidores](several-servers.md): lo que debe
  compartirse.
- [Extensión](extending.md#other-stores): almacenes propios.
