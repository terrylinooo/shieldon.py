# الحجب على الخادم باستخدام fail2ban

[جميع الوثائق](README.md)

لا يغيّر Shieldon جدار الحماية الخاص بالخادم نفسه (iptables، nftables).
توضح هذه الصفحة كيف يمكن لخادم واحد يصل إليه الزوار مباشرةً أن يُسقط
العناوين المحظورة قبل وصولها إلى Python: يكتب مستمع (listener) خاص بك كل
حظر دائم في سجل، ويقرؤه [fail2ban](https://github.com/fail2ban/fail2ban).

## متى يُستخدم {#when-to-use-it}

يتطلب تعديل جدار حماية الخادم صلاحيات root، التي يجب ألا يمتلكها تطبيق
الويب لديك أبدًا؛ وخلف شبكة توصيل محتوى (CDN) أو موازن تحميل أو وكيل
عكسي، لا يرى الخادم سوى عنوان الوكيل، لذا فإن أي حظر هناك سيحجب الوكيل،
ومعه كل زائر. خلف الحافة، استخدم [جدران الحماية الطرفية](edge-firewalls.md)
بدلًا من ذلك.

يعمل fail2ban بصلاحيات root بمفرده ويقرأ ملف سجل. اكتب سطرًا واحدًا لكل
حظر دائم في سجل خاص به. وتُستثنى عمليات الحظر المؤقتة عن قصد: لأن حل
اختبار CAPTCHA يرفعها، وهو ما لا يستطيعه اتصال مُسقَط أبدًا.

## كتابة عمليات الحظر في سجل {#write-the-bans-to-a-log}

استمع إلى `IpBanned` و`BanEscalated` باستخدام `logging` من المكتبة
القياسية، على الموزِّع (dispatcher) الذي تمرره إلى `Firewall` وإلى
الإجراءات:

```python
import logging

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.events.ban_escalated import BanEscalated
from shieldon.events.ip_banned import IpBanned

fail2ban = logging.getLogger("shieldon.fail2ban")
fail2ban.propagate = False
handler = logging.FileHandler("/var/log/myapp/fail2ban.log")
handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s: %(message)s", "%Y-%m-%d %H:%M:%S"))
fail2ban.addHandler(handler)
fail2ban.setLevel(logging.INFO)


def on_ban(event: IpBanned) -> None:
    if DesiredBlocklist.pushes(event.rule):
        fail2ban.warning("Shieldon ban %s", event.rule.ip)


def on_escalation(event: BanEscalated) -> None:
    fail2ban.warning("Shieldon ban %s", event.visitor.ip)


events = EventDispatcher({IpBanned: [on_ban], BanEscalated: [on_escalation]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
```

`DesiredBlocklist.pushes()` هو الاختبار الذي تستخدمه
[المزامنة الطرفية](edge-firewalls.md#what-is-pushed): فهو يمرر عمليات
الحظر اليدوية وعمليات الحظر التي طلبتها مرحلة ما بدون مدة انتهاء، ويستثني
عمليات الحظر المؤقتة وعمليات حظر المراحل التي تنتهي صلاحيتها تلقائيًا، مثل
مدة اليوم الواحد لـ [مصيدة Honeypot](honeypot.md) و[مسابر الفحص](scanner-probes.md).
وإلا فستستمر تلك العمليات طوال `bantime` الخاص بـ fail2ban (أسبوع واحد
أدناه) بدلًا من يوم واحد. ويصل الحظر المتصاعد عبر الحدث `BanEscalated`.
مرّر الموزِّع نفسه إلى `BanIp` كي تُكتب عمليات الحظر اليدوية أيضًا.

يكتب كل حظر سطرًا مثل
`[2026-12-12 08:30:00] WARNING: Shieldon ban 203.0.113.7`، بالتوقيت
المحلي للخادم.

## إعداد fail2ban {#configure-fail2ban}

على الخادم، `/etc/fail2ban/filter.d/shieldon.conf`:

```ini
[Definition]
failregex = ^\s*WARNING: Shieldon ban <HOST>\s*$
datepattern = ^\[%%Y-%%m-%%d %%H:%%M:%%S\]
```

و`/etc/fail2ban/jail.d/shieldon.local`:

```ini
[shieldon]
enabled     = true
filter      = shieldon
logpath     = /var/log/myapp/fail2ban.log
backend     = auto
maxretry    = 1
bantime     = 1w
port        = http,https
banaction   = nftables-multiport
ignoreip    = 127.0.0.1/8 ::1
```

- يكتب `logging` الأوقات بالمنطقة الزمنية المحلية للخادم، وهي ما يفترضه
  fail2ban؛ فإن كان تطبيقك يعمل بمنطقة زمنية أخرى، فأضف `logtimezone`.
- يقرأ `backend = auto` الملف؛ وعلى التوزيعات التي يكون فيها الإعداد
  الافتراضي `systemd`، لن يرى السجن (jail) ملف السجل بدونه.
- `maxretry = 1`: سطر واحد يعني حظرًا واحدًا. يخص `bantime` أداة fail2ban
  وحدها: فلا تُمرَّر إليه مدة الانتهاء المضبوطة في Shieldon، ورفع الحظر في
  Shieldon لا يرفعه في fail2ban. ارفعه هناك أيضًا:
  `sudo fail2ban-client set shieldon unbanip 203.0.113.7`.
- ضع عناوينك وعناوين أدوات المراقبة الخاصة بك في `ignoreip`.
- افحص المرشّح بالأمر
  `fail2ban-regex /var/log/myapp/fail2ban.log shieldon` والإعداد بالأمر
  `sudo fail2ban-client --test`.

## انظر أيضًا {#see-also}

- [جدران الحماية الطرفية](edge-firewalls.md): عمليات الحظر نفسها مدفوعةً
  إلى CDN أو إلى جدار حماية سحابي WAF.
- [الحظر والسماح والتنظيف](actions.md#events): الأحداث التي يطلقها
  Shieldon.
