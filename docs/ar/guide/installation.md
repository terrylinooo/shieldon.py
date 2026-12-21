# التثبيت

[كل التوثيق](README.md)

يشرح هذا الدليل تثبيت Shieldon في تطبيق ويب بلغة Python: الحزمة،
وجداولها، وجدار الحماية، والبرمجية الوسيطة، وعنوان العميل خلف
وكيل (Proxy)، والتنظيف المجدول. وينتهي بما يجب فعله بعد تحديث
Shieldon. أما البرمجية الوسيطة في إطار العمل الذي تستخدمه، فراجع
[البرمجية الوسيطة وأطر العمل](middleware.md).

## المتطلبات {#requirements}

- Python 3.12 أو أحدث. لا يملك Shieldon **أي اعتماديات وقت تشغيل**:
  المكتبة القياسية فقط (SQLite عبر `sqlite3`، و HTTP عبر `urllib`،
  واختبار CAPTCHA بالصورة واللغز المنزلق عبر مُرمِّز PNG صغير
  مدمج).
- قاعدة بيانات للقواعد المخزّنة والسجلات والإعدادات: SQLite، التي تأتي مع
  المكتبة القياسية، أو MySQL و MariaDB و PostgreSQL عبر برنامج تشغيل
  DB-API 2.0 الذي تثبّته (PyMySQL أو mysqlclient أو MySQL Connector أو
  MariaDB Connector أو psycopg أو psycopg2 أو pg8000). راجع [التخزين](storage.md).
- مخزن عدّادات يتشاركه كل العمال: قاعدة البيانات (`SqlCounterStore`)،
  أو ذاكرة مؤقتة (Cache) خاصة بك مثل Redis (`CacheCounterStore`).
- أي إطار عمل يتحدث WSGI (PEP 3333) أو ASGI 3، أو بدون إطار عمل.
- يحتاج Google reCAPTCHA و Cloudflare Turnstile إلى مفاتيحهما؛ أما اختبارات
  CAPTCHA الثلاثة المستضافة ذاتيًا فلا تحتاج إلا إلى سرّ (Secret). راجع [محركات CAPTCHA](captcha.md).

## تثبيت الحزمة {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## إنشاء الجداول {#create-the-tables}

ينشئ `SqlSchema(db).create()` الجداول والفهارس غير الموجودة
بعد. كل عبارة فيه متساوية القوة (Idempotent)، لذا من الآمن تشغيله مع كل نشر،
وتشغيله مجددًا بعد الترقية يضيف ما يأتي به الإصدار الجديد:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

تُسمّى الجداول `shieldon_rules` و `shieldon_logs` وهكذا؛ ويغيّر
الوسيط الثاني لـ `Database` البادئة. وهي نفس جداول حزمة PHP،
لذا يمكن لتطبيق Python وتطبيق PHP أن يتشاركا قاعدة بيانات واحدة.

> **أنشئ الجداول قبل أن تضع البرمجية الوسيطة أمام
> تطبيقك.** تُقرأ القواعد المخزّنة مع كل طلب. وإلى أن تُنشأ
> الجداول، وكلما تعطّلت قاعدة البيانات، تفشل الطلبات المارّة عبر
> البرمجية الوسيطة بخطأ بدلًا من أن تمر دون فحص: إذ
> يفشل جدار الحماية بالإغلاق (fail-closed).

## بناء جدار الحماية {#build-the-firewall}

ابنِ المخازن والمراحل و `Firewall` مرة واحدة، عند بدء
العملية، في وحدة (Module) خاصة بك (`myapp/firewall.py` أدناه):

```python
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository

from myapp import config  # your own settings, outside the web root

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),  # e.g. ["127.0.0.1", "203.0.113.7"]
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

# A random secret of at least 16 bytes, kept out of your code.
captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)
resolve = ResolveChallenge(rules, pipeline)
guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

تعمل المراحل بالترتيب الذي تسردها به، وأول مرحلة تصل إلى
حكم هي التي تقرر؛ تعرض صفحة [آلية العمل](how-it-works.md#the-inspection-pipeline)
الترتيب الكامل، وتعرض صفحة [الإعدادات](configuration.md#the-stages)
خيارات كل مرحلة. وعلى خلاف حزمة PHP، لا شيء مفعّل افتراضيًا:
فمرشّح `FrequencyFilter` دون حدود لا يعدّ شيئًا، لذا أعطه الحدود
التي تريدها (5 و 60 و 1,000 و 5,000 هي القيم الافتراضية في حزمة PHP).

ينشئ `secrets.token_urlsafe(32)` سرًّا لاختبار CAPTCHA. احفظه في
إعداداتك أو في متغيرات البيئة، وبالقيمة نفسها على كل خادم.

## تغليف تطبيقك {#wrap-your-application}

ضع البرمجية الوسيطة أمام تطبيقك، في الطبقة الخارجية، لكي تعمل
قبل أي شيء يؤدي عملًا فعليًا (الجلسات، والمصادقة، وقاعدة
البيانات):

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

تحتوي صفحة [البرمجية الوسيطة وأطر العمل](middleware.md) على الوصفة لكل
إطار عمل، وعلى ما تُجيب به البرمجية الوسيطة الزائرَ المحظور أو
الخاضع للتحدي.

## خلف شبكة CDN أو موازِن أحمال {#behind-a-cdn-or-a-load-balancer}

خلف شبكة CDN أو موازِن أحمال، يأتي الاتصال من الوكيل لا من
الزائر. وإلى أن يُخبَر Shieldon بذلك، يحمل كل زائر عنوان
الوكيل: فيتشاركون جميعًا مجموعة عدّادات واحدة، وتكفي دقائق قليلة مزدحمة
لتحدي الجميع، ويقع الحظر على الوكيل، ومعه على كل
زائر. اضبط هذا قبل أن تضع البرمجية الوسيطة أمام تطبيقك،
عبر `VisitorFactory` الذي تمرّره إليها:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **خلف طبقة طرفية (Edge)**، يقرأ `VisitorFactory.for_edge()` عنوان
  العميل من ترويسة الطبقة الطرفية، وفقط عندما يأتي الاتصال من
  النطاقات المنشورة لتلك الطبقة. وإذا كان لديك موازِن أحمال خاص بك بين
  الطبقة الطرفية وتطبيقك، فأدرجه أيضًا (`proxies=[...]`). راجع
  [عنوان IP الحقيقي للعميل خلف طبقة طرفية](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **خلف موازِن أحمال أو وكيل عكسي (Reverse Proxy) خاص بك**، أدرج
  عناوينه في `trusted_proxies`؛ فيتتبّع Shieldon ترويسة `X-Forwarded-For` من
  اليمين متجاوزًا إياها.
- **خلف nginx عبر مقبس Unix** (`gunicorn --bind unix:...`،
  `uvicorn --uds ...`)، لا يرى الخادم أي عنوان للعميل إطلاقًا
  ويرفع كل طلب `ValueError`. اجعل nginx يرسل عنوان العميل
  (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) واستخدم
  `VisitorFactory(trust_unix_socket=True)`، وذلك فقط عندما لا يستطيع
  الوصول إلى المقبس أحدٌ سوى وكيلك.

## جدولة التنظيف {#schedule-the-clean-up}

تُحذف القواعد المنتهية الصلاحية والسجلات القديمة والعدّادات المنتهية الصلاحية بواسطة مهمة
مجدولة، وليس أبدًا أثناء طلب. شغّلها على خادم واحد، مثلًا يوميًا عبر
cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

راجع [الحظر والسماح والتنظيف](actions.md#the-clean-up).

## بعد تحديث Shieldon {#after-updating-shieldon}

بعد `pip install --upgrade shieldon`، شغّل `SqlSchema(db).create()` مرة
أخرى (أو اترك عملية النشر تشغّله) لإنشاء الجداول والفهارس الجديدة، ثم
أعد تشغيل العمال. ويسرد [CHANGELOG.md](../../../CHANGELOG.md) التغييرات
لكل إصدار.

## انظر أيضًا {#see-also}

- [آلية العمل](how-it-works.md): ما تفعله البرمجية الوسيطة مع كل
  طلب.
- [الإعدادات](configuration.md): خيارات كل مرحلة.
- [التخزين](storage.md): MySQL و MariaDB و PostgreSQL.
