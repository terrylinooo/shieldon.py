# Depolama

[Tüm dokümantasyon](README.md)

Shieldon iki tür durum tutar: kalıcı olması gereken kayıtlar (kurallar,
günlükler, ayarlar, edge senkronizasyonunun durumu) bir SQL veritabanında;
gelip geçici sayaçlar (filtrelerin sayımları, CAPTCHA belirteçleri, sorgu
bütçeleri) ise tüm işçi süreçlerin paylaştığı bir sayaç deposunda. Bu sayfa
her veritabanındaki SQL depolarını, sayaç depolarını, kendi önbelleğinizi ve
tabloları ele alır.

## SQL depoları {#the-sql-stores}

Her SQL deposu bir `Database` alır: depoların paylaştığı tablo önekiyle
birlikte bir DB-API 2.0 bağlantısı. SQL lehçesi ve yer tutucu stili
sürücüden okunur:

| Veritabanı | Sürücüler |
|---|---|
| SQLite 3.24+ | Standart kütüphanedeki `sqlite3`. |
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

MySQL veya PostgreSQL'de bağlantıyı kendi sürücünüzle açın; gerisi
aynıdır:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **İşlemler (transactions).** Bağlantı autocommit modunda olmamalıdır:
  `Database` her ifadeyi çalıştırdığı anda commit eder ve bazılarını tek
  bir işlemde gruplar (`db.atomically()`). Bağlantının işlemlerini ona
  bırakın ve depolara uygulamanızınkini değil, kendilerine ait bir
  bağlantı verin.
- **İş parçacıkları.** Her ifade bir kilit tutar; bu nedenle sürücü izin
  veriyorsa aynı sürecin iş parçacıkları bağlantıyı paylaşabilir
  (`sqlite3.connect(check_same_thread=False)`). ASGI ara katman yazılımı
  güvenlik duvarını işçi iş parçacıklarında çalıştırdığından bu orada
  önemlidir; bağlantıları tek bir iş parçacığında kalması gereken bir
  sürücüde her iş parçacığına kendi bağlantısını verin.
- **MySQL.** `SqlCounterStore` yeni değerini aynı bağlantı üzerinde
  `LAST_INSERT_ID()` ile okur: sayaç deposuna kendine ait bir bağlantı
  verin. Upsert işlemi `VALUES(column)` kullanır; bu, MySQL 8.0.20'den beri
  kullanımdan kaldırılmış (deprecated) olsa da hâlâ desteklenmektedir,
  böylece MariaDB ve MySQL 5.7 çalışmaya devam eder.
- **Tüm sunucular için tek veritabanı.** `SqlSchema(db).create()` komutunu
  her dağıtımda bir kez çalıştırın; bkz.
  [Birden fazla sunucuda çalıştırma](several-servers.md).

`SqlSchema(db).statements()`, kendi geçiş (migration) aracınız için
çalıştıracağı SQL'i döndürür; `drop()` tabloları kaldırır.

## Tablolar {#the-tables}

Tablolar PHP paketininkilerle aynıdır ve `Database`'e verdiğiniz önekin
altındadır (varsayılan olarak `shieldon_`); böylece bir Python uygulaması
ile bir PHP uygulaması tek bir veritabanını paylaşabilir:

| Tablo | Ne tutar | Depo |
|---|---|---|
| `shieldon_rules` | Yasaklar, izinler, geçici yasaklar ve bunların kademeli yükseltme denemeleri. | `SqlRuleRepository` |
| `shieldon_logs` | Günlüğe kaydediyorsanız engellenen istekler (bkz. [Engellenen isteklerin günlüğe kaydedilmesi](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Çalışma zamanı ayarları. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Sayaçlar ve oturum havuzları. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | Edge senkronizasyonunun son çalışması ve her sağlayıcının tuttukları. | `SqlEdgeStateRepository` |

Zamanlar Unix zaman damgalarıdır; dolayısıyla veritabanının saat dilimi
işin içine girmez. Oturum kimlikleri olduğu gibi değil, her zaman SHA-256
özetleri olarak saklanır.

## Sayaç depoları {#counter-stores}

Filtreler, CAPTCHA belirteçleri, kaydırmalı bulmacanın hatalı deneme
sınırı, güvenilir tarayıcı botların sorgu bütçeleri, tarayıcı
yoklamalarının sayımları ve uyarı kısıtlaması bir `CounterStore` içinde
yaşar; tüm işçi süreçler ve sunucular bunu paylaşmalıdır, aksi hâlde her
biri kendi başına sayar:

| Depo | Ne zaman |
|---|---|
| `SqlCounterStore(db, clock)` | Veritabanı: atomiktir ve onu kullanan tüm süreçler tarafından paylaşılır. Süresi dolan satırları silmek için `counters.prune()` çağrısını zamanlayın. |
| `CacheCounterStore(cache, clock)` | `Cache` sözleşmesinin arkasındaki kendi önbelleğiniz (Redis, Memcached). Her güncelleme önce bir okuma, sonra bir yazmadır; bu nedenle aynı sayaç üzerinde yarışan istekler bir sayımı kaybedebilir; temizliği önbelleğin kendi süre sonu mekanizması yapar. |
| `InMemoryCounterStore(clock)` | Yalnızca tek bir süreç, testler ve betikler için: her işçi süreç kendi başına sayar. |

## Kendi önbelleğiniz {#a-cache-of-your-own}

`CacheCounterStore` ve `CachedResolver` (`RdnsRule`'un ihtiyaç duyduğu DNS
önbelleği), Shieldon'un kullandığı PSR-16 bölümü olan `get`, `set`,
`delete` ve `has` yöntemlerine sahip herhangi bir nesneyi kabul eder.
Değerler dizeler, tamsayılar ve bunlardan oluşan listeler ve sözlüklerdir.
Örneğin Redis üzerinde:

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

Yalnızca DNS yanıtları için kullanılan bir önbelleğin paylaşılması
gerekmez: sunucu başına bir önbellek yalnızca sorguyu yeniden yapar.

## Ayrıca bakınız {#see-also}

- [Kurulum](installation.md#create-the-tables).
- [Birden fazla sunucuda çalıştırma](several-servers.md): neyin paylaşılması
  gerektiği.
- [Genişletme](extending.md#other-stores): kendi depolarınız.
