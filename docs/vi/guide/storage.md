# Lưu trữ

[Tất cả tài liệu](README.md)

Shieldon giữ hai loại trạng thái: các bản ghi cần tồn tại lâu dài (quy tắc,
nhật ký, thiết lập, trạng thái của đồng bộ edge) trong một cơ sở dữ liệu SQL,
và các bộ đếm đến rồi đi (số đếm của các bộ lọc, token CAPTCHA, hạn mức tra
cứu) trong một kho đếm mà mọi worker dùng chung. Trang này trình bày các kho
SQL trên từng loại cơ sở dữ liệu, các kho đếm, bộ nhớ đệm (cache) của riêng
bạn, và các bảng.

## Các kho SQL {#the-sql-stores}

Mọi kho SQL đều nhận một `Database`: một kết nối DB-API 2.0 kèm tiền tố bảng
mà các kho dùng chung. Phương ngữ SQL và kiểu placeholder được đọc từ driver:

| Cơ sở dữ liệu | Driver |
|---|---|
| SQLite 3.24+ | `sqlite3`, có sẵn trong thư viện chuẩn. |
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

Với MySQL hoặc PostgreSQL, hãy mở kết nối bằng driver của bạn; phần còn lại
giữ nguyên:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **Transaction.** Kết nối không được ở chế độ autocommit: `Database` commit
  từng câu lệnh ngay khi chạy, và gom một số câu lệnh vào một transaction
  (`db.atomically()`). Hãy để nó quản lý transaction của kết nối, và cấp cho
  các kho một kết nối riêng thay vì kết nối của ứng dụng.
- **Luồng (thread).** Mỗi câu lệnh đều giữ một khóa, nên các luồng của cùng
  một tiến trình có thể dùng chung kết nối khi driver cho phép
  (`sqlite3.connect(check_same_thread=False)`). Middleware ASGI chạy tường lửa
  trong các luồng worker, nên điều này quan trọng ở đó; với một driver mà kết
  nối phải ở yên trong một luồng, hãy cấp cho mỗi luồng một kết nối riêng.
- **MySQL.** `SqlCounterStore` đọc giá trị mới của nó qua `LAST_INSERT_ID()`
  trên cùng kết nối: hãy cấp cho kho đếm một kết nối riêng. Câu lệnh upsert
  dùng `VALUES(column)`, vốn đã bị đánh dấu lỗi thời (deprecated) từ MySQL
  8.0.20 nhưng vẫn được hỗ trợ, nhờ đó MariaDB và MySQL 5.7 vẫn hoạt động.
- **Một cơ sở dữ liệu cho mọi máy chủ.** Chạy `SqlSchema(db).create()` một
  lần cho mỗi lần deploy; xem [Chạy trên nhiều máy chủ](several-servers.md).

`SqlSchema(db).statements()` trả về các câu SQL mà nó sẽ chạy, dành cho công
cụ migration của riêng bạn; `drop()` xóa các bảng.

## Các bảng {#the-tables}

Các bảng chính là các bảng của gói PHP, nằm dưới tiền tố mà bạn truyền cho
`Database` (mặc định là `shieldon_`), nên một ứng dụng Python và một ứng dụng
PHP có thể dùng chung một cơ sở dữ liệu:

| Bảng | Nội dung | Kho |
|---|---|---|
| `shieldon_rules` | Lệnh chặn, quy tắc cho phép, lệnh chặn tạm thời và số lần nâng cấp mức chặn của chúng. | `SqlRuleRepository` |
| `shieldon_logs` | Các yêu cầu bị chặn, nếu bạn ghi nhật ký chúng (xem [Ghi nhật ký các yêu cầu bị chặn](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Các thiết lập lúc chạy. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Các bộ đếm và các pool session. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | Lần chạy gần nhất của đồng bộ edge và những gì mỗi nhà cung cấp đang giữ. | `SqlEdgeStateRepository` |

Thời gian được lưu dưới dạng Unix timestamp, nên không liên quan tới múi giờ
của cơ sở dữ liệu. Session id được lưu dưới dạng mã băm SHA-256, không bao giờ
lưu nguyên văn.

## Kho đếm {#counter-stores}

Các bộ lọc, token CAPTCHA, giới hạn số lần trượt của thanh trượt, hạn mức tra
cứu của các trình thu thập dữ liệu đáng tin cậy, số đếm của thăm dò của trình
quét và cơ chế điều tiết cảnh báo đều nằm trong một `CounterStore`, mà mọi
worker và máy chủ phải dùng chung, nếu không mỗi nơi sẽ đếm riêng:

| Kho | Khi nào dùng |
|---|---|
| `SqlCounterStore(db, clock)` | Cơ sở dữ liệu: nguyên tử (atomic), được dùng chung bởi mọi tiến trình sử dụng nó. Hãy lên lịch chạy `counters.prune()` để xóa các dòng đã hết hạn. |
| `CacheCounterStore(cache, clock)` | Một cache của riêng bạn (Redis, Memcached) phía sau hợp đồng `Cache`. Mỗi lần cập nhật là một lần đọc rồi một lần ghi, nên các yêu cầu tranh nhau trên cùng một bộ đếm có thể làm mất một lượt đếm; cơ chế hết hạn của chính cache sẽ dọn dẹp. |
| `InMemoryCounterStore(clock)` | Chỉ một tiến trình, dành cho kiểm thử và script: mỗi worker đếm riêng. |

## Cache của riêng bạn {#a-cache-of-your-own}

`CacheCounterStore` và `CachedResolver` (bộ nhớ đệm DNS mà `RdnsRule` cần)
nhận bất kỳ đối tượng nào có `get`, `set`, `delete` và `has`, tức phần PSR-16
mà Shieldon sử dụng. Giá trị là chuỗi, số nguyên, cùng list và dict chứa các
kiểu đó. Ví dụ với Redis:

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

Một cache chỉ dùng cho kết quả DNS thì không cần dùng chung: cache riêng cho
từng máy chủ chỉ khiến việc tra cứu được thực hiện lại mà thôi.

## Xem thêm {#see-also}

- [Cài đặt](installation.md#create-the-tables).
- [Chạy trên nhiều máy chủ](several-servers.md): những gì phải dùng chung.
- [Mở rộng](extending.md#other-stores): các kho của riêng bạn.
