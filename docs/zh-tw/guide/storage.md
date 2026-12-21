# 儲存區

[所有文件](README.md)

Shieldon 保存兩種狀態：必須長期保留的紀錄（規則、日誌、設定、邊緣同步的狀態）存放在 SQL 資料庫中；而來來去去的計數器（過濾器的計數、驗證碼權杖、查詢預算）則存放在所有 worker 共用的計數器儲存區中。本頁說明各種資料庫上的 SQL 儲存區、計數器儲存區、自訂快取，以及資料表。

## SQL 儲存區 {#the-sql-stores}

每個 SQL 儲存區都接受一個 `Database`：一個 DB-API 2.0 連線，加上各儲存區共用的資料表前綴。SQL 方言與參數佔位符的格式會從驅動程式讀取：

| 資料庫 | 驅動程式 |
|---|---|
| SQLite 3.24+ | `sqlite3`，內建於標準函式庫。 |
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

在 MySQL 或 PostgreSQL 上，請使用您的驅動程式開啟連線；其餘部分完全相同：

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **交易。** 連線不能處於自動提交（autocommit）模式：`Database` 會在每個陳述式執行時提交，並將部分陳述式合併在同一筆交易中（`db.atomically()`）。請將連線的交易交給它管理，並提供儲存區專屬的連線，而不要與您的應用程式共用連線。
- **執行緒。** 每個陳述式都會持有一把鎖，因此在驅動程式允許的情況下（`sqlite3.connect(check_same_thread=False)`），同一處理程序中的執行緒可以共用連線。ASGI 中介層會在 worker 執行緒中執行防火牆，所以這點在那裡很重要；若驅動程式的連線必須留在單一執行緒中，請為每個執行緒提供各自的連線。
- **MySQL。** `SqlCounterStore` 會在同一連線上透過 `LAST_INSERT_ID()` 讀取新值：請為計數器儲存區提供專屬的連線。upsert 使用 `VALUES(column)`，這個語法自 MySQL 8.0.20 起已被棄用但仍受支援，因此 MariaDB 與 MySQL 5.7 仍可正常運作。
- **所有伺服器共用一個資料庫。** 每次部署時執行一次 `SqlSchema(db).create()`；請參閱[在多台伺服器上執行](several-servers.md)。

`SqlSchema(db).statements()` 會回傳它將要執行的 SQL，方便您交給自己的遷移工具；`drop()` 則會移除資料表。

## 資料表 {#the-tables}

這些資料表與 PHP 套件的相同，並使用您提供給 `Database` 的前綴（預設為 `shieldon_`），因此 Python 應用程式與 PHP 應用程式可以共用同一個資料庫：

| 資料表 | 保存內容 | 儲存區 |
|---|---|---|
| `shieldon_rules` | 封鎖、允許、暫時封鎖及其升級嘗試次數。 | `SqlRuleRepository` |
| `shieldon_logs` | 遭阻擋的請求（若您有記錄它們，請參閱[記錄遭阻擋的請求](actions.md#logging-blocked-requests)）。 | `SqlLogRepository` |
| `shieldon_settings` | 執行期設定。 | `SqlSettingsRepository` |
| `shieldon_counters`、`shieldon_pool_members` | 計數器與 Session 池。 | `SqlCounterStore` |
| `shieldon_edge_syncs`、`shieldon_edge_entries` | 邊緣同步最近一次執行的結果，以及各供應商上保存的內容。 | `SqlEdgeStateRepository` |

時間皆以 Unix 時間戳記儲存，因此不會牽涉資料庫的時區。Session ID 以 SHA-256 雜湊值儲存，絕不會以原始值保存。

## 計數器儲存區 {#counter-stores}

過濾器、驗證碼權杖、滑塊的錯誤次數上限、受信任爬蟲的查詢預算、掃描器探測的計數，以及警示的頻率限制，全都存放在 `CounterStore` 中；所有 worker 與伺服器都必須共用它，否則各自只會分開計數：

| 儲存區 | 適用時機 |
|---|---|
| `SqlCounterStore(db, clock)` | 資料庫：具原子性，由所有使用它的處理程序共用。請排程執行 `counters.prune()` 以刪除過期的資料列。 |
| `CacheCounterStore(cache, clock)` | 透過 `Cache` 介面使用您自己的快取（Redis、Memcached）。每次更新都是先讀後寫，因此同時更新同一計數器的請求可能會漏算一次；過期資料由快取本身的到期機制清理。 |
| `InMemoryCounterStore(clock)` | 僅限單一處理程序，供測試與腳本使用：每個 worker 都會各自計數。 |

## 自訂快取 {#a-cache-of-your-own}

`CacheCounterStore` 與 `CachedResolver`（`RdnsRule` 所需的 DNS 快取）接受任何具備 `get`、`set`、`delete` 與 `has` 的物件，也就是 Shieldon 所使用的 PSR-16 子集。值可以是字串、整數，以及由這些組成的 list 與 dict。以 Redis 為例：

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

僅用於 DNS 查詢結果的快取不需要共用：每台伺服器各自的快取頂多只是重新查詢一次。

## 延伸閱讀 {#see-also}

- [安裝](installation.md#create-the-tables)。
- [在多台伺服器上執行](several-servers.md)：哪些東西必須共用。
- [擴充功能](extending.md#other-stores)：自訂儲存區。
