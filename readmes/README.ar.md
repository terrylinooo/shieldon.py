<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="حالة البناء"></a>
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
وعلى خادم واحد دون طبقة طرفية أمامه، يمكن لـ
[fail2ban](https://terrylinooo.github.io/shieldon.py/ar/guide/fail2ban.html) إسقاطهم بدلًا من ذلك على مستوى جدار حماية الخادم نفسه.
راجع [آلية العمل](https://terrylinooo.github.io/shieldon.py/ar/guide/how-it-works.html).

## المميزات

- **[القواعد](https://terrylinooo.github.io/shieldon.py/ar/guide/how-it-works.html#rules)**: قوائم السماح والرفض لعناوين IP،
  وحالات الحظر المخزّنة، ووكلاء المستخدم (User Agents)، والترويسات، و DNS العكسي.
- **[برامج الزحف الموثوقة](https://terrylinooo.github.io/shieldon.py/ar/guide/how-it-works.html#rules)**: التحقق من Google و Bing
  وغيرهما عبر DNS؛ مع رفض المنتحلين.
- **[مرشّحات السلوك](https://terrylinooo.github.io/shieldon.py/ar/guide/how-it-works.html#filters)**: معدلات الطلبات،
  و[ملف تعريف الارتباط JavaScript](https://terrylinooo.github.io/shieldon.py/ar/guide/javascript-cookie.html)، والمُحيل (Referer)، وعدد الجلسات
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
  [حظر الطلبات الموجّهة لمواقع أخرى](https://terrylinooo.github.io/shieldon.py/ar/guide/cross-site-bans.html)،
  [ملف تعريف الارتباط JavaScript](https://terrylinooo.github.io/shieldon.py/ar/guide/javascript-cookie.html)،
  [محركات CAPTCHA](https://terrylinooo.github.io/shieldon.py/ar/guide/captcha.html).
- **العمليات:** [الحظر والسماح والتنظيف](https://terrylinooo.github.io/shieldon.py/ar/guide/actions.html)،
  [التخزين](https://terrylinooo.github.io/shieldon.py/ar/guide/storage.html)،
  [التنبيهات](https://terrylinooo.github.io/shieldon.py/ar/guide/alerts.html)،
  [جدران الحماية الطرفية](https://terrylinooo.github.io/shieldon.py/ar/guide/edge-firewalls.html)،
  [الحظر على الخادم باستخدام fail2ban](https://terrylinooo.github.io/shieldon.py/ar/guide/fail2ban.html)،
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
```

## متوفر أيضًا لـ

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon)، مع تكامل من الدرجة الأولى مع Laravel ([التوثيق](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## المؤلف

من تطوير **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (العربية)](https://terryl.in/ar/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## الرخصة

MIT. راجع [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
