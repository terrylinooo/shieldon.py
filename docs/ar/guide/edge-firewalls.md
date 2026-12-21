# جدران الحماية الطرفية

[جميع الوثائق](README.md)

يحدد Shieldon من يُحظر؛ ويمكن لجدار حماية طرفي (Cloudflare، أو AWS WAF،
أو Google Cloud Armor، أو Azure WAF) إسقاط أولئك العملاء قبل أن يصلوا
إلى الخادم. تغطي هذه الصفحة ما يتم دفعه وما لا يُدفع أبدًا، وإعداد
المزامنة، وإعداد كل مزود وحدوده، وقراءة العنوان الحقيقي للعميل خلف الحافة.

- [ما يتم دفعه](#what-is-pushed)
- [ما لا يُدفع أبدًا](#what-is-never-pushed)
- [آلية عمل المزامنة](#how-the-sync-works)
- [الإعداد](#setting-it-up)
- [المزودون](#providers)
- [عنوان IP الحقيقي للعميل خلف الحافة](#the-real-client-ip-behind-an-edge)

## ما يتم دفعه {#what-is-pushed}

- **عمليات الحظر الدائمة وعمليات الحظر اليدوية**: كل حظر يدوي (بمدة
  انتهاء أو بدونها)، وعمليات الحظر المؤقتة التي تصاعدت إلى دائمة،
  وعمليات الحظر الدائمة التي طلبتها مرحلة ما (تلك الخاصة بـ
  [مصيدة Honeypot](honeypot.md) أو [مسابر الفحص](scanner-probes.md)، مع
  `ban_seconds=None`). أما الحظر الذي تطلبه مرحلة ما مع مدة انتهاء فلا
  يُدفع: إذ سيسبب تقلبًا مستمرًا في القائمة الطرفية وقد يدفع عمليات
  الحظر اليدوية إلى تجاوز الحد الأقصى.
- **عمليات الحظر المؤقتة تبقى في التطبيق.** يتحدى جدار الحماية أولئك
  الزوار، وحل اختبار CAPTCHA يرفع الحظر، وهو أمر لا يستطيع فعله أبدًا
  عميلٌ أُسقط عند الحافة.
- **عمليات الحظر اليدوية أولًا، ثم الأحدث، حتى حد أقصى** (`max_entries`،
  1,000 افتراضيًا)، حتى لا تأخذ عمليات الحظر التلقائية مكان حظر يدوي
  أبدًا. تبقى عمليات الحظر الأقدم التي تتجاوز الحد لدى جدار الحماية،
  الذي يواصل رفضها. أبقِ الحد الأقصى ضمن حدود المزود (راجع كل
  [مزود](#providers)).

`DesiredBlocklist.pushes(rule)` هو الاختبار: فهو يخبرك ما إذا كانت قاعدة
مخزنة من القواعد التي تدفعها المزامنة.

## ما لا يُدفع أبدًا {#what-is-never-pushed}

لا يُدفع أي إدخال أبدًا عندما يتشارك أي عنوان مع:

- نطاق ذي غرض خاص: النطاقات الخاصة، وحلقة الاسترجاع (loopback)،
  والارتباط المحلي (link-local)، وCGNAT، والتوثيق، والقياس المرجعي
  (benchmarking)، والبث المتعدد (multicast)، والنطاقات المحجوزة؛
- `never_block`: العناوين والنطاقات التي تدرجها، مثل عناوين الخادم نفسه،
  وموازنات التحميل الخاصة به، والمكتب؛
- `allowed`: قائمة السماح لعناوين IP التي يستخدمها `IpRule` لديك؛
- زاحف تحقق منه `TrustedBotRule`، عندما تمرر `is_verified` الخاص به
  بوصفه `is_trusted_bot`.

## آلية عمل المزامنة {#how-the-sync-works}

تقرأ كل عملية تشغيل قائمة المزود، وتقارنها بعمليات الحظر التي يجب أن
تكون هناك، وتطبّق الفرق، بدءًا بعمليات الإزالة؛ وبذلك تغادر القائمة
عمليات الحظر المرفوعة والمنتهية الصلاحية، ويُصحَّح أي تشغيل فاشل أو
انقطاع لدى المزود أو تعديل يدوي في التشغيل التالي. يزيل Shieldon أي شيء
لم يضعه هناك بنفسه، لذا **امنح Shieldon قائمة خاصة به**، محجوبة بقاعدة
WAF واحدة. لا حاجة لأي حزمة SDK سحابية: إذ يُخاطَب كل مزود عبر عميل HTTP
الموجود في المكتبة القياسية، وتُوقَّع طلبات AWS بـ Signature Version 4،
ويُستخدم مفتاح حساب خدمة Google عبر موقِّع RSA مدمج. لا شيء هنا يعمل
ضمن مسار الطلب، لذا فإن أي انقطاع عند الحافة لا يبطئ موقعك أبدًا.

## الإعداد {#setting-it-up}

شغّل المزامنة من cron، كل خمس دقائق مثلًا، على خادم واحد، وبمخزن القواعد
نفسه الذي يستخدمه تطبيقك:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- يبني `EdgeProviders.from_settings()` مزودًا لكل مجموعة إعدادات مكتملة،
  ويستبعد تلك التي تكون إعداداتها فارغة أو مفقودة. أما المزود المضبوط
  بصيغة غير صالحة فيُستبعد ويُبلَّغ عنه (بـ `InvalidEdgeSetting` يسمّي
  المفتاح المسبب للخطأ، إلى الدالة القابلة للاستدعاء `report` الخاصة به
  أو إلى المسجّل `shieldon.edge`)، وتستمر البقية في المزامنة. مفاتيح كل
  مزود مدرجة تحت [المزودون](#providers).
- لا يرفع `run()` استثناءً أبدًا بسبب مزود: إذ توضح كل نتيجة ما تغيّر
  (`added`، و`removed`، و`held`، و`excluded`، و`over_cap`)، وعند الفشل
  سببه (`error`)، مع حجب بيانات الاعتماد؛ و`summary()` سطر واحد.
- شغّل مزامنة واحدة في كل مرة لكل قائمة: احتفظ بقفل خاص بك إن كان من
  الممكن أن يشغّلها خادمان في الوقت نفسه.
- لكي يصل الحظر إلى الحافة قبل التشغيل التالي، شغّل المزامنة بعد الحظر
  أيضًا، من خيط (thread) أو من طابور المهام لديك، وليس داخل الطلب أبدًا.

### الاحتفاظ بكل تشغيل {#keeping-each-run}

يشغّل `SyncEdge` الكائن `EdgeSync` نفسه ويحتفظ بكل تشغيل في
`EdgeStateRepository` (`SqlEdgeStateRepository`)، لاستخدامه في فحص صحة
أو في صفحة إدارة خاصة بك؛ ويطلق الحدث `EdgeSynced`:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

التشغيل التجريبي لا يغيّر شيئًا ولا يسجّل شيئًا. وتحمل إعدادات وقت
التشغيل `edge.drivers`، و`edge.max_entries`، و`edge.never_block`،
و`edge.dry_run`، و`edge.skip_trusted_bots`، و`edge.providers.<provider>.<field>`
(الحقول أدناه، مع ختم بيانات الاعتماد؛ راجع
[الإعدادات](configuration.md#credentials)) الخيارات نفسها، إن أردت أن تتيح
لمشرف تغييرها.

## المزودون {#providers}

أسماء المزودين هي `cloudflare` و`aws` و`google` و`azure`. يقدم كل قسم
الإعداد بأقل الأذونات الممكنة، والإعدادات التي يقرؤها
`EdgeProviders.from_settings()`، والحدود التي يجب إبقاء `max_entries`
ضمنها.

### Cloudflare {#cloudflare}

**قائمة IP (IP list)** واحدة على مستوى الحساب، تستخدمها **قاعدة WAF
مخصصة** واحدة على كل نطاق (zone) يجب أن يُسقط العملاء.

1. أنشئ قائمة مخصصة من نوع IP في الحساب (Manage Account >
   Configurations > Lists)، مثلًا `shieldon_bans`. لا تستخدمها لأي غرض
   آخر: فالمزامنة تحذف أي شيء لم تضعه هناك.
2. أضف قاعدة WAF مخصصة إلى النطاق، بالتعبير `ip.src in $shieldon_bans`،
   والإجراء Block
   ([استخدام القوائم في التعبيرات](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. أنشئ رمز API بالصلاحية الوحيدة **Account Filter Lists Edit** لذلك
   الحساب.
4. اضبط `cloudflare_api_token` و`cloudflare_account_id` و
   `cloudflare_list_id` (32 محرفًا ست عشريًا لكل من المعرّفين؛ ويظهر
   معرّف القائمة في رابطها بلوحة تحكم Cloudflare).

الحدود ([القوائم المخصصة](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- تقبل قائمة IP عناوين ونطاقات IPv4 من /8 إلى /32 وعناوين ونطاقات IPv6
  من /12 إلى /128؛ وتُرفض النطاقات الأوسع.
- عناصر القائمة عبر جميع القوائم المخصصة: 10,000 في خطط Free وPro
  وBusiness، و500,000 في Enterprise؛ وقائمة مخصصة واحدة في Free. اضبط
  `max_entries` أقل من حد خطتك مطروحًا منه ما تحتجزه القوائم الأخرى.
- بحد أقصى 1,000,000 تغيير عنصر، وبحد أقصى 30,000 طلب API يغيّر العناصر،
  خلال 12 ساعة. كل دفعة (batch) هي طلب واحد؛ ومع الدفعة الافتراضية البالغة
  1,000 والتشغيل كل خمس دقائق لا يقترب الأمر من أي من الحدين.

### AWS WAF {#aws-waf}

**مجموعتا IP (IP sets)**، واحدة `IPV4` وواحدة `IPV6` (تحتفظ مجموعة IP
بإصدار عنوان واحد فقط)، ويُشار إلى كل منهما ببيان مرجع مجموعة IP في قاعدة
Block ضمن قائمة التحكم بالوصول للويب (web ACL). يدير مزود واحد كلتيهما؛
وإذا أعطيته مجموعة واحدة فقط فستُستبعد عمليات حظر الإصدار الآخر بصفتها
غير مدعومة.

1. أنشئ مجموعتي IP في منطقة (Region) قائمة web ACL (بالنسبة لـ
   CloudFront، النطاق `CLOUDFRONT` في `us-east-1`)، مثلًا `shieldon-v4`
   (لـ IPv4) و`shieldon-v6` (لـ IPv6)، فارغتين. لا تستخدمهما لأي غرض آخر.
2. أضف قاعدة إلى قائمة web ACL: مطابقة "IP set" على كل مجموعة، بالإجراء
   Block (أو قاعدة واحدة بعبارة OR على كلتيهما).
3. أنشئ هوية IAM للمزامنة بهذه السياسة فقط (يظهر معرّفا ARN في صفحة كل
   مجموعة IP):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   مع `aws_scope` بقيمة `CLOUDFRONT` تكون المجموعات عالمية، فتصبح صيغة
   ARN الخاصة بها `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`.
4. اضبط `aws_access_key_id`، و`aws_secret_access_key`، و`aws_region`،
   و`aws_ipv4_set_name` مع `aws_ipv4_set_id`، و`aws_ipv6_set_name` مع
   `aws_ipv6_set_id`، و`aws_scope` (`REGIONAL`، الافتراضي، أو
   `CLOUDFRONT`). ومع بيانات الاعتماد المؤقتة، أضف أيضًا
   `aws_session_token`؛ وبما أنها تنتهي صلاحيتها، يجب أن يجدّدها ما يشغّل
   المزامنة.

المناطق التجارية ومناطق GovCloud (`us-gov-*`) مدعومة؛ وتُرفض مناطق الصين
(`cn-*`) والمناطق المعزولة (`*-iso*-*`) كخطأ في إعداد `aws_region`. تخرج
العناوين بصيغة CIDR (`192.0.2.44/32`).

الحدود ([حصص AWS WAF](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
10,000 عنوان بصيغة CIDR لكل مجموعة IP (ثابت؛ يرفض المزود كتابة المزيد،
لذا أبقِ `max_entries` ضمن 10,000 لكل إصدار)؛ و100 مجموعة IP لكل حساب
ومنطقة افتراضيًا؛ واستدعاء واحد في الثانية لإجراء Update وخمسة في الثانية
لإجراء Get، لكل حساب ومنطقة، وهو ما تُبقي الدفعة البالغة 10,000 التشغيلَ
ضمنه بأمان.

### Google Cloud Armor {#google-cloud-armor}

لا تستوعب قاعدة سياسة أمان Cloud Armor سوى عشرة نطاقات، لذا تذهب عمليات
الحظر إلى **مجموعات عناوين (address groups)** في Network Security يُشار
إليها بقاعدة رفض واحدة. تكون المجموعة لـ IPv4 أو IPv6، ثابتة عند الإنشاء،
وكذلك سعتها، لذا يحتفظ المزود باثنتين، واحدة لكل إصدار (يمكن الاستغناء
عن إحداهما). تتطلب مجموعات العناوين **Cloud Armor Enterprise** ولا تعمل
إلا مع سياسات الأمان الخلفية العالمية.

1. فعّل واجهة Network Security API (`networksecurity.googleapis.com`).
2. أنشئ المجموعات، مثلًا:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. أضف قاعدة رفض إلى سياسة الأمان الخلفية، بالتعبير
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. أنشئ حساب خدمة ومفتاح JSON له، وامنحه، على المشروع، دورًا مخصصًا
   يحتوي فقط على `networksecurity.addressGroups.get`
   و`networksecurity.addressGroups.update`
   و`networksecurity.operations.get`. كما يعمل الدور المحدد مسبقًا Compute
   Network Admin، لكنه يمنح صلاحيات أكثر بكثير.
5. اضبط `google_credentials` (مفتاح JSON نفسه، أو مسار الملف الذي يحمله،
   بحيث لا تقرؤه إلا عملية المزامنة)، و`google_ipv4_group` و/أو
   `google_ipv6_group`، واختياريًا `google_project_id` (`project_id`
   الخاص بالمفتاح افتراضيًا) و`google_location` (`global`).

الحدود ([الحصص](https://docs.cloud.google.com/armor/quotas)): تستوعب
المجموعة حتى السعة المحددة عند إنشائها، بحد أقصى 150,000 نطاق IPv4 أو
50,000 نطاق IPv6؛ ويغيّر الاستدعاء الواحد بحد أقصى 50,000 نطاق IPv4 أو
20,000 نطاق IPv6. أبقِ `max_entries` ضمن سعة المجموعات؛ فبعدها ترفض Google
التغيير وتوضح النتيجة ذلك.

### Azure WAF {#azure-waf}

قواعد مخصصة بشرط `IPMatch` في سياسة WAF لـ **Front Door** أو
**Application Gateway**. يمتلك المزود القواعد المسماة `{prefix}1`،
`{prefix}2`، ... (`ShieldonBans1`، ... افتراضيًا) بالأولويات من
`azure_first_priority` صعودًا (90 إلى 99 افتراضيًا)، ويترك كل قاعدة وإعداد
آخر في السياسة كما قرأه. تستوعب القاعدة الواحدة 600 نطاق بحد أقصى، لذا
تُقسَّم عمليات الحظر على عدد القواعد اللازم، حتى `azure_max_rules` (10
افتراضيًا).

1. أنشئ (أو اختر) سياسة WAF المرتبطة بنقطة نهاية Front Door أو
   Application Gateway. أبقِ الأولويات من `azure_first_priority` إلى
   `azure_first_priority + azure_max_rules - 1` شاغرة: ترفض المزامنة
   العمل ما دامت قاعدة أخرى تشغل إحداها.
2. سجّل تطبيقًا في Entra ID، وأنشئ سر عميل (client secret) له، وامنح كيان
   الخدمة (service principal) الخاص به، على السياسة فقط، دورًا مخصصًا
   يتضمن:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     و`/write`؛
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     و`/write`.
3. اضبط `azure_tenant_id`، و`azure_client_id`، و`azure_client_secret`،
   و`azure_subscription_id`، و`azure_resource_group`، و`azure_policy_name`،
   و`azure_policy_type` (`front_door`، الافتراضي، أو
   `application_gateway`)، واختياريًا `azure_rule_prefix`،
   و`azure_first_priority`، و`azure_max_rules`، و`azure_values_per_rule`،
   و`azure_match_variable`، و`azure_ipv6` (أدناه).

العنوان الذي تقارنه القاعدة:

- يمتلك Front Door كلًا من `SocketAddr`، وهو العنوان الذي اتصل بـ Front
  Door، و`RemoteAddr`، وهو عنوان العميل الأصلي، المأخوذ عادةً من
  `X-Forwarded-For` الذي يستطيع العميل كتابته. يستخدم المزود `SocketAddr`
  افتراضيًا، وهو عنوان لا يستطيع العميل المحظور تغييره. يجب أن يتوافق
  `azure_match_variable` مع الترويسة التي يقرأ منها Shieldon عنوان IP
  العميل: مع `SocketAddr`، اقرأ `X-Azure-SocketIP` (وهو ما يقرؤه
  `VisitorFactory.for_edge(TrustedEdge.AZURE)`)، وليس `X-Azure-ClientIP`
  أبدًا، وإلا فسيحظر Shieldon عنوانًا كتبه العميل بينما تقارن قاعدة الحافة
  عنوانًا آخر. لا تضبط `RemoteAddr` إلا عندما يقف وكيل موثوق أمام Front
  Door ويقرأ Shieldon العنوان الذي يمرره.
- تقارن قواعد Application Gateway القيمة `RemoteAddr`، وهي عنوان الاتصال،
  ولا يقبل `IPMatch` الخاص بها سوى IPv4؛ وتُستبعد عمليات حظر IPv6 بصفتها
  غير مدعومة.
- لا تذكر مراجع Front Door ما إذا كان `IPMatch` يقبل IPv6، لذا تُستبعد
  عمليات حظر IPv6 هناك أيضًا ما لم يُضبط `azure_ipv6`؛ جرّبه على سياستك
  قبل ضبطه، لأن رفض الكتابة يوقف عمليات حظر IPv4 أيضًا.

الحدود: 100 قاعدة مخصصة لكل سياسة في كليهما، مشتركة مع قواعدك الخاصة؛
و600 نطاق IP لكل قاعدة مخصصة (Front Door) و540 لكل شرط مطابقة في
Application Gateway (و600 مع CRS 3.2 أو DRS). القيمة الافتراضية لـ
`azure_values_per_rule` هي 600 في Front Door و540 في Application Gateway
(بحد أقصى 600)، وتمتد أولويات Application Gateway من 1 إلى 100. يرفض
المزود كتابة أكثر من `azure_max_rules` x `azure_values_per_rule` إدخال
(6,000 أو 5,400 افتراضيًا)؛ أبقِ `max_entries` ضمن هذا الحد.

## عنوان IP الحقيقي للعميل خلف الحافة {#the-real-client-ip-behind-an-edge}

خلف الحافة، يأتي الاتصال من الحافة نفسها: لذا سيقع كل حظر على عنوان الحافة.
ابنِ الزوار باستخدام `VisitorFactory.for_edge()` ومرّره إلى البرمجية
الوسيطة. عندها يقرأ Shieldon عنوان العميل من ترويسة الحافة، فقط عندما يأتي
الاتصال من النطاقات المنشورة للحافة (أو من `proxies` التي تدرجها، مثل موازن
التحميل الخاص بك بين الحافة والخادم)، مع تتبع `X-Forwarded-For` من اليمين.
حافة واحدة في كل مرة: إذ ترسل كل حافة ترويسات مختلفة.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| الحافة | الترويسة | النطاقات الموثوقة |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | نطاقات IP الخاصة بـ Cloudflare |
| `TrustedEdge.AWS` | `X-Forwarded-For` | خوادم CloudFront المواجهة للأصل (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`، مطروحًا منه عنوان موازن التحميل نفسه | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | وسم الخدمة `AzureFrontDoor.Backend` |

- يُلحق موازن تحميل Google القيمة `client, load-balancer` بترويسة
  `X-Forwarded-For`، لذا يتخطى المصنع (factory) إدخالًا واحدًا بعد كل
  قفزة من نطاقات Google، وعندئذٍ فقط.
- `X-Azure-SocketIP` هو العنوان الذي تقارنه قواعد `SocketAddr` في Front
  Door؛ ولا تُقرأ أبدًا ترويسة `X-Azure-ClientIP` القابلة للكتابة من
  العميل.
- لا يمتلك موازن تحميل التطبيقات في AWS (Application Load Balancer)
  نطاقات منشورة: أضف شبكاته الفرعية إلى `proxies`. وخلف CloudFront وALB
  معًا، يثق المصنع بكليهما.
- تُشحن النطاقات مع Shieldon، مرفقةً بتاريخ نشرها، ولا تُجلب أبدًا أثناء
  الطلب. لاستخدام نطاقات أحدث، اجلب قائمة Cloudflare أو AWS
  (`EdgeRanges.SOURCES`) من مهمة أسبوعية، وحلّلها باستخدام
  `EdgeRanges.parse(edge, body)` واحفظها باستخدام
  `EdgeRanges.write(edge, ranges, updated, source, directory)`؛ أما ملف
  وسوم خدمة Azure فيتغير كل أسبوع ويُنزَّل يدويًا
  (`EdgeRanges.AZURE_DOWNLOAD`). يفضّل `EdgeRanges.load(edge, directory)`
  ذلك الملف على البيانات المشحونة. وتوثّق Google نطاقاتها نثريًا فقط، لذا
  تتغير مع إصدارات Shieldon.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

تغطي ترويسة الحافة `Visitor` الخاص بـ Shieldon فقط: اضبط معالجة الوكلاء
في إطار العمل لديك أيضًا (`ProxyFix` في Werkzeug، و
`SECURE_PROXY_SSL_HEADER` في Django، و`--forwarded-allow-ips` في Uvicorn)
لبقية التطبيق. ومع وجود موازن تحميل بين الحافة وتطبيقك، راجع
[التشغيل على عدة خوادم](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge).

## انظر أيضًا {#see-also}

- [fail2ban](fail2ban.md): الحجب على خادم واحد يُوصَل إليه مباشرة، دون
  حافة.
- [الحظر والسماح والتنظيف](actions.md): عمليات الحظر التي تُدفع.
