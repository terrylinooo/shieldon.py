# مصيدة المخترقين

[كل التوثيق](README.md)

تستخرج الماسحات نقاط نهاية API من سكربتات الموقع وتجرّبها. وتمنحها
مصيدة المخترقين (Honeypot) بعضًا منها لتعثر عليه: عناوين URL وهمية تبدو كنقاط نهاية للدفع
والطلبات والحسابات، مخفية في ملفات JavaScript المبنية لديك، ولا يطلبها أي
إنسان أبدًا. تغطي هذه الصفحة ما يحدث عند طلب أحدها،
والطلبات التي تُرفض دون حظر، وكيفية إعداد
الفخاخ، وكيفية إبقائها عاملة.

![مصيدة المخترقين: يكتب TrapGenerator المسارات الوهمية في shieldon-honeypot.json؛ ويكتبها بناء الواجهة الأمامية لديك داخل ملفات JavaScript المبنية؛ والماسح الذي يطلب مسارًا وهميًا يصل إلى البرمجية الوسيطة فيُرفض ويُحظر، بينما يُرفض طلب المتصفح العابر للمواقع ولا يُحظر افتراضيًا.](../../images/honeypot.svg)

## ما يفعله الفخ {#what-a-trap-does}

الطلب الموجَّه إلى فخ، بأي طريقة كانت، يُرفض ويُحظر العنوان
لمدة `ban_seconds` (يوم واحد؛ والقيمة `None` تعني حظرًا دائمًا، مما يدفعه أيضًا إلى
[جدران الحماية الطرفية](edge-firewalls.md)؛ بينما يبقى الحظر الذي ينتهي داخل
التطبيق). ويحصل على السبب `honeypot`، ويُرسل به [تنبيه](alerts.md) كـ
`honeypot_ban`. ولا تفعل المرحلة سوى طلب الحظر: امنح `Firewall`
كائن `RequestedBans` لتخزينه.

## الطلبات التي لا تسبب الحظر {#hits-that-do-not-ban}

تُرفض بعض الطلبات دون حظر، حتى لا يتمكن أحد من تسليط المصيدة على
زوارك أنفسهم:

- طلب متصفح لا يصدر عن سكربت موقعك نفسه عند الجلب: لا يُحظر إلا
  الطلب الذي يحمل `Sec-Fetch-Site` بقيمة `same-origin` (أو `none`)، و`Sec-Fetch-Dest` بقيمة `empty`،
  و`Sec-Fetch-Mode` بقيمة `cors` (أو `same-origin`)، ودون `Sec-Purpose`.
  فوسم `<img>` في موقع آخر يشير إلى فخ، أو رابط إليه،
  أو `<a ping>` أو `<link rel=prefetch>` في HTML ينشره مستخدموك لا يحظر
  أحدًا. أما الطلب الخالي من أي من هذه الترويسات (الماسحات، السكربتات،
  عملاء سطر الأوامر) فيُحظر، ما لم يرسل `Sec-Purpose` (جلب
  مسبق أو تصيير مسبق).

  تُعد هذه الترويسات كلام العميل نفسه: فالماسح الذي يرسل
  `Sec-Fetch-Site: cross-site` مع كل طلب يفلت من الحظر. يظل كل
  طلب من طلباته إلى الفخ مرفوضًا، لكن عنوانه لا
  يُحظر عن بقية الموقع. ولحظره على أي حال، مرّر
  `ban_cross_site=True`: وعندها يحظر الطلب الذي يقول `Sec-Fetch-Site: cross-site`
  أو `same-site` أيًا كانت ترويساته الأخرى. والثمن هو
  الهجوم الذي يمنعه الوضع الافتراضي: إذ يمكن لأي صفحة يفتحها زوارك حينها
  وضع فخ داخل وسم `<img>` والتسبب في حظرهم. الفخ مخفي داخل
  سكربتاتك، لذا لا بد للصفحة من قراءة حزمتك للعثور على واحد؛ راجع
  [حظر الطلبات الصادرة من مواقع أخرى](cross-site-bans.md).
- العنوان الداخلي (loopback أو الخاص أو CGNAT). خلف وكيل لا يثق به
  `VisitorFactory`، يبدو كل عميل كأنه الوكيل؛
  وحظره سيحظر الجميع. ثِق بوكلائك أولًا؛ راجع
  [التثبيت](installation.md#behind-a-cdn-or-a-load-balancer).

## الإعداد {#setting-it-up}

1. أنشئ ملف الفخاخ مرة واحدة والتزمه (commit) مع التطبيق:

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   يكتب هذا مسارات مثل `/api/v2/payments/paypal/capture/8f3a1c` أو
   `/billing/invoices/2210984/pdf`، مع اسم لكل منها
   (`paymentsPaypalCapture`). ويحدد `allowed` ما إذا كان يجوز استخدام مسار ما:
   ارفض المسارات التي يقدّمها تطبيقك، وسيُنشئ المولّد مسارًا آخر.

2. ضع المسارات في ملفات JavaScript المبنية لديك، حيث تبحث الماسحات ولا
   تستدعيها أي صفحة. الملف بصيغة JSON خالصة؛ اقرأه أثناء البناء
   واكتب وحدة تستوردها حزمتك، مثل خريطة لنقاط النهاية:

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   استوردها من سكربت تحمّله صفحاتك (وأشِر إليها، لكي يحتفظ بها
   أداة التحزيم)، على هيئة سلاسل نصية يظنها أي ماسح يقرأ السكربت
   نقاط نهاية. لا يُستدعى هذا الكود أبدًا: فلا يطلب شيئًا.

3. ضع `HoneypotRule` في خط الأنابيب أسفل قاعدة IP والقواعد
   المخزنة، وامنح `Firewall` كائن `RequestedBans`:

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. انشر التطبيق مع ملف الفخاخ. ترى البرمجية الوسيطة كل طلب، لذا يصل
   الفخ إلى المرحلة أيًا كانت مساراتك؛ ولا حاجة إلى أي route.
   وعلى [عدة خوادم](several-servers.md)، يُنشر الملف مع كل
   عملية نشر، مثل الكود تمامًا.

## إدارة الفخاخ {#managing-the-traps}

احتفظ بكائن `TrapFile` واحد للعملية: فهو يقرأ الملف مرة واحدة ويحتفظ
بما قرأه ما دام الملف لم يتغير، لذا يكلّف كل طلب
استدعاء `stat()` واحدًا. ويبيّن `traps.problem()` سبب تعذّر استخدام الملف
(مفقود، أو غير قابل للقراءة، أو ليس مجموعة فخاخ صالحة)؛ ولا يطلق `traps.load()` أي استثناء أبدًا،
ومن دون فخاخ تسمح المرحلة للجميع بالمرور.

لتدوير الفخاخ، اكتب ملفًا جديدًا، وأعد بناء الواجهة الأمامية وانشر
الاثنين معًا. تقرأ المرحلة الملف الجديد في الطلب التالي. ويطابق الطلب
الفخ أيًا كانت حالة أحرفه وطريقته، بعد إسقاط سلسلة الاستعلام
و`/` الختامية.

## موضعها في الترتيب {#where-it-sits-in-the-order}

أبقِ `HoneypotRule` أسفل قاعدة IP والقواعد المخزنة والزواحف
الموثوقة (يحذّر [فحص الترتيب](rule-components.md#the-order-check)
خلاف ذلك): فالعنوان المسموح به والزاحف الموثوق، الذي يصيّر
السكربتات وقد يتبع عنوان URL يجده، يتخطيانها.

العميل الذي يدّعي وكيل مستخدم لزاحف (أحد `crawlers` التي
تمرّرها) ولم تتمكن مرحلة الزواحف الموثوقة من التحقق منه (نفدت ميزانية
الاستعلام، أو فشل DNS) يُحظر لمدة 10 دقائق على الأكثر؛ ومن دون تلك
المرحلة أعلاها، لا يفحص شيء ذلك الادعاء، لذا اترك `crawlers` فارغة
وسيُحظر كأي أحد آخر. أما الزائر الخاضع أصلًا لحظر مؤقت فيحصل على
صفحة التحدي عند طلب الفخ، كما في أي صفحة: إذ يأتي الحظر بعد
الحظر المؤقت. اسمح لأجهزة المراقبة وماسحات الأمان الخاصة بك قبل
توجيهها إلى الموقع.

## انظر أيضًا {#see-also}

- [فحص الماسحات الضوئية](scanner-probes.md): المرحلة الأخرى التي تحظر بسبب
  عنوان URL لا يطلبه أي زائر.
- [حظر الطلبات الصادرة من مواقع أخرى](cross-site-bans.md).
