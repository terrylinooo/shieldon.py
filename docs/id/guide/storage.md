# Penyimpanan

[Semua dokumentasi](README.md)

Shieldon menyimpan dua jenis state: catatan yang harus bertahan lama (rule,
log, pengaturan, state sinkronisasi edge) di database SQL, dan penghitung yang
datang dan pergi (hitungan filter, token CAPTCHA, anggaran pencarian) di
penyimpanan penghitung (counter store) yang dibagikan oleh setiap worker.
Halaman ini membahas penyimpanan SQL pada setiap database, penyimpanan
penghitung, cache milik Anda sendiri, dan tabel-tabelnya.

## Penyimpanan SQL {#the-sql-stores}

Setiap penyimpanan SQL menerima sebuah `Database`: koneksi DB-API 2.0 beserta
prefiks tabel yang dipakai bersama oleh semua penyimpanan. Dialek dan gaya
placeholder dibaca dari driver:

| Database | Driver |
|---|---|
| SQLite 3.24+ | `sqlite3`, di pustaka standar. |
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

Pada MySQL atau PostgreSQL, buka koneksi dengan driver Anda; selebihnya sama:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **Transaksi.** Koneksi tidak boleh berada dalam mode autocommit:
  `Database` melakukan commit setiap pernyataan saat dijalankan, dan
  mengelompokkan beberapa pernyataan dalam satu transaksi
  (`db.atomically()`). Serahkan pengelolaan transaksi koneksi kepadanya, dan
  berikan penyimpanan koneksi tersendiri, bukan koneksi milik aplikasi Anda.
- **Thread.** Setiap pernyataan memegang lock, sehingga thread-thread dalam
  satu proses dapat berbagi koneksi jika driver mengizinkannya
  (`sqlite3.connect(check_same_thread=False)`). Middleware ASGI menjalankan
  firewall di thread worker, jadi hal ini penting di sana; dengan driver yang
  koneksinya harus tetap berada di satu thread, berikan koneksi tersendiri
  untuk setiap thread.
- **MySQL.** `SqlCounterStore` membaca nilai barunya melalui
  `LAST_INSERT_ID()` pada koneksi yang sama: berikan penyimpanan penghitung
  koneksi tersendiri. Upsert-nya memakai `VALUES(column)`, yang sudah usang
  sejak MySQL 8.0.20 tetapi masih didukung, sehingga MariaDB dan MySQL 5.7
  tetap berfungsi.
- **Satu database untuk semua server.** Jalankan `SqlSchema(db).create()`
  sekali per deploy; lihat [Berjalan di beberapa server](several-servers.md).

`SqlSchema(db).statements()` mengembalikan SQL yang akan dijalankannya, untuk
alat migrasi milik Anda sendiri; `drop()` menghapus tabel-tabelnya.

## Tabel-tabelnya {#the-tables}

Tabel-tabelnya sama dengan milik paket PHP, di bawah prefiks yang Anda berikan
kepada `Database` (`shieldon_` secara bawaan), sehingga aplikasi Python dan
aplikasi PHP dapat berbagi satu database:

| Tabel | Isinya | Penyimpanan |
|---|---|---|
| `shieldon_rules` | Pemblokiran, izin, pemblokiran sementara, dan percobaan eskalasinya. | `SqlRuleRepository` |
| `shieldon_logs` | Permintaan yang diblokir, jika Anda mencatatnya (lihat [Mencatat permintaan yang diblokir](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Pengaturan run-time. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Penghitung dan pool sesi. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | Eksekusi terakhir sinkronisasi edge dan apa yang disimpan setiap penyedia. | `SqlEdgeStateRepository` |

Waktu disimpan sebagai timestamp Unix, sehingga zona waktu database tidak
berpengaruh. ID sesi disimpan sebagai hash SHA-256, tidak pernah dalam bentuk
aslinya.

## Penyimpanan penghitung {#counter-stores}

Filter, token CAPTCHA, batas kesalahan slider, anggaran pencarian crawler
tepercaya, hitungan probe pemindai, dan pembatas peringatan semuanya berada di
sebuah `CounterStore`, yang harus dibagikan oleh setiap worker dan server; jika
tidak, masing-masing akan menghitung sendiri-sendiri:

| Penyimpanan | Kapan |
|---|---|
| `SqlCounterStore(db, clock)` | Database: atomik, dibagikan oleh setiap proses yang menggunakannya. Jadwalkan `counters.prune()` untuk menghapus baris yang kedaluwarsa. |
| `CacheCounterStore(cache, clock)` | Cache milik Anda sendiri (Redis, Memcached) di balik kontrak `Cache`. Setiap pembaruan adalah baca lalu tulis, sehingga permintaan yang berlomba pada penghitung yang sama dapat kehilangan hitungan; masa kedaluwarsa milik cache itu sendiri yang membersihkannya. |
| `InMemoryCounterStore(clock)` | Hanya satu proses, untuk pengujian dan skrip: setiap worker menghitung sendiri-sendiri. |

## Cache milik Anda sendiri {#a-cache-of-your-own}

`CacheCounterStore` dan `CachedResolver` (cache DNS yang dibutuhkan
`RdnsRule`) menerima objek apa pun yang memiliki `get`, `set`, `delete`, dan
`has`, yaitu bagian dari PSR-16 yang digunakan Shieldon. Nilainya berupa
string, integer, serta list dan dict yang berisi keduanya. Misalnya, di atas
Redis:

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

Cache yang hanya untuk jawaban DNS tidak perlu dibagikan: cache per server
hanya akan melakukan pencarian ulang.

## Lihat juga {#see-also}

- [Instalasi](installation.md#create-the-tables).
- [Berjalan di beberapa server](several-servers.md): apa yang harus dibagikan.
- [Memperluas Shieldon](extending.md#other-stores): penyimpanan milik Anda
  sendiri.
