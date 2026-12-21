# التوسيع والتخصيص

[جميع الوثائق](README.md)

صُمِّم Shieldon ليكون قابلاً للتوسيع عند نقاط محددة وواضحة. تتناول هذه
الصفحة كتابة مرحلة فحص خاصة بك ووصفها، وطلب الحظر من داخل مرحلة، وإضافة
محرك CAPTCHA، وإضافة إعدادات وقت التشغيل، واستبدال المخازن.

## مرحلتك الخاصة {#your-own-stage}

المرحلة هي أي كائن يملك `inspect(visitor)` ويُرجع `Verdict` أو `None`
(عقد `shieldon.inspection.stage.Stage`). ضعها في سلسلة الفحص (pipeline)
في الموضع المناسب لها. وامنحها أيضاً الدالة `reset(visitor)`
(`Resettable`) إذا كانت تعدّ لكل زائر، بحيث يصفّر اجتياز CAPTCHA عدّادها.
أعطِ أحكامها `Reason.CUSTOM_RULE` واذكر القاعدة التي تطابقت في التفاصيل:
إذ تعرض السجلات كليهما، بينما تبقى الأسباب المدمجة للمراحل المدمجة.

```python
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class BlockWpLoginProbes:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.path.startswith("/wp-login.php"):
            return Verdict.deny(Reason.CUSTOM_RULE, "probe for WordPress")
        return None


pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BlockWpLoginProbes()]
)
```

أرجِع `None` لترك القرار للمرحلة التالية. وعندما لا تحسم أي مرحلة، يكون
حكم سلسلة الفحص هو `Verdict.undecided_allow()` الذي إجراؤه `Action.ALLOW`:
اختبر الحكم عبر `is_allowed()` أو خاصية `action`، ولا تقارنه أبداً بـ
`Verdict.allow()`.

تعمل المرحلة مع كل طلب، في خيط الطلب نفسه: أبقِها خفيفة، وضع أي شيء بطيء
(قاعدة بيانات، DNS) خلف ذاكرة مؤقتة. ويجب ألا ترفع استثناءً بسبب طلب لا
تعرف كيف تصنّفه؛ فالمرحلة التي ترفع استثناءً تُفشل الطلب، لأن جدار الحماية
يفشل بوضع الإغلاق (fails closed).

### وصف مرحلتك {#describing-your-stage}

لمنحها اسماً ووصفاً وخياراتها وما تقرره، اجعلها صنفاً فرعياً من
`DescribedStage` بدلاً من ذلك: تُقرأ دالة الصنف `describe()` دون بناء
المرحلة، فلا تكلّف المرحلة المعطَّلة شيئاً. المعرّف `id` هو ما يذكره الترتيب
المحفوظ (حرف إنجليزي صغير، ثم أحرف صغيرة وأرقام و`_` و`.` و`-`، بحد أقصى
64)، لذا حافظ عليه ثابتاً بعد الإطلاق؛ ويحكم
[فحص الترتيب](rule-components.md#the-order-check) على المرحلة حسب نوعها
وأحكامها وتكلفتها.

```python
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription


class BlockCountries(DescribedStage):
    def __init__(self, country_of, blocked: set[str]) -> None:
        self._country_of = country_of  # your GeoIP lookup: an address to a country code
        self._blocked = blocked

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="app.countries",
            name="Countries",
            description="Denies requests from the blocked countries. One GeoIP lookup in memory.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["app.countries."],
            translations={"zh_TW": {"name": "國家"}},
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        country = self._country_of(visitor.ip)
        if country in self._blocked:
            return Verdict.deny(Reason.CUSTOM_RULE, f"country {country}")
        return None


stage = BlockCountries(lambda ip: "XX", {"XX"})
```

تسرد `settings` بادئات مفاتيح إعدادات وقت التشغيل التي تمثّل خيارات هذه
المرحلة ([إعداداتك الخاصة](#your-own-settings))، لتعرضها صفحة إدارة خاصة
بك بجانب المرحلة. ويخبر `StageCost.MEMORY` الكائن `PipelineTrial` بأنه يجوز
له تشغيل المرحلة على طلب تجريبي؛ فلا تذكره إلا عندما تقرأ المرحلة الطلب
وحده ولا تحتفظ بشيء.

### طلب الحظر {#asking-for-a-ban}

يمكن للمرحلة أن تطلب من جدار الحماية حظر الزائر، كما تفعل مصيدة الجذب
ومجسات الفحص: أرجِع
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (أو
`BanRequest.for_good()`)، وصِفها بـ `bans=True` حتى يحذّر فحص الترتيب
عندما تعمل فوق مرحلة تسمح للزوار بالمرور. ينتظر
`BanRequest.for_seconds(3600).waiting_for(3, 600)` الطلب الثالث من النوع
نفسه من العنوان خلال 600 ثانية، محسوباً في مخزن العدادات الذي تمرره إلى
`RequestedBans`. لا يُحظر العنوان الداخلي أبداً، ولا يُستبدل حظر يدوي.
ويُرسَل [تنبيه](alerts.md) بالحظر بوصفه `stage_ban`؛ كما يُدفع الحظر الدائم
إلى [جدران الحماية الطرفية](edge-firewalls.md).

```python
from shieldon.inspection.ban_request import BanRequest
from shieldon.rules.requested_bans import RequestedBans


class BanXmlRpc:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.normalized_path == "/xmlrpc.php" and visitor.method == "POST":
            ban = BanRequest.for_seconds(3600).waiting_for(3, 600)
            return Verdict.deny(Reason.CUSTOM_RULE, "xmlrpc", ban=ban)
        return None


firewall = Firewall(
    InspectionPipeline([IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BanXmlRpc()]),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

## CAPTCHA الخاصة بك {#your-own-captcha}

المحرك هو أي كائن يملك `form(visitor, options)`، التي تُرجع HTML الحقول
المراد وضعها في نموذج التحدي، و`verify(visitor, input)`، التي تحدد ما إذا
كانت الحقول المرسلة تحلّه (عقد `CaptchaInterface`). اجعله صنفاً فرعياً من
`HasStyles` (دالة واحدة، `styles()`) عندما يحتاج نموذجه إلى ورقة أنماط؛
فتضعها البرمجية الوسيطة في `<head>` صفحة التحدي. مرّره إلى `Guard` كأي محرك
آخر:

```python
from collections.abc import Mapping

from shieldon.captcha.form_options import FormOptions


class QuestionCaptcha:
    """A question only a person who read the page could answer."""

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        label = options.text("question.label", "What is the name of this site?")
        return f'<label>{label} <input name="answer" required></label>'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return str(input.get("answer", "")).strip().lower() == "example"


guard = Guard(firewall, captcha=QuestionCaptcha(), resolve=ResolveChallenge(rules, pipeline))
```

يربط المحرك الحقيقي إجابته بالزائر ويستهلكها مرة واحدة، كما تفعل المحركات
المستضافة ذاتياً برموزها الموقّعة ومخزن العدادات؛ وهو يهرّب (escape) كل ما
يضعه في النموذج.

## إعداداتك الخاصة {#your-own-settings}

أضف إعدادات إلى المخطط (schema) لجعل خياراتك الخاصة قابلة للتعديل في وقت
التشغيل، مع فحصها كما تُفحص إعدادات Shieldon:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

مرّر المخطط إلى `Settings.resolve()` و`UpdateSettings`؛ راجع
[إعدادات وقت التشغيل](configuration.md#run-time-settings).

## المخازن الأخرى {#other-stores}

كل مخزن هو عقد (`typing.Protocol` في `shieldon.contracts`)، لذا لا يحتاج
المخزن الخاص بك إلى صنف أساسي:

| العقد | ما يوفره Shieldon | ما يحتفظ به |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`، `InMemoryRuleRepository` | عمليات الحظر والسماح. |
| `LogRepository` | `SqlLogRepository`، `InMemoryLogRepository` | الطلبات المحجوبة. |
| `SettingsRepository` | `SqlSettingsRepository`، `InMemorySettingsRepository` | إعدادات وقت التشغيل. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`، `InMemoryEdgeStateRepository` | عمليات تشغيل المزامنة الطرفية. |
| `CounterStore` | `SqlCounterStore`، `CacheCounterStore`، `InMemoryCounterStore` | العدادات والمجمعات. |
| `Cache` | لا شيء: اكتب واحداً فوق ذاكرتك المؤقتة، راجع [التخزين](storage.md#a-cache-of-your-own) | ما يحتفظ به `CacheCounterStore` و`CachedResolver`. |
| `ComponentRepository` | لا شيء | [المكوّنات](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`، `CachedResolver` | استعلامات DNS. |
| `EventDispatcherInterface` | `EventDispatcher` | الأحداث: أي كائن يملك `dispatch(event)`. |

تشغّل مجموعة الاختبارات اختبارات العقود نفسها على كل مخزن يشحنه Shieldon؛
شغّلها على مخزنك أيضاً، من مستودع الحزمة.

## انظر أيضاً {#see-also}

- [كيف يعمل](how-it-works.md): سلسلة الفحص التي تنضم إليها مرحلتك.
- [مكونات القواعد](rule-components.md): فحص الترتيب والتشغيل التجريبي.
- [PORTING.md](../../../PORTING.md): كيف تتبع نسخة Python الشيفرة المصدرية لـ
  PHP.
