# ストレージ

[すべてのドキュメント](README.md)

Shieldon は 2 種類の状態を保持します。永続させる必要のあるレコード（ルール、ログ、設定、エッジ同期の状態）は SQL データベースに、生成と消滅を繰り返すカウンター（フィルターのカウント、CAPTCHA トークン、ルックアップ予算）はすべてのワーカーが共有するカウンターストアに保存します。このページでは、各データベースでの SQL ストア、カウンターストア、独自のキャッシュ、そしてテーブルについて説明します。

## SQL ストア {#the-sql-stores}

すべての SQL ストアは `Database` を受け取ります。これは、DB-API 2.0 の接続と、各ストアが共有するテーブルプレフィックスをまとめたものです。SQL 方言とプレースホルダーの形式はドライバーから読み取られます。

| データベース | ドライバー |
|---|---|
| SQLite 3.24+ | `sqlite3`（標準ライブラリ）。 |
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

MySQL や PostgreSQL では、各ドライバーで接続を開きます。それ以外は同じです。

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **トランザクション。** 接続はオートコミットモードにしないでください。`Database` は各ステートメントの実行時にコミットし、一部のステートメントは 1 つのトランザクション（`db.atomically()`）にまとめます。接続のトランザクション管理は `Database` に任せ、アプリケーションの接続ではなくストア専用の接続を渡してください。
- **スレッド。** すべてのステートメントはロックを保持するため、ドライバーが許可していれば同一プロセス内のスレッドで接続を共有できます（`sqlite3.connect(check_same_thread=False)`）。ASGI ミドルウェアはファイアウォールをワーカースレッドで実行するため、この点が重要になります。接続を 1 つのスレッドにとどめる必要があるドライバーでは、スレッドごとに専用の接続を用意してください。
- **MySQL。** `SqlCounterStore` は同じ接続上の `LAST_INSERT_ID()` で新しい値を読み取るため、カウンターストアには専用の接続を渡してください。アップサートでは `VALUES(column)` を使用しています。これは MySQL 8.0.20 以降は非推奨ですが引き続きサポートされているため、MariaDB や MySQL 5.7 でも動作します。
- **すべてのサーバーで 1 つのデータベース。** `SqlSchema(db).create()` はデプロイごとに 1 回実行してください。[複数サーバーでの運用](several-servers.md)を参照してください。

`SqlSchema(db).statements()` は実行される SQL を返すため、独自のマイグレーションツールで利用できます。`drop()` はテーブルを削除します。

## テーブル {#the-tables}

テーブルは PHP 版パッケージと同じもので、`Database` に渡したプレフィックス（デフォルトは `shieldon_`）が付きます。そのため、Python アプリと PHP アプリで 1 つのデータベースを共有できます。

| テーブル | 保持する内容 | ストア |
|---|---|---|
| `shieldon_rules` | BAN、許可、一時的な BAN、およびそのエスカレーション試行回数。 | `SqlRuleRepository` |
| `shieldon_logs` | ブロックされたリクエスト（ログを記録する場合。[ブロックされたリクエストのログ記録](actions.md#logging-blocked-requests)を参照）。 | `SqlLogRepository` |
| `shieldon_settings` | 実行時設定。 | `SqlSettingsRepository` |
| `shieldon_counters`、`shieldon_pool_members` | カウンターとセッションプール。 | `SqlCounterStore` |
| `shieldon_edge_syncs`、`shieldon_edge_entries` | エッジ同期の最終実行と、各プロバイダーが保持している内容。 | `SqlEdgeStateRepository` |

時刻は Unix タイムスタンプで保存されるため、データベースのタイムゾーンは関係しません。セッション ID は SHA-256 ハッシュとして保存され、元の値のまま保存されることはありません。

## カウンターストア {#counter-stores}

フィルター、CAPTCHA トークン、スライダーの誤答回数制限、信頼されたクローラーのルックアップ予算、スキャナープローブのカウント、アラートのスロットルはすべて `CounterStore` に保存されます。これはすべてのワーカーとサーバーで共有する必要があり、共有しない場合はそれぞれが個別にカウントすることになります。

| ストア | 用途 |
|---|---|
| `SqlCounterStore(db, clock)` | データベース。アトミックで、それを使用するすべてのプロセスで共有されます。期限切れの行を削除するために `counters.prune()` をスケジュール実行してください。 |
| `CacheCounterStore(cache, clock)` | `Cache` 契約を満たす独自のキャッシュ（Redis、Memcached）。更新のたびに読み取りと書き込みを行うため、同じカウンターで競合したリクエストのカウントが失われることがあります。クリーンアップはキャッシュ自身の有効期限に任せます。 |
| `InMemoryCounterStore(clock)` | 単一プロセス専用で、テストやスクリプト向けです。各ワーカーが個別にカウントします。 |

## 独自のキャッシュ {#a-cache-of-your-own}

`CacheCounterStore` と `CachedResolver`（`RdnsRule` が必要とする DNS キャッシュ）は、`get`、`set`、`delete`、`has` を持つ任意のオブジェクトを受け取ります。これは Shieldon が使用する PSR-16 の一部です。値は文字列、整数、およびそれらのリストと辞書です。たとえば Redis を使う場合は次のようになります。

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

DNS の応答専用のキャッシュは共有する必要はありません。サーバーごとのキャッシュでは、再度ルックアップが行われるだけです。

## 関連項目 {#see-also}

- [インストール](installation.md#create-the-tables)。
- [複数サーバーでの運用](several-servers.md)：共有が必要なもの。
- [拡張](extending.md#other-stores)：独自のストア。
