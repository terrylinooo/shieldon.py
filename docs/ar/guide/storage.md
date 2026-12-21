# التخزين

[جميع الوثائق](README.md)

يحتفظ Shieldon بنوعين من الحالة: سجلات يجب أن تدوم (القواعد، والسجلات، والإعدادات، وحالة مزامنة الحافة) في قاعدة بيانات SQL، وعدادات تأتي وتذهب (عدّات المرشّحات، ورموز CAPTCHA، وحصص الاستعلامات) في مخزن عدادات يتشاركه جميع العمال (workers). تغطي هذه الصفحة مخازن SQL على كل قاعدة بيانات، ومخازن العدادات، وذاكرة تخزين مؤقت (cache) خاصة بك، والجداول.

## مخازن SQL {#the-sql-stores}

يأخذ كل مخزن SQL كائن `Database`: وهو اتصال DB-API 2.0 مع بادئة الجداول التي تتشاركها المخازن. تُقرأ اللهجة (dialect) ونمط العناصر النائبة (placeholders) من برنامج التشغيل (driver):

| قاعدة البيانات | برامج التشغيل |
|---|---|
| SQLite 3.24+ | `sqlite3`، ضمن المكتبة القياسية. |
| MySQL 5.7+, MariaDB 10.3+ | PyMySQL، وmysqlclient (`MySQLdb`)، وMySQL Connector، وMariaDB Connector. |
| PostgreSQL 10+ | psycopg (3)، وpsycopg2، وpg8000. |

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

على MySQL أو PostgreSQL، افتح الاتصال باستخدام برنامج التشغيل الخاص بك؛ والباقي كما هو:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **المعاملات (Transactions).** يجب ألا يكون الاتصال في وضع الالتزام التلقائي (autocommit): يلتزم `Database` بكل عبارة فور تنفيذها، ويجمع بعضها في معاملة واحدة (`db.atomically()`). اترك له معاملات الاتصال، وامنح المخازن اتصالاً خاصاً بها بدلاً من اتصال تطبيقك.
- **الخيوط (Threads).** تحمل كل عبارة قفلاً، لذا يمكن لخيوط العملية الواحدة أن تتشارك الاتصال عندما يسمح برنامج التشغيل بذلك (`sqlite3.connect(check_same_thread=False)`). يشغّل وسيط ASGI جدار الحماية في خيوط عاملة، لذا يهم هذا الأمر هناك؛ ومع برنامج تشغيل يجب أن تبقى اتصالاته في خيط واحد، امنح كل خيط اتصاله الخاص.
- **MySQL.** يقرأ `SqlCounterStore` قيمته الجديدة عبر `LAST_INSERT_ID()` على الاتصال نفسه: امنح مخزن العدادات اتصالاً خاصاً به. تستخدم عملية الإدراج أو التحديث (upsert) الصيغة `VALUES(column)`، المهملة منذ MySQL 8.0.20 لكنها لا تزال مدعومة، حتى يستمر عمل MariaDB وMySQL 5.7.
- **قاعدة بيانات واحدة لكل الخوادم.** شغّل `SqlSchema(db).create()` مرة واحدة في كل عملية نشر؛ راجع [التشغيل على عدة خوادم](several-servers.md).

يعيد `SqlSchema(db).statements()` شيفرة SQL التي كان سيشغّلها، لتستخدمها في أداة ترحيل (migration) خاصة بك؛ ويزيل `drop()` الجداول.

## الجداول {#the-tables}

الجداول هي جداول حزمة PHP نفسها، تحت البادئة التي تمررها إلى `Database` (`shieldon_` افتراضياً)، بحيث يمكن لتطبيق Python وتطبيق PHP أن يتشاركا قاعدة بيانات واحدة:

| الجدول | ما يحتويه | المخزن |
|---|---|---|
| `shieldon_rules` | حالات الحظر والسماح والحظر المؤقت ومحاولات تصعيدها. | `SqlRuleRepository` |
| `shieldon_logs` | الطلبات المحظورة، إن كنت تسجّلها (راجع [تسجيل الطلبات المحظورة](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | إعدادات وقت التشغيل. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | العدادات ومجمّعات الجلسات. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | آخر تشغيل لمزامنة الحافة وما يحتفظ به كل مزود. | `SqlEdgeStateRepository` |

الأوقات طوابع زمنية بنظام Unix، فلا تتدخل المنطقة الزمنية لقاعدة البيانات. تُخزَّن معرّفات الجلسات كقيم تجزئة SHA-256، ولا تُخزَّن كما هي أبداً.

## مخازن العدادات {#counter-stores}

المرشّحات، ورموز CAPTCHA، وحد الإخفاقات في المنزلق، وحصص الاستعلامات لزواحف البحث الموثوقة، وعدّات مجسات الفحص، وتقييد التنبيهات، كلها تعيش في `CounterStore`، ويجب أن يتشاركه كل عامل وكل خادم، وإلا فسيعدّ كلٌّ منها بمفرده:

| المخزن | متى |
|---|---|
| `SqlCounterStore(db, clock)` | قاعدة البيانات: ذرّي (atomic)، تتشاركه كل العمليات التي تستخدمه. جدوِل `counters.prune()` لحذف الصفوف المنتهية الصلاحية. |
| `CacheCounterStore(cache, clock)` | ذاكرة تخزين مؤقت خاصة بك (Redis، Memcached) خلف العقد `Cache`. كل تحديث عبارة عن قراءة ثم كتابة، لذا قد تُفقد عدّة عندما تتسابق الطلبات على العداد نفسه؛ وتتولى آلية انتهاء الصلاحية في ذاكرة التخزين المؤقت التنظيف. |
| `InMemoryCounterStore(clock)` | عملية واحدة فقط، للاختبارات والسكربتات: كل عامل يعدّ بمفرده. |

## ذاكرة تخزين مؤقت خاصة بك {#a-cache-of-your-own}

يأخذ `CacheCounterStore` و`CachedResolver` (ذاكرة DNS المؤقتة التي يحتاجها `RdnsRule`) أي كائن يملك `get` و`set` و`delete` و`has`، وهو الجزء الذي يستخدمه Shieldon من PSR-16. القيم سلاسل نصية وأعداد صحيحة، وقوائم وقواميس منها. على Redis مثلاً:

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

ذاكرة التخزين المؤقت المخصصة لإجابات DNS فقط لا يلزم أن تكون مشتركة: فذاكرة خاصة بكل خادم لا تفعل أكثر من إعادة الاستعلام.

## انظر أيضاً {#see-also}

- [التثبيت](installation.md#create-the-tables).
- [التشغيل على عدة خوادم](several-servers.md): ما يجب مشاركته.
- [التوسيع](extending.md#other-stores): مخازن خاصة بك.
