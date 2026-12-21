# ملف تعريف ارتباط JavaScript

[جميع الوثائق](README.md)

يتحدى `CookieFilter` العملاء الذين لا يشغّلون JavaScript. تغطي هذه الصفحة كيفية تفعيله، والسكربت الذي يضبط ملف تعريف الارتباط، والطلبات التي تحمله (AJAX، وتطبيقات الصفحة الواحدة، والمضيفين الآخرين، وعملاء API)، وما لا يوقفه المرشّح.

## التفعيل {#turning-it-on}

1. أضف `CookieFilter` إلى مسار الفحص (pipeline)، بعد مرشّح التكرار:

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. اطبع السكربت الخاص به في وسم `<head>` لكل صفحة يحميها جدار الحماية، قبل سكربتاتك الخاصة. يعيده `cookie_filter.script(nonce)`، مع قيمة nonce الخاصة بسياسة Content-Security-Policy إن مرّرتها:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   وهو سكربت مضمّن واحد يضبط ملف تعريف الارتباط لمدة 30 يومًا:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   في القوالب، اعرض السلسلة النصية دون تهريب (escaping) (`{{ cookie_script|safe }}` في Jinja وDjango، و`Markup(...)` في Flask).

يرسل المتصفح بعد ذلك ملف تعريف الارتباط مع كل طلب إلى المضيف نفسه، بما في ذلك طلبات `fetch` وXHR من الصفحة، فتمر بنجاح. أما الطلبات التي تفتقر إليه فتُحسب لكل عميل: يمر عدد `limit` منها (5) خلال `window` من الثواني (ساعة واحدة)، نظرًا لأن الزيارة الأولى لا تحمل ملف تعريف ارتباط بعد؛ ثم يتم تحدي الطلب التالي، ويُحظر العميل مثل أي زائر آخر تم تحديه.

## طلبات AJAX وواجهات برمجة التطبيقات (APIs) {#ajax-and-apis}

المهم هو ما إذا كان العميل قد شغّل السكربت، لا ما إذا كان الطلب من نوع AJAX:

| الطلب | هل يحمل ملف تعريف الارتباط؟ |
|---|---|
| `fetch` / XHR / htmx من صفحة طبعت السكربت | نعم، على المضيف نفسه. |
| تطبيق صفحة واحدة (SPA) لا يولّد تطبيق Python الخاص بك شيفرة HTML الخاصة به، على المضيف نفسه | فقط إذا ضبط التطبيق ملف تعريف الارتباط بنفسه (أدناه). |
| واجهة أمامية على مضيف آخر (`app.example.com` تستدعي `api.example.com`) | لا: ملف تعريف الارتباط يُضبط لمضيف الصفحة فقط. |
| curl، وتطبيقات الجوال، والخطافات البرمجية (webhooks)، والخوادم الأخرى، وعملاء API | لا. |

العملاء الذين لا يحملون ملف تعريف الارتباط يتم تحديهم بعد `limit` من الطلبات، وهو تحدٍّ لا يستطيع عميل API حلّه. لذا أبقِ مسارات مثل هؤلاء العملاء خارج البرمجية الوسيطة (middleware) الخاصة بجدار الحماية: غلّف فقط الجزء من موقعك الذي يقدّم الصفحات، وركّب واجهة API إلى جانبه (راجع [نقاط التركيب](middleware.md#mount-points)). تنطبق المراحل على كل طلب تراه البرمجية الوسيطة، فلا يمكن تعطيل المرشّح لبعض المسارات فقط.

## واجهة أمامية لا يولّدها تطبيقك {#a-front-end-not-rendered-by-your-app}

تقوم الواجهة الأمامية التي لا يولّدها تطبيق Python الخاص بك بضبط ملف تعريف الارتباط نفسه قبل طلبها الأول، باستخدام قيمتي `name` و`value` اللتين مرّرتهما إلى المرشّح:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## ما لا يوقفه المرشّح {#what-it-does-not-stop}

لا يحمل ملف تعريف الارتباط أي سرّ ولا يمكن جعله `HttpOnly` لأن JavaScript هو من يكتبه. أي بوت يضبطه يدويًا سيمر: يقتصر دور المرشّح على استبعاد العملاء الذين لا يشغّلون أي سكربت على الإطلاق، بينما يواصل مرشّح التكرار عدّ طلبات الجميع.

## انظر أيضًا {#see-also}

- [آلية العمل](how-it-works.md#filters): المرشّحات الأخرى.
- [محركات CAPTCHA](captcha.md): ما يراه العميل عند التحدي.
