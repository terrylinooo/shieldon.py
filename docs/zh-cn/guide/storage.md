# 存储

[全部文档](README.md)

Shieldon 保存两类状态：需要长期保留的记录（规则、日志、设置、边缘同步的状态）保存在 SQL 数据库中；随时产生和过期的计数（过滤器的计数、验证码令牌、查询预算）保存在所有 Worker 共享的计数器存储中。本页介绍各数据库上的 SQL 存储、计数器存储、自定义缓存以及数据表。

## SQL 存储 {#the-sql-stores}

每个 SQL 存储都接受一个 `Database`：即一个 DB-API 2.0 连接，以及各存储共用的数据表前缀。SQL 方言和占位符风格会从驱动中读取：

| 数据库 | 驱动 |
|---|---|
| SQLite 3.24+ | `sqlite3`，位于标准库中。 |
| MySQL 5.7+、MariaDB 10.3+ | PyMySQL、mysqlclient（`MySQLdb`）、MySQL Connector、MariaDB Connector。 |
| PostgreSQL 10+ | psycopg (3)、psycopg2、pg8000。 |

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

使用 MySQL 或 PostgreSQL 时，用你的驱动打开连接即可，其余部分完全相同：

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **事务。** 连接不能处于自动提交（autocommit）模式：`Database` 会在每条语句执行时提交，并将部分语句合并到一个事务中（`db.atomically()`）。请将连接的事务管理交给它，并为这些存储提供一个独立的连接，而不是使用应用自身的连接。
- **线程。** 每条语句都会持有一把锁，因此在驱动允许的情况下（`sqlite3.connect(check_same_thread=False)`），同一进程中的多个线程可以共用该连接。ASGI 中间件会在工作线程中运行防火墙，因此这一点在该场景下尤为重要；如果驱动要求连接只能在单个线程中使用，请为每个线程提供各自的连接。
- **MySQL。** `SqlCounterStore` 会在同一连接上通过 `LAST_INSERT_ID()` 读取新值：请为计数器存储提供一个独立的连接。upsert 使用的 `VALUES(column)` 自 MySQL 8.0.20 起已被弃用，但仍受支持，因此 MariaDB 和 MySQL 5.7 仍可正常运行。
- **所有服务器共用一个数据库。** 每次部署时运行一次 `SqlSchema(db).create()`；请参阅[在多台服务器上运行](several-servers.md)。

`SqlSchema(db).statements()` 会返回它将要执行的 SQL，便于接入你自己的迁移工具；`drop()` 会删除这些数据表。

## 数据表 {#the-tables}

这些数据表与 PHP 版扩展包的数据表相同，使用你传给 `Database` 的前缀（默认为 `shieldon_`），因此 Python 应用和 PHP 应用可以共用同一个数据库：

| 数据表 | 保存内容 | 存储 |
|---|---|---|
| `shieldon_rules` | 封禁、放行、临时封禁及其升级尝试次数。 | `SqlRuleRepository` |
| `shieldon_logs` | 被拦截的请求（如果你记录了它们，请参阅[记录被拦截的请求](actions.md#logging-blocked-requests)）。 | `SqlLogRepository` |
| `shieldon_settings` | 运行时设置。 | `SqlSettingsRepository` |
| `shieldon_counters`、`shieldon_pool_members` | 计数器与会话池。 | `SqlCounterStore` |
| `shieldon_edge_syncs`、`shieldon_edge_entries` | 边缘同步的最近一次运行，以及每个服务商当前持有的条目。 | `SqlEdgeStateRepository` |

时间均为 Unix 时间戳，因此不涉及数据库时区。会话 ID 以 SHA-256 哈希形式保存，绝不会保存原值。

## 计数器存储 {#counter-stores}

过滤器、验证码令牌、滑块的失败次数限制、可信爬虫的查询预算、扫描器探测的计数以及告警限流都保存在 `CounterStore` 中，所有 Worker 和服务器都必须共享它，否则各自只会单独计数：

| 存储 | 适用场景 |
|---|---|
| `SqlCounterStore(db, clock)` | 数据库：原子操作，由使用它的所有进程共享。请定时运行 `counters.prune()` 删除已过期的行。 |
| `CacheCounterStore(cache, clock)` | 实现了 `Cache` 约定的自定义缓存（Redis、Memcached）。每次更新都是先读后写，因此对同一计数器的并发请求可能会丢失计数；清理工作由缓存自身的过期机制完成。 |
| `InMemoryCounterStore(clock)` | 仅限单个进程，适用于测试和脚本：每个 Worker 都会各自单独计数。 |

## 自定义缓存 {#a-cache-of-your-own}

`CacheCounterStore` 和 `CachedResolver`（`RdnsRule` 所需的 DNS 缓存）接受任何具有 `get`、`set`、`delete` 和 `has` 方法的对象，即 Shieldon 所使用的 PSR-16 子集。值可以是字符串、整数，以及由它们组成的列表和字典。以 Redis 为例：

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

仅用于缓存 DNS 应答的缓存无需共享：每台服务器各自的缓存只是会多查询一次而已。

## 另请参阅 {#see-also}

- [安装](installation.md#create-the-tables)。
- [在多台服务器上运行](several-servers.md)：哪些内容必须共享。
- [扩展开发](extending.md#other-stores)：自定义存储。
