<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="حالة البناء"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="أحدث إصدار"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="إصدار Python"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <strong>العربية</strong>
</p>

جدار حماية لتطبيقات الويب في Python، مع برمجية وسيطة (Middleware) لـ ASGI و WSGI
تعمل مع أي إطار عمل: وهو نقل (Port) لنواة [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core.

يفحص Shieldon كل طلب قبل أن يصل إلى تطبيقك. فهو يرفض العناوين وبرامج الزحف
غير المرغوب فيها، ويتحقق من محركات البحث عبر DNS، ويحصي سرعة تصفّح كل عميل
ومدى غرابة نمطه، ويعرض اختبار CAPTCHA على من يبدو منهم كأنه نص برمجي آلي.
الزائر الذي يجتاز الاختبار يواصل التصفح؛ أما السكربت الذي يستمر في الضغط
فيمكن حظره نهائيًا، ويمكن دفع حالات الحظر الدائم إلى Cloudflare أو AWS WAF
أو Google Cloud Armor أو Azure WAF، فيُسقَط العميل قبل أن يصل إلى خادمك.

لا يحتاج إلا إلى المكتبة القياسية (SQLite عبر `sqlite3`، و HTTP عبر
`urllib`، واختبار CAPTCHA بالصورة عبر مُرمِّز PNG صغير مدمج)، وهو مُنمَّط
(`py.typed`، ويُتحقَّق منه باستخدام `mypy --strict`) ومُختبَر بتغطية أسطر
بنسبة 100% على Python 3.12 و 3.13 و 3.14. ويحافظ على قواعد الكشف في حزمة PHP
وقيمها الافتراضية وجداولها المخزّنة وصيغ بياناتها، بحيث يمكن لتطبيق Python
وتطبيق PHP مشاركة قاعدة بيانات واحدة.

## آلية الدفاع

![طبقات Shieldon: تمر الطلبات عبر جدار الحماية الطرفي (Cloudflare أو AWS WAF أو Google Cloud Armor أو Azure WAF) الذي يُسقط العملاء المحظورين، ثم عبر جدار حماية اختياري على الخادم يديره fail2ban، ثم عبر البرمجية الوسيطة ASGI أو WSGI في تطبيق Python لديك، والتي يسمح مسار الفحص فيها بكل طلب أو يرفضه أو يتحقق منه باختبار CAPTCHA أو يضعه في الطابور. تبقى حالات الحظر التي تنتهي صلاحيتها داخل التطبيق، بينما تُدفَع حالات الحظر الدائم واليدوي إلى الحافة.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

يمر كل طلب عبر سلسلة من المراحل داخل تطبيقك. تتخذ القواعد قرارها بناءً على
شكل الطلب، بينما تتخذه المرشّحات بناءً على سلوك العميل. وأول مرحلة تصل إلى
حكم هي التي تحسم الأمر:

| الحكم | ما يحصل عليه الزائر |
|---|---|
| allow | تطبيقك. |
| deny | صفحة 403. |
| challenge | صفحة 403 مع اختبار CAPTCHA. يؤدي حلّه إلى رفع الحظر المؤقت وإعادة الزائر إلى الصفحة التي طلبها. |
| queue | صفحة 503 تفيد بأن الموقع مشغول. |

يحصل العميل المشبوه على اختبار CAPTCHA وحظر مؤقت؛ ومن يستمر في المحاولة يمكن
حظره نهائيًا، ويمكن دفع حالات الحظر الدائم إلى جدار الحماية الطرفي لديك.
وعلى خادم واحد دون حافة أمامه، يمكن لـ
[fail2ban](https://terrylinooo.github.io/shieldon.py/ar/guide/fail2ban.html) إسقاطهم بدلًا من ذلك على مستوى جدار حماية الخادم نفسه.
راجع [آلية العمل](https://terrylinooo.github.io/shieldon.py/ar/guide/how-it-works.html).

## المميزات

- **[القواعد](https://terrylinooo.github.io/shieldon.py/ar/guide/how-it-works.html#rules)**: قوائم السماح والرفض لعناوين IP،
  وحالات الحظر المخزّنة، ووكلاء المستخدم (User Agents)، والترويسات، و DNS العكسي.
- **[برامج الزحف الموثوقة](https://terrylinooo.github.io/shieldon.py/ar/guide/how-it-works.html#rules)**: التحقق من Google و Bing
  وغيرهما عبر DNS؛ مع رفض المنتحلين.
- **[مرشّحات السلوك](https://terrylinooo.github.io/shieldon.py/ar/guide/how-it-works.html#filters)**: معدلات الطلبات،
  و[ملف تعريف ارتباط JavaScript](https://terrylinooo.github.io/shieldon.py/ar/guide/javascript-cookie.html)، والمُحيل (Referer)، وعدد الجلسات
  لكل عميل، والزوار المتصلون حاليًا.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/ar/guide/captcha.html)**: اختبار بالصورة أو إثبات العمل (Proof of Work) أو لغز
  منزلق دون أي طرف ثالث، أو reCAPTCHA و Turnstile.
- **[مصيدة Honeypot](https://terrylinooo.github.io/shieldon.py/ar/guide/honeypot.html)**: روابط طُعمية مخفية داخل JavaScript لديك
  تحظر أدوات الفحص التي تطلبها.
- **[مسابر الفحص](https://terrylinooo.github.io/shieldon.py/ar/guide/scanner-probes.html)**: يتم رفض `/.env` و `/wp-login.php`
  وبقية المسارات التي تجرّبها أدوات الفحص، وإذا استمر الفاحص في المحاولة
  يتم حظره.
- **[مكوّنات القواعد](https://terrylinooo.github.io/shieldon.py/ar/guide/rule-components.html)**: أعد ترتيب المراحل وشغّلها أو
  عطّلها أثناء التشغيل، مع تحقّق من صحة الترتيب عبر مُحكِّم للترتيب، وأنشئ قواعد
  من البيانات.
- **[جدران الحماية الطرفية](https://terrylinooo.github.io/shieldon.py/ar/guide/edge-firewalls.html)**: دفع حالات الحظر الدائم إلى
  Cloudflare أو AWS WAF أو Google Cloud Armor أو Azure WAF، دون أي SDK سحابي.
- **[التنبيهات](https://terrylinooo.github.io/shieldon.py/ar/guide/alerts.html)**: عبر Slack و Discord و Telegram، مع حماية من
  إغراق التنبيهات.
- **[الإعدادات والإجراءات أثناء التشغيل](https://terrylinooo.github.io/shieldon.py/ar/guide/actions.html)**: الحظر، ورفع الحظر، والسماح،
  والتنظيف، وتغيير الحدود دون إعادة نشر.
- **[البرمجية الوسيطة](https://terrylinooo.github.io/shieldon.py/ar/guide/middleware.html)**: برمجية وسيطة واحدة لـ ASGI وأخرى لـ WSGI،
  مع وصفات لـ Django و Flask و FastAPI و Starlette و Litestar و Quart
  و Falcon و Pyramid و Bottle و Sanic و aiohttp.
- **[التشغيل على عدة خوادم](https://terrylinooo.github.io/shieldon.py/ar/guide/several-servers.html)**: SQLite أو MySQL أو MariaDB
  أو PostgreSQL عبر مشغّل DB-API الذي تثبّته، يتشاركها كل خادم وكل عامل.

## التثبيت

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 أو أحدث، دون أي اعتماديات وقت التشغيل. راجع
[التثبيت](https://terrylinooo.github.io/shieldon.py/ar/guide/installation.html).

## البدء السريع

غلّف تطبيقك بالبرمجية الوسيطة. لتطبيق ASGI (FastAPI و Starlette و Litestar
و Quart ومعالج ASGI في Django، ...):

```python
import sqlite3

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

from myapp import app, settings  # your ASGI application and its settings

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()  # creates what is missing; safe to run on every start

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=["127.0.0.1"]),
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

guard = Guard(
    firewall,
    # A random secret of at least 16 bytes, kept out of your code.
    captcha=ImageCaptcha(settings.CAPTCHA_SECRET, counters, clock),
    resolve=ResolveChallenge(rules, pipeline),
)

app = AsgiMiddleware(app, guard)
```

مسار الفحص هذا ثابت في الشيفرة. ولكي تتمكن لوحة الإدارة من إعادة ترتيب
المراحل وتشغيلها وإيقافها وإضافة مكوّنات أثناء التشغيل، ابنِ جدار الحماية من
إعدادات (Configuration) بدلًا من ذلك (انظر "اختيار التخزين" أدناه).

أما لتطبيق WSGI (Flask ومعالج WSGI في Django و Pyramid و Bottle و Falcon،
...)، فغلّفه بـ `WsgiMiddleware` بدلًا من السطر الأخير أعلاه:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

عند التشغيل خلف شبكة CDN أو موازِن أحمال، أخبر Shieldon أولًا، وإلا فسيبدو
كل زائر وكأنه عنوان الوكيل، وسيُحظر الوكيل نفسه:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

جدول مهمة التنظيف (القواعد المنتهية الصلاحية، والسجلات القديمة، والعدّادات
المنتهية الصلاحية) على خادم واحد، يوميًا من cron مثلًا:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

يشرح دليل [التثبيت](https://terrylinooo.github.io/shieldon.py/ar/guide/installation.html) الإعداد كاملًا خطوة بخطوة، ويحتوي
[البرمجية الوسيطة وأطر العمل](https://terrylinooo.github.io/shieldon.py/ar/guide/middleware.html) على وصفة لكل
إطار عمل.

## اختيار التخزين

بدلًا من إنشاء كل مخزن في الشيفرة، يمكنك أن تختار مكان حفظ كل شيء في ملف
إعدادات، كما يفعل `config/shieldon.php` في حزمة PHP، وتترك
`shieldon.config.build()` ينشئ منه المخازن وأجزاء جدار الحماية وخيارات لوحة
الإدارة. ولا يزال إنشاء كل مخزن بنفسك (كما في البدء السريع) يعمل، لكل ما لا
تغطيه الإعدادات.

| المفتاح | القيم | ما هو |
| --- | --- | --- |
| `database.driver` | `memory`، `sqlite`، `mysql`، `pgsql` | مكان حفظ القواعد والسجلات والإعدادات وحالة الحافة، وحسابات اللوحة وسياسة المصادقة الثنائية وحدود المعدّل و(افتراضيًا) الجلسات. يحتفظ `memory` بكل شيء داخل العملية: للاختبارات والعروض التوضيحية فقط، ولا يبقى شيء بعد إعادة التشغيل. دون تحديد مشغّل: `sqlite` عند ضبط `path`، و`memory` في غير ذلك. |
| `database.path` | ملف | ملف SQLite، يُفتح عبر `sqlite3` من المكتبة القياسية؛ ويُنشأ عند غيابه بحيث لا يقرؤه إلا مالكه. |
| `database.connection` | اتصالك | اتصال DB-API 2.0، أو دالة بلا وسائط تفتح اتصالًا؛ وهو مطلوب لـ `mysql` و`pgsql`. يستدعي `build()` الدالة مرة واحدة ويحتفظ بذلك الاتصال الواحد طوال عمر `Setup`: فهو لا يعيد الاتصال أبدًا (بعد `wait_timeout` في MySQL مثلًا)، لذا فإعادة الاتصال وتجميع الاتصالات (Pooling) من مسؤولية تطبيقك. ويبقى الاتصال ملكك: لا يغلقه Shieldon أبدًا، والاتصال الذي فتحته الدالة متاح في `setup.database.connection`. |
| `database.prefix` | `shieldon_` | بادئة الجداول. |
| `counters.driver` | `database`، `cache`، `memory` | مكان حفظ عدّادات المرشّحات واختبارات CAPTCHA؛ `database` افتراضيًا (و`memory` مع قاعدة البيانات `memory`). وتعني `database` المكان الذي يحفظ فيه `database.driver` البيانات أيًّا كان، أي داخل العملية مع `memory`. |
| `counters.cache` | ذاكرتك المؤقتة | كائن `Cache` (`shieldon.contracts.cache`) للمشغّل `cache`، مثل محوّل لـ Redis. |
| `panel.sessions.driver`، `panel.sessions.cache` | كما في `counters` | مكان حفظ جلسات لوحة الإدارة. |
| `panel.secret_key`، `panel.path`، `panel.session_minutes`، `panel.secure_cookie`، `panel.cookie_name`، `panel.app_name`، `panel.locale`، `panel.logo_url` | | خيارات اللوحة (`PanelOptions`، راجع [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). دون مفتاح سري لا تُقدَّم اللوحة، ويظل الأمر `shieldon` يعمل. |

تقرأ `ShieldonConfig.from_mapping()` و`from_json()` و`from_file()`
و`from_env()` الإعدادات، وتملأ متغيرات البيئة `SHIELDON_DB_DRIVER`
و`SHIELDON_DB_PATH` و`SHIELDON_DB_PREFIX` و`SHIELDON_COUNTERS_DRIVER`
و`SHIELDON_PANEL_SESSIONS_DRIVER` و`SHIELDON_PANEL_PATH`
و`SHIELDON_PANEL_SECRET_KEY` و`SHIELDON_PANEL_SESSION_MINUTES` ما تتركه
الإعدادات: المفتاح الذي تضبطه الإعدادات يتقدّم على البيئة، والبيئة تتقدّم على
القيم الافتراضية. لكن البيئة لا تصف أبدًا نصف قاعدة بيانات أخرى: فعندما تحدد
الإعدادات `database.path` لا يُستخدم `SHIELDON_DB_DRIVER`، وعندما تحدد
`database.connection` أو مشغّلًا غير `sqlite` لا يُستخدم `SHIELDON_DB_PATH`.
تقرأ `from_mapping()` و`from_file()` بيئة العملية افتراضيًا؛ أما الشيفرة التي
تبني إعداداتها كاملة (ومنها الاختبارات) فتمرّر `env={}` حتى لا يتسلل أي متغير
`SHIELDON_*` شارد. والخطأ يكون `ConfigError` يسمّي المفتاح، والمتغير الذي جاءت
منه القيمة، مثل
`database.connection is required for driver mysql ... (database.driver from SHIELDON_DB_DRIVER)`.
لا شيء عام (Global): يُعيد `build()` كائن `Setup` يضم كل شيء، ليركّبه تطبيقك.

يعتمد المشغّل المناسب على عدد العمليات والخوادم التي تتشارك جدار الحماية:

| أين | قاعدة البيانات | العدّادات | جلسات اللوحة |
| --- | --- | --- | --- |
| عملية واحدة (اختبارات، عروض توضيحية) | `memory` | `memory` | `memory` |
| عدة عمليات على خادم واحد (`gunicorn -w 4`) | `sqlite`، `mysql`، `pgsql` | `database` | `database` |
| عدة خوادم | `mysql`، `pgsql` | `database`، أو `cache` على Redis مشترك | `database`، أو `cache` على Redis مشترك |

`memory` خاص بكل عملية: في ظل `gunicorn -w 4` يكون لكل عامل (Worker) حالات
حظره وعدّاداته وجلسات لوحته الخاصة، فالزائر الذي يحظره أحدها يُسمح له بالدخول
عبر العامل التالي. و`sqlite` ملف على مضيف واحد: تتشاركه عملياته، ولا تستطيع
الخوادم الأخرى ذلك. عدّادات `database` ذرّية (عبارة SQL واحدة لكل عدّ). أما
عدّادات `cache` فتقرأ وتكتب على خطوتين، كما في حزمة PHP، لذا قد يضيع عدٌّ عند
وصول طلبين في اللحظة نفسها: فيعمل المرشّح بعد ذلك متأخرًا قليلًا. اخترها لما
تخففه من حمل عن قاعدة البيانات، لا للدقة.

ملف SQLite:

```python
from shieldon.config import ShieldonConfig, build
from shieldon.middleware import AsgiMiddleware

from myapp import app, settings  # your ASGI application and its settings

shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": "/var/lib/myapp/shieldon.sqlite"},
            "panel": {"secret_key": settings.SHIELDON_PANEL_KEY},
        }
    )
)
shieldon.migrate()  # creates the tables that are missing; safe on every start

app = AsgiMiddleware(app, shieldon.guard(), visitors=shieldon.visitors())
panel = shieldon.asgi_panel()  # Starlette / FastAPI: app.mount("/shieldon", panel)
```

`shieldon.guard()` هو `Guard` الخاص بالبرمجية الوسيطة على `shieldon.firewall()`،
ويقرأ مع كل طلب ما تحفظه صفحة الإعدادات في اللوحة: مدة بقاء الزائر الذي خضع
للتحقق محظورًا (`bans.temporary_seconds`)، واختبار CAPTCHA (`captcha.driver`،
من بين ما تمرّره إلى `build(captchas={"image": ImageCaptcha(...), "pow": ...})`)،
وما إذا كانت صفحة الحجب تعرض السبب ورابط تواصل (`pages.*`). خلف Cloudflare أو
CloudFront أو موازِن أحمال Google أو Azure Front Door، مرّر
`build(trusted_edge=TrustedEdge.CLOUDFLARE)`: عندها يقرأ `shieldon.visitors()`
عنوان العميل من ترويسة الحافة، واثقًا بنطاقات الحافة كما تحفظها صفحة جدران
الحماية الطرفية في اللوحة (في قاعدة البيانات، لذا يسري أي تعديل على كل الخوادم
خلال دقيقة). جدول المهام التي تقرأ الباقي:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(أو `shieldon.prune()` و`shieldon.sync_edge()` من مهمة خاصة بك). كما أن الحظر
الدائم الذي يفرضه جدار الحماية يبدأ مزامنة مع الحافة في الخلفية عندما يكون
`edge.sync_on_change` مفعّلًا، ويرسل `shieldon.ban_alerts(channels)` تنبيهات
للأحداث التي يسمّيها `notifications.events` (سجّل `listeners()` الخاصة به لدى
`EventDispatcher` الذي تمرّره إلى `build(events=...)`).

يشغّل `shieldon.firewall()` المراحل الافتراضية لحزمة PHP (قاعدة IP، والقواعد
المخزّنة، وبرامج الزحف الموثوقة، ومصيدة Honeypot، ومسابر الفحص، وقواعد وكيل
المستخدم والترويسات، ومرشّح التكرار)، وكل منها مبني من الإعدادات السارية،
بالترتيب ومفاتيح التشغيل التي تحفظها صفحة مكوّنات القواعد في اللوحة، بما فيها
المكوّنات المبنية هناك. والتغيير المحفوظ في اللوحة يسري مع الطلب التالي، في
كل عملية وخادم يتشاركان قاعدة البيانات، دون إعادة تشغيل: إذ يقرأ جدار الحماية
الإعدادات المخزّنة مع كل طلب (استعلام واحد، دون ذاكرة مؤقتة؛ واستعلام آخر،
لتلك الصفوف وحدها، ما دام أي مكوّن مفعّلًا) ولا يعيد بناء مراحله إلا عندما
تتغير.

اختر المراحل، بترتيبها الافتراضي، عبر `stages`: معرّف إحدى مراحل Shieldon
الخاصة، والتي يبنيها Shieldon من الإعدادات (`"ip"`، `"rule_list"`،
`"trusted_bots"`، `"honeypot"`، `"probes"`، `"user_agent"`، `"header"`،
`"rdns"`، `"frequency"`، `"cookie"`، `"referer"`، `"multi_session"`،
`"session_limit"`)، أو صنف مرحلة من صنعك، أو مرحلة مبنية مسبقًا. ومراحل
Shieldon التي تستبعدها تظل مدرجة في اللوحة، موقوفة. يبني `factories` المرحلة
حسب معرّفها، وفقط عندما تكون مفعّلة، من `StageContext` (الإعدادات السارية،
والتخطيط، والمخازن)، ويمكنه استبدال طريقة بناء إحدى مراحل Shieldon الخاصة:

```python
from shieldon.config import build
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.pipeline.stage_context import StageContext

from myapp.firewall import CountryRule  # a stage of your own (describe() gives "country")


def country(context: StageContext) -> CountryRule:
    return CountryRule(context.settings.strings("rules.ip.deny"))


shieldon = build(
    config,
    stages=["ip", "rule_list", "trusted_bots", "user_agent", CountryRule, "frequency"],
    factories={"country": country},
)
app = AsgiMiddleware(app, Guard(shieldon.firewall()))
```

لا يزال `InspectionPipeline` الذي تبنيه يدويًا يعمل
(`shieldon.firewall(pipeline)`، أو `Firewall(pipeline)` كما في البدء
السريع)، للاستخدام المتقدم: فهو يشغّل مراحله كما أُعطيت، لذا لا ينطبق عليه
الترتيب ومفاتيح التشغيل المحفوظة في اللوحة. ولا تستطيع اللوحة معرفة ذلك إلا
في حالة واحدة: عندما يكون آخر استدعاء لـ `shieldon.firewall(pipeline)` قد جرى
في العملية التي تقدّم اللوحة، فتعرض صفحة النظام تحذيرًا (ويزيله استدعاء لاحق
لـ `shieldon.firewall()`). أما `Firewall(...)` الذي تبنيه بنفسك، أو استدعاء
`shieldon.firewall(pipeline)` في عملية أو عامل آخر، فلا يمكن رؤيته: تكتفي صفحة
النظام حينها بالقول إن المراحل المخزّنة تُبنى وإن `shieldon.firewall()` يشغّلها،
ولا تعرض أي تحذير. يعيد `shieldon.resolve_challenge()` ضبط عدّادات مسار الفحص
الذي يشغّله آخر استدعاء لـ `shieldon.firewall()`؛ فمرّر إليه مسارك
(`resolve_challenge(pipeline)`) عندما تبني `Firewall` بنفسك.

الأمر نفسه من ملف JSON، أو من البيئة وحدها:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (أو PostgreSQL مع `"pgsql"`) على اتصال تطبيقك؛ والمشغّل من اختيارك
(PyMySQL أو mysqlclient أو MySQL Connector أو psycopg أو psycopg2...)، إذ لا
يعتمد Shieldon على أي حزمة. ولا يمكن لـ JSON أن يحمل اتصالًا، لذا مرّره ككائن:

```python
import pymysql

from shieldon.config import ShieldonConfig, build


def connect() -> pymysql.Connection:
    return pymysql.connect(
        host="db.internal",
        user="myapp",
        password=settings.DB_PASSWORD,
        database="myapp",
        charset="utf8mb4",
    )


config = ShieldonConfig.from_file(
    "/etc/myapp/shieldon.json",  # {"database": {"driver": "mysql"}, "panel": {...}}
    objects={"database.connection": connect},
)
shieldon = build(config)
```

العدّادات وجلسات اللوحة في Redis، والباقي في قاعدة البيانات: الـ `Cache` أربع
دوال فقط، لذا فالمحوّل فوق redis-py بضعة أسطر:

```python
import json

import redis

from shieldon.config import ShieldonConfig, build


class RedisCache:
    def __init__(self, client: redis.Redis) -> None:
        self._client = client

    def get(self, key: str, default: object = None) -> object:
        value = self._client.get(key)
        return default if value is None else json.loads(value)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        return bool(self._client.set(key, json.dumps(value), ex=ttl))

    def delete(self, key: str) -> bool:
        self._client.delete(key)
        return True

    def has(self, key: str) -> bool:
        return bool(self._client.exists(key))


cache = RedisCache(redis.Redis(host="cache.internal"))
shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "mysql", "connection": connect},
            "counters": {"driver": "cache", "cache": cache},
            "panel": {
                "secret_key": settings.SHIELDON_PANEL_KEY,
                "sessions": {"driver": "cache", "cache": cache},
            },
        }
    )
)
```

يقرأ الأمر `shieldon` الإعدادات نفسها (`--config FILE`، أو متغيرات البيئة):
ينشئ `shieldon migrate --config /etc/myapp/shieldon.json` الجداول، وينشئ
`shieldon admin create ada --config /etc/myapp/shieldon.json` أول Owner. ولا
يستطيع فتح اتصال MySQL أو PostgreSQL الخاص بك، لذا شغّله مع هاتين من سكربت
خاص بك، بالإعدادات التي يبنيها تطبيقك:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## لوحة الإدارة (معاينة)

تعمل لوحة إدارة Shieldon (واجهة React الأمامية لحزمة PHP، مبنية ومضمّنة في
الـ wheel، فلا حاجة إلى Node) كتطبيق ASGI أو WSGI مستقل تحت `/shieldon`.
تتيح هذه المعاينة تسجيل الدخول (كلمة مرور، ثم رمز TOTP أو رمز استرداد عند
تفعيل المصادقة الثنائية)، وتحفظ الجلسة على الخادم خلف ملف تعريف ارتباط معتم
مع رمز CSRF، وتطلب كلمة المرور مجددًا قبل التغييرات الحساسة (وضع sudo)،
وتبطئ محاولات تخمين كلمة المرور والرموز، وتقدّم صفحة الحساب: كلمة المرور
والمصادقة الثنائية ورموز الاسترداد. كما تقدّم الصفحات الأخرى: لوحة المعلومات،
والقواعد، وسجل جدار الحماية، وسجل التدقيق (المحفوظ في جدوله الخاص
`panel_audit`)، والمستخدمين، والإعدادات، وصفحة النظام بفحوصات السلامة فيها،
وصفحات جدران الحماية الطرفية (اختبار كل مزوّد وقائمة حظره، ونطاقات شبكات
الحافة)، وصفحة مكوّنات القواعد (مسار الفحص، وملاحظات ترتيبه، وأداة اختبار
الطلبات، وأداة اختبار المسابر). ويشغّل جدار الحماية الذي يبنيه
`shieldon.firewall()` المراحل كما تحفظها صفحة مكوّنات القواعد، فما تعرضه لوحة
المعلومات وتلك الصفحة هو ما يشغّله جدار الحماية؛ أما اللوحة التي لم يُمرَّر
إليها مسار فحص (`PanelOptions(pipeline=...)`، الذي يضبطه `build()`) فلا
تستطيع المعرفة، وتقول صفحة النظام فيها ذلك. وكل تغيير تُجريه الصفحات (القواعد،
والإعدادات، والشعار، والمستخدمون وسياسة المصادقة الثنائية، وقائمة حظر الحافة
ونطاقاتها ومزامنتها، ومسار الفحص والمكوّنات) يمر عبر إجراءات Core نفسها على
مخازن جدار الحماية، فيسري مع الطلب التالي، في كل عملية تتشارك المخزن. ولم
تُنقل REST API وخادم MCP إلى هذا النقل بعد. وتتحدث صفحاتها عن هذه الحزمة
(إعداداتها، و`ShieldonConfig`، وأصنافها وأوامرها)، لا عن حزمة PHP التي نُسخت
منها. راجع
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
لمعرفة مراحل تطوير المعاينة.

أنشئ أول Owner من سطر الأوامر (لا توجد في اللوحة صفحة تسجيل)، في ملف SQLite
الذي يحفظ الحسابات:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

ثم ركّب اللوحة بجانب تطبيقك؛ ويمنحها `shieldon.asgi_panel()` المبني من
الإعدادات ("اختيار التخزين" أعلاه) أيضًا قواعد جدار الحماية وسجله وإعداداته
لعرضها، ويحفظ سجل التدقيق في قاعدة البيانات:

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions
from shieldon.panel.stores import (
    PanelSchema,
    SqlAccountStore,
    SqlAuditLog,
    SqlLimitStore,
    SqlSessionStore,
    SqlTwoFactorPolicyStore,
)
from shieldon.storage.sql.database import Database

from myapp import settings  # your settings

panel_db = Database(sqlite3.connect("/var/lib/myapp/panel.sqlite", check_same_thread=False))
PanelSchema(panel_db).create()

panel = AsgiPanel(
    PanelOptions(
        secret_key=settings.SHIELDON_PANEL_KEY,  # 32 characters or more, kept secret
        accounts=SqlAccountStore(panel_db),
        sessions=SqlSessionStore(panel_db),
        limits=SqlLimitStore(panel_db),
        two_factor_policy=SqlTwoFactorPolicyStore(panel_db),
        audit=SqlAuditLog(panel_db),
        # The firewall's stores, the pages show: rules=, logs=, settings=, edge_state=,
        # and its pipeline (pipeline=setup.pipeline) so they show the stages it runs
    )
)
# Starlette / FastAPI: app.mount("/shieldon", panel)
```

`WsgiPanel` هو المكافئ لـ WSGI. ويسرد [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
كل خيار، وكيف تُنسخ الواجهة الأمامية من مستودع PHP وتُبنى، وما الذي يختلف.

## التوثيق

التوثيق الكامل متاح على
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/ar/).

- **البدء:** [التثبيت](https://terrylinooo.github.io/shieldon.py/ar/guide/installation.html)،
  [آلية العمل](https://terrylinooo.github.io/shieldon.py/ar/guide/how-it-works.html)،
  [الإعدادات](https://terrylinooo.github.io/shieldon.py/ar/guide/configuration.html)،
  [البرمجية الوسيطة وأطر العمل](https://terrylinooo.github.io/shieldon.py/ar/guide/middleware.html).
- **الحماية:** [مكوّنات القواعد](https://terrylinooo.github.io/shieldon.py/ar/guide/rule-components.html)،
  [مصيدة Honeypot](https://terrylinooo.github.io/shieldon.py/ar/guide/honeypot.html)،
  [مسابر الفحص](https://terrylinooo.github.io/shieldon.py/ar/guide/scanner-probes.html)،
  [حظر الطلبات المرسلة لمواقع أخرى](https://terrylinooo.github.io/shieldon.py/ar/guide/cross-site-bans.html)،
  [ملف تعريف ارتباط JavaScript](https://terrylinooo.github.io/shieldon.py/ar/guide/javascript-cookie.html)،
  [محركات CAPTCHA](https://terrylinooo.github.io/shieldon.py/ar/guide/captcha.html).
- **العمليات:** [الحظر والسماح والتنظيف](https://terrylinooo.github.io/shieldon.py/ar/guide/actions.html)،
  [التخزين](https://terrylinooo.github.io/shieldon.py/ar/guide/storage.html)،
  [التنبيهات](https://terrylinooo.github.io/shieldon.py/ar/guide/alerts.html)،
  [جدران الحماية الطرفية](https://terrylinooo.github.io/shieldon.py/ar/guide/edge-firewalls.html)،
  [الحجب على الخادم باستخدام fail2ban](https://terrylinooo.github.io/shieldon.py/ar/guide/fail2ban.html)،
  [التشغيل على عدة خوادم](https://terrylinooo.github.io/shieldon.py/ar/guide/several-servers.html)،
  [القيود المعروفة](https://terrylinooo.github.io/shieldon.py/ar/guide/known-limitations.html).
- **التوسيع:** [التوسيع](https://terrylinooo.github.io/shieldon.py/ar/guide/extending.html).
- **المساهمون:** يشرح [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) كيف يتبع هذا النقل
  مصدر PHP وكل اختلاف متعمَّد عنه؛ ويسرد
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) التغييرات لكل إصدار.

## التطوير

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## متوفر أيضًا لـ

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon)، مع تكامل من الدرجة الأولى مع Laravel ([التوثيق](https://terrylinooo.github.io/shieldon/ar/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## المؤلف

من تطوير **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (العربية)](https://terryl.in/ar/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## الرخصة

MIT. راجع [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
