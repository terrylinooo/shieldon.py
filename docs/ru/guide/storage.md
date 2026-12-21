# Хранилище

[Вся документация](README.md)

Shieldon хранит состояние двух видов: долговременные записи (правила, журналы,
настройки, состояние синхронизации с периферией) — в SQL-базе данных, а
кратковременные счётчики (счётчики фильтров, токены CAPTCHA, бюджеты
DNS-запросов) — в хранилище счётчиков, общем для всех воркеров. На этой
странице описаны SQL-хранилища для каждой базы данных, хранилища счётчиков,
собственный кеш и таблицы.

## SQL-хранилища {#the-sql-stores}

Каждое SQL-хранилище принимает `Database` — соединение DB-API 2.0 с общим для
всех хранилищ префиксом таблиц. Диалект и стиль плейсхолдеров определяются по
драйверу:

| База данных | Драйверы |
|---|---|
| SQLite 3.24+ | `sqlite3` из стандартной библиотеки. |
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

Для MySQL или PostgreSQL откройте соединение своим драйвером; всё остальное
не меняется:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **Транзакции.** Соединение не должно работать в режиме autocommit:
  `Database` фиксирует каждый оператор по мере выполнения и объединяет
  некоторые из них в одну транзакцию (`db.atomically()`). Оставьте управление
  транзакциями соединения ему и выделите хранилищам отдельное соединение, а
  не соединение вашего приложения.
- **Потоки.** Каждый оператор выполняется под блокировкой, поэтому потоки
  одного процесса могут разделять соединение, если драйвер это допускает
  (`sqlite3.connect(check_same_thread=False)`). ASGI-middleware запускает
  файрвол в рабочих потоках, поэтому там это важно; если соединения драйвера
  должны оставаться в одном потоке, дайте каждому потоку своё соединение.
- **MySQL.** `SqlCounterStore` читает новое значение через `LAST_INSERT_ID()`
  в том же соединении: выделите хранилищу счётчиков отдельное соединение.
  Upsert использует `VALUES(column)`, который объявлен устаревшим начиная с
  MySQL 8.0.20, но по-прежнему поддерживается, поэтому MariaDB и MySQL 5.7
  продолжают работать.
- **Одна база данных для всех серверов.** Запускайте
  `SqlSchema(db).create()` один раз за деплой; см.
  [Работа на нескольких серверах](several-servers.md).

`SqlSchema(db).statements()` возвращает SQL, который был бы выполнен, — для
вашего собственного инструмента миграций; `drop()` удаляет таблицы.

## Таблицы {#the-tables}

Таблицы те же, что и у PHP-пакета, с префиксом, который вы передаёте
`Database` (по умолчанию `shieldon_`), поэтому Python-приложение и
PHP-приложение могут использовать одну базу данных:

| Таблица | Что в ней хранится | Хранилище |
|---|---|---|
| `shieldon_rules` | Блокировки, разрешения, временные блокировки и их попытки эскалации. | `SqlRuleRepository` |
| `shieldon_logs` | Заблокированные запросы, если вы их журналируете (см. [Журналирование заблокированных запросов](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Настройки времени выполнения. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Счётчики и пулы сессий. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | Последний запуск синхронизации с периферией и то, что хранится у каждого провайдера. | `SqlEdgeStateRepository` |

Время хранится в виде Unix-меток, поэтому часовой пояс базы данных не
задействован. Идентификаторы сессий хранятся в виде хешей SHA-256 и никогда —
в исходном виде.

## Хранилища счётчиков {#counter-stores}

Фильтры, токены CAPTCHA, лимит промахов слайдера, бюджеты DNS-запросов
доверенных краулеров, счётчики проверок сканеров и ограничение частоты
оповещений — всё это хранится в `CounterStore`, который должен быть общим для
всех воркеров и серверов, иначе каждый будет считать сам по себе:

| Хранилище | Когда использовать |
|---|---|
| `SqlCounterStore(db, clock)` | База данных: атомарно, общее для всех процессов, которые её используют. Запускайте `counters.prune()` по расписанию, чтобы удалять истёкшие строки. |
| `CacheCounterStore(cache, clock)` | Ваш собственный кеш (Redis, Memcached) за контрактом `Cache`. Каждое обновление — это чтение, а затем запись, поэтому конкурирующие запросы к одному счётчику могут потерять единицу счёта; очисткой занимается механизм истечения срока самого кеша. |
| `InMemoryCounterStore(clock)` | Только один процесс, для тестов и скриптов: каждый воркер считает сам по себе. |

## Собственный кеш {#a-cache-of-your-own}

`CacheCounterStore` и `CachedResolver` (DNS-кеш, который нужен `RdnsRule`)
принимают любой объект с методами `get`, `set`, `delete` и `has` — той частью
PSR-16, которую использует Shieldon. Значения — строки, целые числа, а также
списки и словари из них. Например, поверх Redis:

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

Кеш только для DNS-ответов не обязательно делать общим: при отдельном кеше на
каждом сервере запросы просто выполняются повторно.

## См. также {#see-also}

- [Установка](installation.md#create-the-tables).
- [Работа на нескольких серверах](several-servers.md): что должно быть общим.
- [Расширение функциональности](extending.md#other-stores): собственные хранилища.
