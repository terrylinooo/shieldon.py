# الإعدادات

[كل التوثيق](README.md)

يُعَدّ Shieldon for Python في الكود: تبني المراحل مع
خياراتها وتسلّمها إلى `Firewall`. ويمكن أيضًا تغيير بعض الخيارات
أثناء التشغيل، فتُخزَّن في قاعدة البيانات وتُطبَّق فوق إعداداتك
الثابتة. تسرد هذه الصفحة خيارات كل مرحلة وقيمها الافتراضية، و
إعدادات وقت التشغيل وكيفية تطبيقها دون إعادة تشغيل، والصفحات
التي يراها الزوار.

## المراحل {#the-stages}

كل خيار هو وسيط في المُنشئ (Constructor). ويسرد الجدول ما تحتاجه كل مرحلة
وخياراتها مع قيمها الافتراضية:

| المرحلة | تحتاج إلى | الخيارات (القيم الافتراضية) |
|---|---|---|
| `IpRule` | | `allow=()`، `deny=()`، `deny_all=False`. عناوين ونطاقات CIDR، بصيغتي IPv4 و IPv6. |
| `RuleListRule` | مستودع القواعد، الساعة | `escalation=None`: يحوّل `Escalation(attempts=10, within=5, reset_after=1800)` حالات الحظر المؤقت المتكررة إلى حظر دائم. |
| `TrustedBotRule` | المُحلِّل (Resolver)، مخزن العدّادات، الساعة | `bots=None` (`TrustedBot.defaults()`: Google و Bing و Yahoo و Yandex و Facebook و Twitter)، `deny_impostors=True`، `lookups_per_client=10` و `lookups_total=100` (في الدقيقة؛ `None` لعدم وجود حد إجمالي)، `remember_verified=3600`، `remember_impostors=300`، `ipv6_prefix=64`. |
| `HoneypotRule` | ملف فخاخ أو مجموعة فخاخ | `ban_seconds=86400` (`None` لحظر نهائي)، `crawlers=()`، `ban_cross_site=False`. راجع [مصيدة Honeypot](honeypot.md). |
| `ProbeRule` | كتالوج المسابر | `ban_seconds=86400`، `ban_after=3`، `ban_window=600`، `crawlers=()`، `ban_cross_site=False`، `routes=None`. راجع [مسابر الفحص](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (أجزاء نصية عادية، غير حساسة لحالة الأحرف)، `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (اسم ترويسة مرتبط بأجزاء نصية)، `require=()` (ترويسات يجب إرسالها، مثل `Accept-Language`). |
| `RdnsRule` | المُحلِّل | `deny=()` (نطاقات)، `require_hostname=False`، `require_forward_match=False`. إذا لم يُضبط أي خيار فلن يستعلم عن شيء. |
| `FrequencyFilter` | مخزن العدّادات، الساعة | `per_second` و `per_minute` و `per_hour` و `per_day`، وكلٌّ منها `None` (معطّل) افتراضيًا؛ `ipv6_prefix=64`. |
| `CookieFilter` | مخزن العدّادات، الساعة | `name="ssjd"`، `value="1"`، `limit=5`، `window=3600`، `ipv6_prefix=64`. راجع [ملف تعريف الارتباط JavaScript](javascript-cookie.md). |
| `RefererFilter` | مخزن العدّادات، الساعة | `limit=10`، `window=3600`، `ipv6_prefix=64`. |
| `MultiSessionFilter` | مخزن العدّادات | `limit=5`، `window=3600`، `ipv6_prefix=64`. |
| `SessionLimitFilter` | مخزن العدّادات | `limit=1000` زائر متصل، `period=300` ثانية بعد آخر طلب لهم، `ipv6_prefix=64`. |

وما يأخذه `Firewall` إلى جانب مسار الفحص:

| الوسيط | ما يفعله |
|---|---|
| `events` | مُوزِّع أحداث (Event Dispatcher)، للسجلات و[التنبيهات](alerts.md). و `EventDispatcher` مُوزِّع بسيط. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: يحظر الزائر الخاضع للتحدي إلى أن يحل اختبار CAPTCHA. راجع [الحظر](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: يخزّن حالات الحظر التي تطلبها مصيدة Honeypot ومسابر الفحص ومراحلك الخاصة. ومن دون `counters` يحظر عند أول طلب بدلًا من انتظار `ban_after`. |
| `clock` | الساعة المستخدمة لأوقات الأحداث؛ `SystemClock` افتراضيًا. |

مسار الفحص كاملًا، بالترتيب الذي تكون فيه مراحل Shieldon منطقية، مع
الحدود الافتراضية لحزمة PHP:

```python
from shieldon.dns.system_resolver import SystemResolver
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        TrustedBotRule(SystemResolver(), counters, clock),
        HoneypotRule(TrapFile("/var/lib/myapp/shieldon-honeypot.json")),
        ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
        UserAgentRule(deny=["Ahrefs", "MJ12bot", "SemrushBot", "DotBot"]),
        HeaderRule(require=["Accept"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
        CookieFilter(counters, clock),
        RefererFilter(counters, clock),
        MultiSessionFilter(counters),
        SessionLimitFilter(counters, limit=1000),
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

احذف المراحل التي لا تريدها: فالمرحلة غير الموجودة في القائمة
لا تكلّف شيئًا. ويتحقق كل مُنشئ من خياراته ويرفع
`ValueError` (أو `TypeError`) لأي خيار غير ملائم، بحيث يوقف خطأٌ مطبعي
العمليةَ عند بدء التشغيل بدلًا من أن يُضعف جدار الحماية بصمت.

## إعدادات وقت التشغيل {#run-time-settings}

يسرد `SettingsSchema.defaults()` الإعدادات التي يمكن أن تتغير أثناء
التشغيل، وما يقبله كلٌّ منها. وتتبع مفاتيحها إعدادات
حزمة PHP:

| المفاتيح | ما تحتويه |
|---|---|
| `rules.ip.allow`، `rules.ip.deny`، `rules.ip.deny_all` | قوائم قاعدة IP. |
| `rules.user_agent.*`، `rules.header.require`، `rules.rdns.*`، `rules.trusted_bots.deny_impostors` | خيارات القواعد الأخرى. |
| `filters.frequency.per_second` ... `per_day`، `filters.cookie.*`، `filters.referer.*`، `filters.multi_session.*`، `filters.session_limit.*` | حدود المرشّحات ونوافذها الزمنية. |
| `bans.temporary_seconds`، `bans.escalation.*` | مدة الحظر المؤقت والتصعيد. |
| `honeypot.*`، `probes.*` | حالات الحظر والمجموعات والأنماط والاستثناءات الخاصة بمصيدة Honeypot ومسابر الفحص. |
| `captcha.driver`، `pages.show_reason`، `pages.contact_url`، `logs.retention_days`، `notifications.events` | اسم محرك CAPTCHA، وخيارات الصفحات، ومدة الاحتفاظ بالسجلات، وأحداث التنبيهات. |
| `pipeline.order`، `pipeline.enabled`، `pipeline.disabled` | ترتيب المراحل ومفاتيح تشغيلها؛ راجع [مكوّنات القواعد](rule-components.md). |
| `edge.*` | [جدران الحماية الطرفية](edge-firewalls.md)، بما في ذلك بيانات اعتمادها. |

يخزّن Shieldon هذه القيم ويتحقق منها؛ ويقرؤها كودك عندما
يبني المراحل (انظر أدناه)، لذا فإن المفتاح الذي لا تقرؤه أبدًا لا يغيّر شيئًا.
وكل ما يسمّي صنفًا (Class) أو اتصالًا أو ملفًا يبقى ثابتًا عن
قصد: إذ يجب ألا يحمّل أي إعداد كودًا أبدًا. وتُحفظ القيم المخزّنة في
`SettingsRepository`، مثل `SqlSettingsRepository`.

يعطي `Settings.resolve()` الإعدادات السارية: إعداداتك
الثابتة (قواميس متداخلة) والقيم المخزّنة فوقها، وكلٌّ منها مُحدَّد النوع
ومُتحقَّق منه. وتُقرأ السلاسل النصية القادمة من متغيرات البيئة وفق نوعها ("60"
على أنها 60، و "false" على أنها False)؛ والقيمة غير الملائمة ترفع
`InvalidSetting` (وهو `ValueError` يسمّي `key` فيه الإعداد) بدلًا
من تجاهلها، بحيث لا يُضعف خطأٌ مطبعي جدار الحماية أبدًا دون أن يُلاحَظ.

```python
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
static = {"filters": {"frequency": {"per_second": 5, "per_minute": 60}}}

settings = Settings.resolve(static, store.all(), schema)
per_minute = settings.nullable_integer("filters.frequency.per_minute")
```

ابنِ مراحلك من الإعدادات السارية، بحيث يُطبَّق التغيير الذي يُجرى أثناء
التشغيل بدءًا من الطلب التالي، كما هو موضح أدناه.

### تغيير إعداد {#changing-a-setting}

يغيّرها `UpdateSettings`. ولا تُقبل إلا مفاتيح المخطط (Schema)، كلٌّ منها
بنوعه، وتُحسم النتيجة فوق الإعدادات الثابتة قبل كتابة
أي شيء، لذا تُرفض هنا القيمة التي كانت ستُعطّل الطلب التالي:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- يُستدعى `check=` مع الإعدادات التي ستصبح سارية والمفاتيح
  التي تغيّرت، قبل كتابة أي شيء؛ ارفع `ValueError` لرفضها
  (مثلًا محرك CAPTCHA لا تملك مفاتيحه).
- أعطه مُوزِّع أحداث (`events=`) فيُرسل
  `SettingsUpdated` بعد كل تغيير.
- أضف إعداداتك الخاصة عبر `schema.with_settings(...)`؛ راجع
  [التوسيع](extending.md#your-own-settings).

### تطبيق التغييرات دون إعادة تشغيل {#applying-changes-without-a-restart}

تقبل البرمجية الوسيطة دالةً بدلًا من `Guard`، وتستدعيها
مرة واحدة لكل طلب (وفي حالة ASGI داخل خيط عامل). ابنِ Guard هناك من
الإعدادات السارية، واحتفظ به، وتخلّص منه عندما تتغير
الإعدادات. لا يُرسَل `SettingsUpdated` إلا في العملية التي أجرت
التغيير، لذا فإن حدًّا زمنيًا يجعل العمال الآخرين يلحقون بها:

```python
import threading
import time

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard


def build_guard(settings: Settings) -> Guard:
    """Your stages and Guard, from the settings in force."""
    pipeline = InspectionPipeline(
        [
            IpRule(allow=settings.strings("rules.ip.allow"), deny=settings.strings("rules.ip.deny")),
            RuleListRule(rules, clock),
            FrequencyFilter(
                counters,
                clock,
                per_second=settings.nullable_integer("filters.frequency.per_second"),
                per_minute=settings.nullable_integer("filters.frequency.per_minute"),
            ),
        ]
    )
    firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock))
    captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)

    return Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))


class CurrentGuard:
    """The Guard built from the settings in force, built again when they change."""

    def __init__(self, seconds: float = 30.0) -> None:
        self._seconds = seconds
        self._lock = threading.Lock()
        self._guard: Guard | None = None
        self._built = 0.0

    def __call__(self) -> Guard:
        with self._lock:
            if self._guard is None or time.monotonic() - self._built > self._seconds:
                self._guard = build_guard(Settings.resolve(static, store.all(), schema))
                self._built = time.monotonic()

            return self._guard

    def forget(self, event: SettingsUpdated) -> None:
        with self._lock:
            self._guard = None


current_guard = CurrentGuard()
events = EventDispatcher({SettingsUpdated: [current_guard.forget]})
update = UpdateSettings(store, schema, static, events)

app = AsgiMiddleware(app, current_guard)  # or WsgiMiddleware
```

أبقِ المخازن (اتصال قاعدة البيانات، ومخزن العدّادات) خارج
`build_guard()` وشاركها: فالمراحل وحدودها فقط هي التي تحتاج إلى
إعادة البناء.

### بيانات الاعتماد {#credentials}

يمكن أيضًا تخزين بيانات اعتماد مزوّدي الطبقة الطرفية (`edge.providers.cloudflare.api_token`،
...)، بحيث يمكن إعداد طبقة طرفية دون نشر جديد. وهي
تُخزَّن مختومة، ولا تُخزَّن أبدًا كنص صريح: أعطِ `UpdateSettings` كائن `SecretBox`
(`secrets=`)، وهو كائن يملك `seal(secret) -> str` و
`open(sealed) -> str` فوق تشفير مُصادَق (Authenticated Encryption) من اختيارك، وإلا
فسيرفضها. لا تحتوي المكتبة القياسية على تشفير مُصادَق، لذا
لا يأتي Shieldon بأي `SecretBox`: اكتب واحدًا في تطبيقك فوق
مكتبة تثق بها، مثل `Fernet` أو `AESGCM` من [cryptography](https://cryptography.io/)،
مع إبقاء المفتاح خارج قاعدة البيانات.
يفتح `settings.secret(key, box)` السرّ مجددًا ويُرجع `Secret`، الذي
لا يعرض `repr()` الخاص به القيمة أبدًا؛ والسرّ المخزّن الذي لا يمكن فتحه
(لأن المفتاح تغيّر، أو لأنه عُدِّل) يرفع `UnreadableSecret`، مسمّيًا
الإعداد ولا يذكر القيمة أبدًا.

## الصفحات التي يراها الزوار {#the-pages-visitors-see}

يرسم `Guard` صفحة الحجب (403 أو 503) وصفحة التحدي (403،
أو 422 بعد إجابة خاطئة) باستخدام `DefaultPages`: صفحات بسيطة بالإنجليزية
دون أي موارد خارجية. ويغيّرها وسيطان:

- `pages`: كائن يملك `blocked(verdict)` و
  `challenge(form, styles, options)`، وكلٌّ منهما يُرجع مستند HTML
  كاملًا، لرسم الصفحات بأسلوب موقعك ولغته.
  و `styles` هي ورقة أنماط اختبار CAPTCHA (للّغز المنزلق ورقة أنماط) لوضعها في
  `<style>` داخل `<head>`، مع `options.nonce`.
  ويضيف `DefaultPages(show_reason=True)` رمز السبب، مثل
  `minutely_limit`، إلى صفحة الحجب.
- `form_options`: دالة تأخذ الزائر وما إذا كانت إجابته الأخيرة
  قد فشلت، وتُرجع `FormOptions` الخاص باختبار CAPTCHA: اللغة
  (`FormOptions("zh-TW")`)، والنصوص حسب المحرك (`"image.label"`،
  `"pow.working"`، `"noscript"`، ...) وقيمة nonce الخاصة بسياسة Content-Security-Policy
  لديك، والتي تضعها المحركات على `<script>` و `<style>` الخاصة بها.

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages


class SitePages:
    def blocked(self, verdict: Verdict) -> str:
        return "<!doctype html><title>Blocked</title><p>Your request was blocked.</p>"

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        nonce = f' nonce="{options.nonce}"' if options.nonce else ""
        style = f"<style{nonce}>{styles}</style>" if styles else ""
        return f"<!doctype html><title>Check</title>{style}<h1>One moment</h1>{form}"


def form_options(visitor: Visitor, retry: bool) -> FormOptions:
    language = "zh-TW" if (visitor.header("Accept-Language") or "").startswith("zh") else "en"
    return FormOptions(language, nonce=None, retry=retry)


guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=SitePages(), form_options=form_options)
debug_guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=DefaultPages(show_reason=True))
```

## انظر أيضًا {#see-also}

- [التثبيت](installation.md).
- [الحظر والسماح والتنظيف](actions.md): الإجراءات التي تغيّر
  القواعد والإعدادات.
- [التوسيع](extending.md#your-own-settings): إعداداتك الخاصة.
