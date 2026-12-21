# 저장소

[전체 문서](README.md)

Shieldon은 두 종류의 상태를 보관합니다. 오래 유지해야 하는 레코드(규칙, 로그, 설정, 엣지 동기화 상태)는 SQL 데이터베이스에, 생겼다 사라지는 카운터(필터 카운트, CAPTCHA 토큰, 조회 예산)는 모든 워커가 공유하는 카운터 저장소에 보관합니다. 이 페이지에서는 데이터베이스별 SQL 저장소, 카운터 저장소, 직접 구성하는 캐시, 그리고 테이블을 설명합니다.

## SQL 저장소 {#the-sql-stores}

모든 SQL 저장소는 `Database`를 받습니다. 이는 DB-API 2.0 연결에 저장소들이 공유하는 테이블 접두사를 묶은 것입니다. SQL 방언과 플레이스홀더 형식은 드라이버에서 읽어 옵니다:

| 데이터베이스 | 드라이버 |
|---|---|
| SQLite 3.24+ | 표준 라이브러리의 `sqlite3`. |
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

MySQL이나 PostgreSQL에서는 해당 드라이버로 연결을 열면 되며, 나머지는 동일합니다:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **트랜잭션.** 연결은 autocommit 모드여서는 안 됩니다. `Database`는 각 구문을 실행할 때마다 커밋하며, 일부 구문은 하나의 트랜잭션(`db.atomically()`)으로 묶습니다. 연결의 트랜잭션 관리는 `Database`에 맡기고, 저장소에는 애플리케이션의 연결이 아닌 전용 연결을 제공하십시오.
- **스레드.** 모든 구문은 잠금을 잡으므로, 드라이버가 허용한다면(`sqlite3.connect(check_same_thread=False)`) 한 프로세스의 스레드들이 연결을 공유할 수 있습니다. ASGI 미들웨어는 방화벽을 워커 스레드에서 실행하므로 이 점이 중요합니다. 연결이 하나의 스레드에 머물러야 하는 드라이버라면 스레드마다 별도의 연결을 제공하십시오.
- **MySQL.** `SqlCounterStore`는 같은 연결에서 `LAST_INSERT_ID()`로 새 값을 읽으므로 카운터 저장소에는 전용 연결을 제공하십시오. upsert는 MySQL 8.0.20부터 지원 중단(deprecated)되었지만 여전히 지원되는 `VALUES(column)`을 사용하므로 MariaDB와 MySQL 5.7에서도 계속 동작합니다.
- **모든 서버에 하나의 데이터베이스.** `SqlSchema(db).create()`는 배포할 때마다 한 번 실행하십시오. [여러 서버에서 실행하기](several-servers.md)를 참고하십시오.

`SqlSchema(db).statements()`는 실행할 SQL을 반환하므로 직접 사용하는 마이그레이션 도구에 활용할 수 있으며, `drop()`은 테이블을 삭제합니다.

## 테이블 {#the-tables}

테이블은 PHP 패키지의 테이블과 같으며, `Database`에 지정한 접두사(기본값 `shieldon_`)가 붙습니다. 따라서 Python 앱과 PHP 앱이 하나의 데이터베이스를 공유할 수 있습니다:

| 테이블 | 보관하는 내용 | 저장소 |
|---|---|---|
| `shieldon_rules` | 차단, 허용, 임시 차단 및 단계적 차단 시도 횟수. | `SqlRuleRepository` |
| `shieldon_logs` | 차단된 요청(로그를 남기는 경우; [차단된 요청 로깅](actions.md#logging-blocked-requests) 참조). | `SqlLogRepository` |
| `shieldon_settings` | 런타임 설정. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | 카운터와 세션 풀. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | 엣지 동기화의 마지막 실행과 각 제공업체가 보유한 항목. | `SqlEdgeStateRepository` |

시간은 Unix 타임스탬프로 저장되므로 데이터베이스 시간대는 관여하지 않습니다. 세션 ID는 원래 값 그대로가 아니라 SHA-256 해시로 저장됩니다.

## 카운터 저장소 {#counter-stores}

필터, CAPTCHA 토큰, 슬라이더의 오답 횟수 제한, 신뢰할 수 있는 크롤러의 조회 예산, 스캐너 프로브의 카운트, 알림 제한(throttle)은 모두 `CounterStore`에 저장됩니다. 모든 워커와 서버가 이를 공유해야 하며, 그렇지 않으면 각자 따로 집계합니다:

| 저장소 | 사용 시점 |
|---|---|
| `SqlCounterStore(db, clock)` | 데이터베이스: 원자적이며, 이를 사용하는 모든 프로세스가 공유합니다. 만료된 행을 삭제하도록 `counters.prune()`을 스케줄링하십시오. |
| `CacheCounterStore(cache, clock)` | `Cache` 계약을 구현한 직접 구성한 캐시(Redis, Memcached). 각 갱신이 읽기 후 쓰기로 이루어지므로, 같은 카운터를 두고 경쟁하는 요청에서 카운트가 누락될 수 있습니다. 정리는 캐시 자체의 만료가 처리합니다. |
| `InMemoryCounterStore(clock)` | 단일 프로세스 전용으로, 테스트와 스크립트에 사용합니다. 모든 워커가 각자 따로 집계합니다. |

## 직접 구성하는 캐시 {#a-cache-of-your-own}

`CacheCounterStore`와 `CachedResolver`(`RdnsRule`에 필요한 DNS 캐시)는 Shieldon이 사용하는 PSR-16의 일부인 `get`, `set`, `delete`, `has` 메서드를 가진 객체라면 무엇이든 받습니다. 값은 문자열, 정수, 그리고 이들로 이루어진 리스트와 딕셔너리입니다. 예를 들어 Redis를 사용하면 다음과 같습니다:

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

DNS 응답 전용 캐시는 공유할 필요가 없습니다. 서버별 캐시는 조회를 다시 할 뿐입니다.

## 함께 보기 {#see-also}

- [설치](installation.md#create-the-tables).
- [여러 서버에서 실행하기](several-servers.md): 공유해야 하는 것.
- [확장하기](extending.md#other-stores): 직접 구현하는 저장소.
