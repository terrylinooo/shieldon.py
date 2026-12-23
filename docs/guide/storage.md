# Storage

[All documentation](README.md)

Shieldon keeps two kinds of state: records that must last (rules, logs,
settings, the edge sync's state) in a SQL database, and counters that
come and go (the filters' counts, CAPTCHA tokens, lookup budgets) in a
counter store every worker shares. This page covers the SQL stores on
each database, the counter stores, a cache of your own, and the tables.

## The SQL stores

Every SQL store takes a `Database`: a DB-API 2.0 connection with the
table prefix the stores share. The dialect and the placeholder style are
read from the driver:

| Database | Drivers |
|---|---|
| SQLite 3.24+ | `sqlite3`, in the standard library. |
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

On MySQL or PostgreSQL, open the connection with your driver; the rest is
the same:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **Transactions.** The connection must not be in autocommit mode:
  `Database` commits each statement as it runs, and groups some in one
  transaction (`db.atomically()`). Leave the transactions of the
  connection to it, and give the stores a connection of their own rather
  than your application's.
- **Threads.** Every statement holds a lock, so the threads of one
  process may share the connection when the driver allows it
  (`sqlite3.connect(check_same_thread=False)`). The ASGI middleware runs
  the firewall in worker threads, so this matters there; with a driver
  whose connections must stay in one thread, give each thread its own.
- **MySQL.** `SqlCounterStore` reads its new value through
  `LAST_INSERT_ID()` on the same connection: give the counter store a
  connection of its own. The upsert uses `VALUES(column)`, deprecated
  since MySQL 8.0.20 but still supported, so MariaDB and MySQL 5.7 keep
  working.
- **One database for every server.** Run `SqlSchema(db).create()` once
  per deploy; see [Running on several servers](several-servers.md).

`SqlSchema(db).statements()` returns the SQL it would run, for a
migration tool of your own; `drop()` removes the tables.

## The tables

The tables are the PHP package's, under the prefix you give `Database`
(`shieldon_` by default), so a Python app and a PHP app can share one
database:

| Table | What it holds | Store |
|---|---|---|
| `shieldon_rules` | Bans, allows, temporary bans and their escalation attempts. | `SqlRuleRepository` |
| `shieldon_logs` | Blocked requests, if you log them (see [Logging blocked requests](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Run-time settings. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Counters and the session pools. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | The edge sync's last run and what each provider holds. | `SqlEdgeStateRepository` |
| `shieldon_components` | The rule components built in the admin panel. | `SqlComponentRepository` |

Times are Unix timestamps, so no database time zone is involved. Session
ids are stored as SHA-256 hashes, never as they are.

## Counter stores

The filters, the CAPTCHA tokens, the slider's miss limit, the trusted
crawlers' lookup budgets, the scanner probes' counts and the alert
throttle all live in a `CounterStore`, which every worker and server must
share, or each counts on its own:

| Store | When |
|---|---|
| `SqlCounterStore(db, clock)` | The database: atomic, shared by every process that uses it. Schedule `counters.prune()` to delete expired rows. |
| `CacheCounterStore(cache, clock)` | A cache of your own (Redis, Memcached) behind the `Cache` contract. Each update is a read then a write, so requests racing on the same counter can lose a count; the cache's own expiry cleans up. |
| `InMemoryCounterStore(clock)` | One process only, for tests and scripts: every worker counts on its own. |

## A cache of your own

`CacheCounterStore` and `CachedResolver` (the DNS cache `RdnsRule` needs)
take any object with `get`, `set`, `delete` and `has`, the part of
PSR-16 Shieldon uses. Values are strings, integers, and lists and dicts
of those. Over Redis, for example:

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

A cache only for DNS answers need not be shared: a per-server cache only
looks up again.

## See also

- [Installation](installation.md#create-the-tables).
- [Running on several servers](several-servers.md): what must be shared.
- [Extending](extending.md#other-stores): stores of your own.
