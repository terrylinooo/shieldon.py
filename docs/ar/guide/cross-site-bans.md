# حظر الطلبات المرسلة لمواقع أخرى

[جميع الوثائق](README.md)

تقوم [مصيدة Honeypot](honeypot.md) و[مسابر الفحص](scanner-probes.md) بحظر العميل عند طلبه لعنوان URL لا يطلبه أي زائر لموقعك. تشرح هذه الصفحة سبب رفض الطلب الذي يجريه المتصفح لصالح موقع آخر دون حظره افتراضيًا، وما الذي يلتقطه المفتاح الذي يحظر تلك الطلبات أيضًا، وما هي تكلفته.

## المخاطر {#the-risk}

كلا العنوانين عامان، لذا يمكن لأي شخص وضعهما في صفحة ما: إن وضع
`<img src="https://your-site/.env">` في منتدى يجعل متصفح كل قارئ يطلبه من عنوان القارئ نفسه. ومن شأن حظر تلك الطلبات أن يتيح لأي صفحة التسبب في حظر زوار موقعك.

## ما ترسله المتصفحات {#what-browsers-send}

توضح المتصفحات مصدر الطلب عبر الترويسة `Sec-Fetch-Site`:

| القيمة | الطلب |
|---|---|
| `same-origin` | من صفحات موقعك نفسه. |
| `none` | عنوان تمت كتابته يدويًا، أو من الإشارات المرجعية. |
| `same-site` | من أصل آخر يتبع للموقع نفسه (نطاق فرعي شقيق). |
| `cross-site` | من أي موقع آخر. |

افتراضيًا، يُرفض الطلب المرسل لصالح موقع أو أصل آخر (`cross-site` أو `same-site`)، ولكن دون حظر أي جهة. تحتوي كل مرحلة على مفتاح تبديل لحظر هذه الطلبات أيضًا، وكلاهما معطّل افتراضيًا:

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

يحمل إعدادا وقت التشغيل `honeypot.ban_cross_site` و`probes.ban_cross_site` المفتاحين نفسيهما؛ راجع [الإعدادات](configuration.md#run-time-settings).

## مفتاح التبديل {#the-switch}

- **معطّل** (الوضع الافتراضي): لا يمكن لأي جهة التسبب في حظر زوارك عبر تضمين عنوان URL. ومع ذلك، فإن الترويسة تعتمد على ما يصرّح به العميل، لذا فإن أي ماسح يرسل `Sec-Fetch-Site: cross-site` مع كل طلب يُرفض في كل مرة ولا يُحظر أبدًا.
- **مفعّل**: يتم حظر تلك الماسحات، كما يُحظر أي زائر دفعت صفحةٌ ما متصفحَه إلى طلب العنوان (صورة، أو ping لرابط، أو جلب مسبق prefetch، أو رابط متَّبع)، على أي موقع، طالما بقيت تلك الصفحة متاحة.

لا يلتقط هذا المفتاح سوى الماسح البسيط الذي يزوّر قيمة `cross-site`. أما الماسح الذي يرسل ما يرسله العنوان المكتوب يدويًا (`Sec-Fetch-Site: none` مع `Sec-Fetch-Dest: document`) فيُرفض في كل مرة دون أن يُحظر أبدًا، أيًا كان وضع المفتاح؛ لأن الشخص الذي يلصق الرابط يرسل الترويسات نفسها.

## سبب وجود مفتاحين منفصلين {#why-there-are-two-switches}

المفتاحان منفصلان لاختلاف حجم المخاطرة. مسارات مسابر الفحص معروفة للجميع، لذا يمكن لأي صفحة تضمين أحدها. أما رابط الطُعم في مصيدة Honeypot فيكون مخفيًا داخل سكربتاتك، ويجب على الصفحة قراءة حزمة الشيفرة الخاصة بك للعثور عليه أولًا؛ لذا فإن تفعيل مفتاح مصيدة Honeypot أقل تكلفة. أبقِ مفتاح مسابر الفحص معطّلًا ما لم تكن مثل هذه الماسحات تزعجك أكثر من تلك المخاطرة.

أما المتصفح الأقدم من أن يرسل ترويسات `Sec-Fetch-*` (مثل Safari قبل عام 2023) فيُحظر في كلتا الحالتين، تمامًا مثل الماسح.

## انظر أيضًا {#see-also}

- [مصيدة Honeypot](honeypot.md#hits-that-do-not-ban): الطلبات الأخرى التي ترفضها مصيدة Honeypot دون حظر.
- [مسابر الفحص](scanner-probes.md#hits-that-do-not-ban).
