# مكوّنات القواعد

[كل التوثيق](README.md)

في حزمة PHP، ترتّب صفحة مكوّنات القواعد في لوحة التحكم مراحل
الفحص، وتفعّلها أو تعطّلها، وتبني مكوّنات جديدة
دون كتابة كود. لا توجد لوحة تحكم في نسخة Python، لكنها تأتي بكل جزء تقوم
عليه تلك الصفحة، لذا يمكنك تقديم الشيء نفسه للمديرين لديك أو
إبقاؤه في الكود. تغطي هذه الصفحة مصدر الترتيب، وفحص
الترتيب الذي يقيّم أي ترتيب، وتغيير الترتيب في وقت التشغيل، والمكوّنات
المبنية من البيانات، والتشغيل التجريبي الذي يختبر طلبًا أمام
خط الأنابيب. ولمعرفة المراحل نفسها، راجع
[كيف يعمل](how-it-works.md).

## من أين يأتي الترتيب {#where-the-order-comes-from}

أبسط خط أنابيب هو القائمة التي تمرّرها إلى `InspectionPipeline`: إذ تعمل
المراحل بذلك الترتيب، والمرحلة التي تستبعدها لا تكلّف شيئًا. وللسماح
بتغيير الترتيب دون نشر جديد، صِف خط الأنابيب بدلًا من ذلك على هيئة
`PipelineLayout`: المراحل التي تضبطها، ومراحل Shieldon الخاصة
(`BuiltinStages.CLASSES`)، ومكوّناتك، مع ما خُزّن فوقها
في ثلاثة إعدادات وقت التشغيل:

- `pipeline.order`: الترتيب، ولا يُخزَّن إلا عندما يختلف عن
  الافتراضي.
- `pipeline.enabled` و`pipeline.disabled`: المراحل المفعّلة أو
  المعطّلة بخلاف وضعها الافتراضي. أما المرحلة التي لم تُبدَّل قط فتواصل اتباع
  الإعدادات.

وتُدمج هذه الإعدادات مع الإعدادات المضبوطة كلما رتّبت التخطيط (layout):

- عندما لا يكون هناك شيء مخزّن، تعمل المراحل المضبوطة بترتيبها.
  كما تُدرج مراحل Shieldon الخاصة التي تستثنيها الإعدادات أيضًا،
  معطّلةً، بعد المرحلة المدمجة التي تسبقها في الترتيب الافتراضي؛
  بينما تأتي المكوّنات قبل أول مرشح، معطّلةً.
- يُحتفظ بالترتيب المخزّن. وأي مرحلة أضيفت بعد ذلك (فئة أضيفت إلى
  الإعدادات، أو مكوّن جديد) توضع بعد المرحلة التي تسبقها في
  الترتيب الافتراضي؛ أما المرحلة التي لم تعد موجودة فتُستبعد وتُدرج في
  `layout.unknown`.
- المرحلة الموجودة في `pipeline.disabled` تكون معطّلة، والموجودة في `pipeline.enabled` تكون مفعّلة،
  وأي مرحلة أخرى تكون مفعّلة إذا أدرجتها الإعدادات.

```python
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
settings = Settings.resolve({}, store.all(), schema)

# How each stage is built when it is switched on.
factories = {
    IpRule: lambda: IpRule(allow=config.IP_ALLOW),
    RuleListRule: lambda: RuleListRule(rules, clock),
    ProbeRule: lambda: ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
    UserAgentRule: lambda: UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
    FrequencyFilter: lambda: FrequencyFilter(counters, clock, per_second=5, per_minute=60),
}


def entry(stage_class: type) -> PipelineEntry:
    return PipelineEntry(stage_class.describe(), StageSource.BUILTIN, True, stage_class)


layout = PipelineLayout.arrange(
    [entry(stage_class) for stage_class in factories],  # configured, in this order
    [entry(stage_class) for stage_class in BuiltinStages.CLASSES],
    [],  # components, below
    settings.get("pipeline.order"),
    settings.strings("pipeline.enabled"),
    settings.strings("pipeline.disabled"),
)


def build(entry: PipelineEntry):
    if entry.component is not None:
        return ComponentStage(entry.component)
    return factories[entry.stage_class]()


pipeline = InspectionPipeline([build(entry) for entry in layout.enabled()])
```

لا تُبنى إلا المراحل المفعّلة، لذا فالمرحلة المعطّلة لا يُشغَّل
مُنشئها أبدًا، ولا يمكن لخياراتها المعطوبة أن تعطّل أي طلب.
ويسرد `layout.entries` كل مرحلة، مفعّلة أو معطّلة، مع وصفها (اسم،
وما تقرره، وما تكلفته على الطلب)، وهو ما ستعرضه صفحة إدارة
خاصة بك. امنح `PipelineEntry` الخاص بمرحلة من مراحلك
المصدر `StageSource.APP`.

## فحص الترتيب {#the-order-check}

يقيّم `OrderJudge().judge(layout, temporary_bans)` المراحل المفعّلة،
بالترتيب، ويعيد نتائجه؛ ويبيّن `finding.is_error()` أيها
يجب رفضه. ولا تُقيَّم إلا المراحل التي تصف ما هي
([`DescribedStage`](extending.md#describing-your-stage)).

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

تنطبق بعض القواعد على أي مرحلة، انطلاقًا مما تصرّح به عن عملها:

| النتيجة | النوع | السبب |
|---|---|---|
| مرحلة يمكنها السماح تعمل أسفل مرشح | خطأ لمراحل Shieldon الخاصة، تحذير لمكوّن أو مرحلة تطبيق | الزائر الذي تمرّره يُحتسب أولًا، وقد يتعرض للتحدي قبلها. وقد يقصد المكوّن ذلك (إحصاء الجميع، ثم تمرير API لتجاوز فحص ملف تعريف الارتباط). |
| مرحلة ترفض أو تتحدى (ليست مرشحًا، ولا يمكنها السماح) تعمل أسفل مرشح | تحذير | يُحتسب الطلب أولًا، وقد يتحداه المرشح أو يحظره بدلًا منها. |
| استعلام DNS لا يمكنه السماح يعمل قبل مرحلة أرخص ترفض | تحذير | الطلب الذي كانت المرحلة الأرخص سترفضه يكلّف استعلامًا. |
| كل المراحل معطّلة | تحذير | يُسمح لكل طلب بالمرور. |

وهناك قواعد أخرى تحرس ما يتوقعه المدير من مراحل Shieldon الخاصة، عبر
معرّفها:

| النتيجة | النوع | السبب |
|---|---|---|
| القواعد المخزنة (`rule_list`) تعمل أسفل مرحلة تحجب (ليست مرشحًا)، عدا قاعدة IP ومرحلة يمكنها السماح (الصف التالي) | خطأ | العنوان المسموح به عبر `AllowIp` قد يظل محجوبًا. |
| مرحلة يمكنها السماح، عدا قاعدة IP، تعمل أعلى القواعد المخزنة | خطأ للزواحف الموثوقة، تحذير لمكوّن أو مرحلة تطبيق | من تدخله يتخطى حالات الحظر اليدوي والمؤقت. |
| قاعدة IP (`ip`) تعمل أسفل مرحلة تحجب، عدا القواعد المخزنة | خطأ | لم تعد قائمة السماح فيها هي الغالبة. |
| القواعد المخزنة تعمل أعلى قاعدة IP | تحذير | يغلب الحظر على قائمة السماح لعناوين IP. |
| مكوّن أو مرحلة تطبيق يمكنها السماح تعمل أعلى قاعدة IP | تحذير | من تدخله يتخطى قائمة رفض IP. |
| مرحلة تحجب (ليست مرشحًا) ولا يمكنها السماح، عدا قاعدة IP والقواعد المخزنة ومرحلة تطلب الحظر، تعمل أعلى الزواحف الموثوقة | تحذير | محرك البحث الحقيقي الذي تطابقه يُحجب قبل التحقق منه. |
| مرحلة تطلب الحظر (مصيدة المخترقين، فحص الماسحات الضوئية) تعمل أعلى مرحلة يمكنها السماح، عدا قاعدة IP والقواعد المخزنة | تحذير | من كانت تلك المرحلة ستدخله، مثل زاحف موثوق، يُحظر بدلًا من ذلك. |
| حد المتصلين في آن واحد يعمل دون وجود مرشح التكرار أعلاه | تحذير | البوت الذي يسقط ملف تعريف الارتباط يحجز مقعدًا في كل طلب. |
| القواعد المخزنة معطّلة بينما الحظر المؤقت مفعّل | تحذير | تُخزَّن حالات الحظر ولا يعمل أي شيء بناءً عليها. |

لذلك أبقِ [مصيدة المخترقين](honeypot.md#where-it-sits-in-the-order) و
[فحص الماسحات الضوئية](scanner-probes.md#hits-that-do-not-ban) أسفل قاعدة IP
والقواعد المخزنة والزواحف الموثوقة.

أما التحذيرات التي ترخي جدار الحماية (مكوّن أو مرحلة تطبيق يمكنها
السماح أعلى القواعد المخزنة أو قاعدة IP، أو القواعد المخزنة معطّلة
بينما الحظر المؤقت مفعّل، أو كل المراحل معطّلة) فتعلن ذلك عبر
`finding.problem.needs_confirmation()`: وينبغي لصفحة إدارة خاصة بك أن
تطلب كلمة المرور مجددًا قبل حفظها، كما تفعل لوحة التحكم في PHP.

## تغيير الترتيب في وقت التشغيل {#changing-the-order-at-run-time}

يخزّن `ArrangePipeline` ترتيبًا جديدًا وحالات التبديل: يعمل المقيّم أولًا،
والترتيب الذي يحتوي على خطأ يطلق `PipelineRefused` (وتبيّن `findings` الخاصة به السبب)
ولا يُخزَّن شيء؛ وإلا فلا يُكتب إلا ما يختلف عن الإعدادات
عبر [`UpdateSettings`](configuration.md#changing-a-setting)،
فيقرؤه كل خادم اعتبارًا من الطلب التالي:

```python
from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.pipeline_refused import PipelineRefused

update = UpdateSettings(store, schema, {})
order = layout.ids()  # every stage id, once, in the new order
# Every stage to switch off: those off now, and the user agent rule.
disabled = [entry.id() for entry in layout.entries if not entry.enabled] + ["user_agent"]

try:
    layout, warnings = ArrangePipeline(update)(layout, order, disabled, temporary_bans=True)
except PipelineRefused as refused:
    print([finding.problem.value for finding in refused.findings])
```

يسمّي `order` كل مرحلة مرة واحدة، ويسمّي `disabled` كل مرحلة ستكون معطّلة
بعد ذلك؛ وأي مرحلة يستبعدها تُفعَّل.

يعطي `layout.reset()` التخطيط دون أي شيء مخزّن، ويعطي
`layout.to_settings()` القيم المراد تخزينها والمفاتيح المراد نسيانها
لتخطيط خاص بك. قد يجتاز شخصان يحفظان في الوقت نفسه الفحص كلٌّ
على حدة؛ لذا احتفظ بقفل خاص بك حول التغيير إذا كانت صفحة الإدارة لديك
تسمح بذلك.

## المكوّنات المبنية من البيانات {#components-built-from-data}

المكوّن مرحلة مبنية من البيانات لا من الكود: اسم، والغرض
منه، وشرط واحد إلى 20 شرطًا، وهل يجب أن يستوفي الطلب جميعها أم
أيًا منها، ثم السماح به أو رفضه أو تحديه. ويشغّله `ComponentStage` في
موضعه الخاص من خط الأنابيب، باسم `component:<id>`. ويقرأ الشرط
المسار (يساوي، يبدأ بـ، يطابق نمطًا)، أو الطريقة، أو ترويسة (مُرسلة،
تساوي، تحتوي)، أو وكيل المستخدم (يحتوي، يساوي) أو العنوان (ضمن نطاق IPv4
أو IPv6)، ويمكن نفيه.

```python
import json

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator

admin = Component(
    1,
    "Admin area",
    "Challenges the admin area from outside the office.",
    ComponentMatch.ALL,
    ComponentAction.CHALLENGE,
    [
        Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin"),
        Condition(ConditionField.IP, ConditionOperator.IN_RANGE, "203.0.113.0/24", negate=True),
    ],
)

# The same component, as stored: to_dict() and from_dict() are JSON-safe.
stored = json.dumps(admin.to_dict())
admin = Component.from_dict(json.loads(stored), id=1)

pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), ComponentStage(admin)]
)
```

يتحقق `Component.from_dict()` من كل شيء ويطلق `InvalidComponent`
(وهو `ValueError` يسمّي حقله `field` ما هو الخطأ) للبيانات التي لا
تتوافق، مثل صف عُدّل يدويًا. ولكي يشارك المكوّن في تخطيط، امنح كل
واحد `PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)`؛ ويبدأ المكوّن الجديد معطّلًا. واحفظها في
مخزن خاص بك يطبّق عقد `ComponentRepository` (بحد أقصى
100، `Component.MAX_COMPONENTS`).

### كيف يُطابَق المسار {#how-a-path-is-matched}

- يُقرأ مسار الطلب بطريقتين، تُفك ترميزه في كلتيهما مرة واحدة: كما يطابقه
  الموجّه (`Visitor.router_path`: تُزال `/` الختامية، ثم
  يُفك الترميز، فتبقى `//` في البداية و`.` و`..` و`/` المرمّزة)، و
  محلولًا (`Visitor.normalized_path`)، مع طيّها. وبذلك فإن
  `/%61dmin` و`/admin/` هما `/admin` في الحالتين، بينما `/x/../admin`
  و`//admin` و`/admin%2F` مسارات أخرى عند الموجّه، و`/admin`
  بعد الحل. ولأن السماح يتطلب القراءتين معًا، فهذا يميل إلى
  جانب الأمان. ولا يَعُدّ "يبدأ بـ" أبدًا مقطعًا فارغًا واقعًا أسفل المسار،
  لذا فإن `/webhooks//x` ليس تحت `/webhooks`.
- المكوّن الذي يرفض أو يتحدى يُطابق عندما تتحقق شروطه
  في أي من القراءتين، لذا يظل `/x/../admin` محجوبًا برفض على
  `/admin`؛ أما المكوّن الذي يسمح فلا يُطابق إلا عندما تتحقق في كلتيهما، لذا
  لا يمكن لـ `/x/../webhooks` أو `/webhooks/../admin` استعارة سماح مكتوب
  لـ `/webhooks`. ويتبع شرط المسار المنفي القاعدة نفسها.
- يُكتب مسار الشرط بصيغته المحلولة (مفكوك الترميز، دون `//` أو `.`
  أو `..` أو `/` ختامية).
- يقارن "يساوي" المسار بأكمله؛ ويتوقف "يبدأ بـ" عند حدود مقطع، لذا
  فإن `/webhooks` يطابق `/webhooks` و`/webhooks/github` لكنه لا يطابق
  `/webhooksevil`؛ ويمثّل `*` في النمط أي سلسلة من الأحرف، بما فيها
  `/`.
- الطريقة `GET` تطابق أيضًا `HEAD`، التي يجيب عنها كل إطار عمل
  كما يجيب عن `GET`.

لا توجد تعابير نمطية (regular expressions)، لذا لا يمكن جعل الشرط بطيئًا؛
ويحتوي النمط على 8 رموز `*` على الأكثر. والطلب الذي يحجبه مكوّن يحصل على السبب
`custom_rule` وعلى اسم المكوّن بوصفه التفصيل. ولا تستطيع المكوّنات
قراءة سلسلة الاستعلام أو الجسم (فـ `Visitor` لا يحمل أيًا منهما). ولأي
شيء لا يستطيع الشرط التعبير عنه، اكتب
[مرحلة خاصة بك](extending.md#your-own-stage).

## تجربة طلب {#try-a-request}

يمرّر `PipelineTrial` طلبًا نموذجيًا عبر تخطيط ويبيّن أي
مرحلة ستحسمه ولماذا. ولا تعمل إلا المراحل التي تُفحص في الذاكرة (قواعد
IP ووكيل المستخدم والترويسات، ومصيدة المخترقين، وفحص الماسحات الضوئية،
والمكوّنات، ومرحلة من مراحلك تصرّح بذلك): أما القواعد المخزنة، و
الزواحف الموثوقة، وقاعدة DNS العكسي، والمرشحات فتُتخطّى، لذا فإن
التجربة لا تحتسب شيئًا ولا تخزّن شيئًا ولا تستعلم عن شيء.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## انظر أيضًا {#see-also}

- [كيف يعمل](how-it-works.md): المراحل وأحكامها.
- [التوسيع](extending.md): مراحلك الخاصة، التي تشارك في
  التخطيط وفي الفحص.
- [الإعدادات](configuration.md#run-time-settings): الإعدادات التي
  يقرؤها التخطيط.
