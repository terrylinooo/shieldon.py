# فحص الماسحات الضوئية

[كل التوثيق](README.md)

تجرّب ماسحات الثغرات الأمنية المسارات نفسها على كل موقع: `/.env`،
`/.git/config`، `/wp-login.php`، `/phpmyadmin/`، `/backup.sql`،
`/vendor/phpunit/.../eval-stdin.php`، أو اسم web shell. وترفض المرحلة `ProbeRule`
تلك الطلبات وتحظر العميل الذي يواصل المحاولة. تغطي هذه
الصفحة الحظر، وفهرس المسارات، وكيفية اختيار المجموعات و
كتابة الأنماط، ولماذا تغلب مسارات تطبيقك دائمًا.

## ما تفعله المرحلة {#what-it-does}

ترفض `ProbeRule` طلب مسار فحص، بأي طريقة كانت، بالسبب
`scan_probe`، وتحظر العميل بمجرد إرساله `ban_after`
من هذه الطلبات خلال `ban_window` ثانية (3 طلبات خلال 10 دقائق
افتراضيًا) لمدة `ban_seconds` (يوم واحد؛ والقيمة `None` لحظر دائم، مما يدفعه أيضًا
إلى [جدران الحماية الطرفية](edge-firewalls.md)). ويُرفض كل مسار فحص على
أي حال: فالعداد لا يستثني إلا شخصًا تبع رابطًا قديمًا لمرة واحدة، حيث يجرّب
الماسح عشرات المسارات.

- يُحفظ العداد في مخزن العدادات الذي تمرّره إلى `RequestedBans`، لذا
  تتشاركه خوادمك عندما يكون المخزن مشتركًا. ومن دون مخزن عدادات،
  يحظر `RequestedBans` عند أول طلب فحص.
- تجمع المرحلة النافذة الحالية والتي قبلها، بحيث يظل الماسح الذي يوزّع
  طلباته على حافة النافذة خاضعًا للعد.
- وتحسب عميل IPv6 بشبكته (`ipv6_prefix`، و/64
  افتراضيًا)، كما يفعل مرشح التكرار؛ ويُحظر كل عنوان يلتقطه
  العداد.
- يُرسل بهذا الحظر [تنبيه](alerts.md) كـ `probe_ban`؛ استبعده من
  `kinds` الخاصة بالتنبيهات على أي موقع عام، لأن طلبات الفحص هي الضجيج المعتاد
  لأي موقع عام.

ترى البرمجية الوسيطة كل طلب، لذا يصل كل طلب فحص إلى المرحلة،
أيًا كانت مساراتك.

![كيف يلتقي طلب الفحص بجدار الحماية: ترى البرمجية الوسيطة كل طلب قبل الموجّه لديك؛ وتقارن مرحلة فحص الماسحات الضوئية المسار بالفهرس، وتمرّر المسار الذي يقدّمه تطبيقك (AppRoutes)، وترفض البقية بالرمز 403 مع تسجيلها كـ scan_probe، وتحظر العنوان ليوم واحد عند طلب الفحص الثالث خلال 10 دقائق.](../../images/probes.svg)

## الفهرس {#the-catalogue}

تأتي المسارات في مجموعات محفوظة في
`shieldon.probes.default_catalogue.DefaultCatalogue` وتُحدَّث مع
الحزمة:

| المجموعة | أمثلة |
|---|---|
| `dotfiles` | `.env`، `.env.*`، `.git/`، `.svn/`، `.aws/`، `.ssh/`، `.htpasswd`، `.DS_Store`، `.idea/`، على أي عمق |
| `wordpress` | `wp-login.php`، `xmlrpc.php`، `wp-config*`، `wp-admin/`، `wp-includes/`، `wp-content/plugins/` (لا تشمل `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`، `adminer*.php` على أي عمق؛ `/pma/` و`/adminer/` من الجذر |
| `server_info` | `phpinfo.php`، `info.php`، `server-status` |
| `cms` | مسارات Drupal وJoomla وMagento وTYPO3 وأنظمة إدارة محتوى أخرى |
| `frameworks` | `_ignition/`، `telescope/`، `horizon/`، `_debugbar/`، `vendor/phpunit/`؛ `/actuator/` من الجذر |
| `config_files` | `config.json`، `config.php.bak`، `web.config`، `docker-compose.yml`، `appsettings.json` |
| `backups` | `*.sql` وملفاتها المؤرشفة، `backup.zip`، `site.tar.gz` ونسخ المحررات الأخرى؛ `/backup/` و`/backups/` من الجذر |
| `webshells` | `shell*.php`، `c99.php`، `wso*.php`، `alfa*.php` |
| `devices` | مسارات أجهزة التوجيه وبوابات VPN وExchange وTomcat وWebLogic وSolr |
| `php_files` | أي عنوان URL ينتهي بـ `.php` أو `.asp` أو `.aspx` أو `.jsp`؛ معطّلة افتراضيًا |

النمط الذي يكون كلمة عادية (`backups`، `adminer`، `actuator`)
لا يُطابق إلا من الجذر، لذا يبقى `/settings/backups` لك. وموقع Python
لا يقدّم أي ملف `.php`، لذا فتفعيل `php_files` آمن عادةً
هناك، ويلتقط كل طلب فحص لـ PHP لا تسمّيه المجموعات الأخرى.

## اختيار المجموعات والأنماط {#choosing-groups-and-patterns}

يعيد `DefaultCatalogue.groups()` المجموعات المضمّنة دون تلك
المعطّلة افتراضيًا (`DefaultCatalogue.OFF`، وهي `php_files`)؛
أو مرّر بدلًا من ذلك أسماء المجموعات المراد استبعادها. ويأخذ `ProbeCatalogue` المجموعات
بالترتيب الذي تُجرَّب به، والاستثناءات: مسارات ليست طلبات فحص أبدًا،
مثل تلك التي يقدّمها خادم الويب لديك دون التطبيق، أو التي كان
يقدّمها سابقًا (فالموقع الذي انتقل من WordPress يحتفظ بروابط قديمة إلى
`/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

ابنِ الفهرس مرة واحدة، عند بدء التشغيل: إذ يترجم أنماطه حينها.
ويبيّن `probes.find(path)` أي نمط يلتقط مسارًا ما، وهو أداة الاختبار التي تقدّمها
لوحة التحكم في PHP. ويأخذ المسار كما تراه المرحلة، مفكوك الترميز ومحلولًا
(`/.env`، لا `/%2eenv`)؛ ولمسار طلب خام، مرّر
`visitor.normalized_path` الخاص بالزائر. وتحمل إعدادات وقت التشغيل `probes.disabled_groups`
و`probes.enabled_groups` و`probes.patterns` و`probes.exceptions` ومفاتيح
الحظر الخيارات نفسها، إن أردت السماح لمدير بتغييرها؛
راجع [الإعدادات](configuration.md#run-time-settings).

## كتابة نمط {#writing-a-pattern}

يُكتب النمط بالطريقة نفسها التي تُكتب بها أنماط الفهرس، دون أي تعبير
نمطي (regular expression):

| النمط | ما يطابقه |
|---|---|
| `/wp-login.php` | ذلك المسار، من الجذر. |
| `/wp-admin/` | `/` ختامية: المسار وكل ما تحته. |
| `/*.sql` | يمثّل `*` أي أحرف داخل مقطع واحد. |
| `**/.env` | المقطع الأول `**` يطابق على أي عمق: `/.env` و`/api/.env` و`/django/core/.env` على حد سواء. |

تُتجاهل حالة الأحرف. ويحتاج النمط إلى 3 أحرف على الأقل عدا
`*` و`/`، وإلى 8 نجوم على الأكثر، حتى لا يلتقط أي نمط كل المسارات؛ والنمط الذي
لا يستوفي ذلك يطلق `InvalidProbePattern`. ولا يمكن للنمط أن ينهي مقطعًا
بنقطة، إذ لا يحتفظ بها أي مسار تجري مقارنته.

تُقارن المسارات مفكوكة الترميز ومحلولة، مع قراءة `\` على أنها `/`، وقطع كل مقطع
عند بايت NUL وإزالة النقاط والمسافات الختامية، لذا فإن `/%2eenv`
و`//.env` و`/x/../.env` و`/.ENV` و`/.env.` كلها `/.env`.

## مسارات تطبيقك تغلب دائمًا {#a-route-of-your-app-always-wins}

المسار الذي يقدّمه تطبيقك ليس طلب فحص أبدًا، أيًا كان ما تقوله الأنماط: فالتطبيق
الذي يقدّم `/info.php` يحتفظ به. امنح `ProbeRule` مساراتك على هيئة
`AppRoutes`، وهو كائن بطريقة واحدة، `answering(visitor)`، تعيد
المسار الذي يقدّم مسار الزائر أو `None`.
ويأخذ `StaticAppRoutes` قائمة مسارات، مكتوبة كأنماط:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

أو اسأل الموجّه في إطار عملك. يجب ألا يطلق `AppRoutes` أي استثناء، ويجب
ألا يَعُدّ مسارًا يجيب على أي شيء (مسار شامل مثل
`/<path:anything>`، أو مسار احتياطي): فهذه ستجعل كل المسارات لك.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

لا تسأل المرحلة إلا عن مسار يلتقطه نمط، لذا لا يُستشار الموجّه
في الطلبات العادية. ومن دون `routes`، لا تحدد إلا الاستثناءات
أي المسارات لك.

### تطبيقات الصفحة الواحدة والمسارات الشاملة {#single-page-apps-and-catch-all-routes}

يرسل تطبيق الصفحة الواحدة، أو المسار الشامل (catch-all)، كل مسار إلى
معالج واحد، لذا لا يكون أي مسار فحص "لك" أبدًا، وترفض المرحلة كل واحد منها
قبل أن يعمل المعالج. فإذا كانت واجهتك الأمامية توجّه مسارًا يدرجه نمط
(صفحة `/backups`، أو شاشة `/adminer`)، فأضفه إلى
الاستثناءات، أو عطّل مجموعته؛ ويخبرك `probes.find()` أي
نمط يلتقط مسارًا ما.

## الطلبات التي لا تسبب الحظر {#hits-that-do-not-ban}

يعمل الباقي كما في [مصيدة المخترقين](honeypot.md#hits-that-do-not-ban):

- العنوان الداخلي يُرفض لكنه لا يُحظر أبدًا.
- الحظر اليدوي يبقى كما هو.
- العميل الذي يدّعي وكيل مستخدم لزاحف موثوق (أحد
  `crawlers` التي تمرّرها) دون التحقق منه يُحظر لمدة 10 دقائق على
  الأكثر.
- طلب المتصفح المُرسل لموقع آخر (وسم `<img>` في صفحة شخص ما
  يشير إلى `/.env`) يُرفض لكنه لا يُحظر ما لم تمرّر
  `ban_cross_site=True`؛ راجع
  [حظر الطلبات الصادرة من مواقع أخرى](cross-site-bans.md) لمعرفة ما يلتقطه
  هذا الخيار وما لا يلتقطه.

أبقِ المرحلة أسفل قاعدة IP والقواعد المخزنة والزواحف
الموثوقة؛ واسمح لماسحات الأمان الخاصة بك قبل توجيهها إلى
الموقع. والصفحة المخزنة مؤقتًا أمام التطبيق (CDN، أو ملف ثابت يقدّمه خادم
الويب) لا تصل إلى Python أبدًا؛ وكذلك طلب الفحص الذي يجيب عليه خادم الويب
بنفسه، مثل `/.git/config` تحت قاعدة ترفض ملفات dotfiles.

## انظر أيضًا {#see-also}

- [مصيدة المخترقين](honeypot.md).
- [حظر الطلبات الصادرة من مواقع أخرى](cross-site-bans.md).
- [مكوّنات القواعد](rule-components.md#try-a-request): تجربة مسار
  أمام خط الأنابيب.
