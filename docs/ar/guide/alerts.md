# التنبيهات

[جميع الوثائق](README.md)

يُعلمك Shieldon عندما يحظر عنوانًا: عبر Slack، أو Discord، أو Telegram، من خلال عميل HTTP في المكتبة القياسية، دون الحاجة لأي حزمة إضافية. تغطي هذه الصفحة إعداد القنوات، واختبارها، واختيار الأحداث، والحماية من الإغراق، وإرسال التنبيهات بعد الاستجابة، وقنوات خاصة بك.

## إعداد القنوات {#setting-up-the-channels}

احتفظ بروابط webhook ورمز البوت في إعداداتك أو في متغيرات البيئة، وابنِ القنوات منها. يستبعد `AlertChannels.from_settings()` أي قناة تكون إعداداتها فارغة أو مفقودة:

```python
import os

from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.urllib_webhook_poster import UrllibWebhookPoster
from shieldon.http_client.urllib_client import UrllibClient

# A short timeout: the request that caused the ban waits for the channels.
poster = UrllibWebhookPoster(UrllibClient(timeout=3))

channels = AlertChannels.from_settings(
    poster,
    {
        "slack_webhook_url": os.environ.get("SHIELDON_SLACK_WEBHOOK_URL"),
        "discord_webhook_url": os.environ.get("SHIELDON_DISCORD_WEBHOOK_URL"),
        "telegram_bot_token": os.environ.get("SHIELDON_TELEGRAM_BOT_TOKEN"),
        "telegram_chat_id": os.environ.get("SHIELDON_TELEGRAM_CHAT_ID"),
    },
)
print(channels.names())  # the channels built
```

ثم اربط التنبيهات بأحداث جدار الحماية:

```python
from shieldon.actions.ban_ip import BanIp
from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.enums.alert_kind import AlertKind
from shieldon.events.visitor_blocked import VisitorBlocked

alerts = SendBanAlerts.throttled(
    channels,
    # One alert per kind every 10 minutes, then "N more bans during this period".
    AlertThrottle(counters, clock, window=600),
    AlertComposer(site="example.com", timezone="Asia/Taipei"),
    kinds=[AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN, AlertKind.MANUAL_BAN],
)


def log_blocked(event: VisitorBlocked) -> None:
    print("Shieldon blocked", event.visitor.ip)


events = EventDispatcher(alerts.listeners(), {VisitorBlocked: [log_blocked]})

firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
ban = BanIp(rules, clock, events)  # manual bans alert too
```

للتحقق من القنوات، أرسل رسالة تجريبية. يعيد `channels.send()` سبب فشل كل قناة، أو `None` عند نجاح التسليم، موضحًا رد الخدمة أو الإعداد غير الصحيح الصيغة:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## الأحداث {#events}

يسرد `kinds` الأحداث التي ترسل تنبيهًا. ويقبل عناصر `AlertKind` أو قيمها:

| النوع | متى يقع |
|---|---|
| `ban_escalated` | تحوّل حظر مؤقت إلى حظر دائم ([التصعيد](how-it-works.md#bans)). |
| `temporary_ban` | حُظر زائر متحدى لفترة مؤقتة؛ متكرر في المواقع النشطة. |
| `manual_ban` | حظر `BanIp` عنوانًا. |
| `honeypot_ban` | طلب عميل [رابط طعم](honeypot.md) وحُظر. |
| `probe_ban` | واصل عميل البحث عن [المسارات التي تجربها الماسحات](scanner-probes.md) وحُظر؛ متكرر في أي موقع عام. |
| `stage_ban` | رفضت [مرحلة خاصة بك](extending.md#asking-for-a-ban) زائرًا وطلبت حظره. |

القيمة الافتراضية هي `ban_escalated` وحده. يحمل إعداد وقت التشغيل `notifications.events` القائمة نفسها، إن أردت السماح لمسؤول بتغييرها.

## كيفية إرسال التنبيهات {#how-alerts-are-sent}

- **أثناء الطلب.** يعمل `SendBanAlerts` داخل الطلب الذي تسبب في الحظر، ولا يطلق استثناءً فيه أبدًا: القناة التي تفشل لا توقف القنوات الأخرى، ويذهب الفشل إلى الدالة القابلة للاستدعاء `report`، بالصيغة `(exception, channel) -> None` (السجل `shieldon.alerts` افتراضيًا). سجّل `AlertLog.describe(exception)`، الذي لا يقتبس أي رابط أو رمز أبدًا، بدلًا من الاستثناء نفسه. ولا تُعاد أي محاولة.
- **الحماية من الإغراق.** مع `AlertThrottle`، يخرج تنبيه واحد من كل نوع في كل نافذة زمنية، مدتها 10 دقائق افتراضيًا. تُعدّ حالات الحظر اللاحقة له، وبمجرد انتهاء النافذة يقول ملخص واحد عددها ("example.com: 37 more temporary bans during this period"). يخرج الملخص مع أول تنبيه في نافذة لاحقة؛ ولإرساله حتى عندما لا يليه أي حظر، استدعِ `alerts.flush()` من مهمة مجدولة مرة واحدة على الأقل في كل نافذة، مع بناء `alerts` بالطريقة نفسها (المخزن نفسه، و`window` و`scope` و`kinds` نفسها). تتبع النوافذ الساعة الزمنية (10:00، 10:10، ...) لا وقت أول حظر. يُحفظ العدّاد في مخزن العدادات، لذا يتشارك كل عامل وخادم يشاركه هذا الحد.
- **الانتظار.** مع التقييد، يرسل الحظر رسالتين على الأكثر لكل قناة، لذا ينتظر الطلب الذي تسبب فيه في أسوأ الأحوال نحو 2 x عدد القنوات x مهلة العميل. أبقِ المهلة قصيرة، أو أرسل التنبيهات بعد الاستجابة (أدناه).
- **الأسرار.** لا تظهر روابط webhook ورمز البوت أبدًا فيما تطلقه المرسِلات أو تبلّغ عنه، ولا في `repr()` الخاص بها، كما يرفض pickling تسلسلها: إذ تحتفظ بها المرسِلات في `shieldon.alerts.secret.Secret`.
- **فحص الإعدادات عند بدء التشغيل.** يطلق مُنشئ المرسِل `InvalidAlertSetting` (وهو `ValueError` يحدد `key` فيه اسم الإعداد) عندما يكون الرابط أو الرمز أو معرّف المحادثة غير صحيح الصيغة. يلتقط `AlertChannels.from_settings()` ذلك: فتُستبعد القناة، ويذهب الخطأ إلى الدالة `report` الخاصة به، وتواصل القنوات الأخرى عملها. أما `AlertComposer` و`AlertThrottle` و`SendBanAlerts` فتطلقه عمدًا لأي قيمة خارج الحدود، حتى لا يُستبدل خطأ مطبعي بصمت أبدًا: ابنِها مرة واحدة، عند بدء التشغيل.
- **الصياغة.** يكتب `AlertComposer` الرسائل بالإنجليزية، مع اسم موقعك ومنطقته الزمنية؛ مرّر `messages=` لصياغتها بلغة أخرى (يسرد `AlertComposer.MESSAGES` كل المفاتيح)، و`plural=` للغة فيها أكثر من صيغتي جمع. وهي نص عادي في كل مكان.

## إرسال التنبيهات بعد الاستجابة {#sending-alerts-after-the-response}

لكي لا ينتظر الزائر القنوات إطلاقًا، احتفظ بأحداث الحظر عبر `DeferredAlerts` وأرسل تنبيهاتها بمجرد خروج الاستجابة:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

يرسل `send()` تنبيهات كل الأحداث المحتجزة حتى الآن، من أي خيط، مرة واحدة. ويبقى العامل الذي يستدعيه مشغولًا حتى يتم إرسالها.

## Telegram {#telegram}

أنشئ بوتًا عبر @BotFather، وأضفه إلى المجموعة أو القناة (أو ابدأ محادثة معه)، واستخدم المعرّف الرقمي للمحادثة (`-100...` للمجموعات والقنوات) أو `@name` للقناة العامة. يشير `telegram_api_base` إلى خادم Bot API الخاص بك. لا يستطيع Telegram منع الرسالة من الإشارة، لذا فإن وجود `@username` في اسم موقعك يُشعر ذلك العضو؛ بينما لا يشير Discord لأحد.

## قنوات أخرى {#other-channels}

القناة هي أي كائن يملك `send(alert)` (العقد `AlertSender`)؛ ابنِ القنوات بنفسك لإضافة واحدة:

```python
from shieldon.alerts.alert import Alert
from shieldon.alerts.slack_webhook_sender import SlackWebhookSender


class LogSender:
    """Writes each alert to the application's log."""

    def send(self, alert: Alert) -> None:
        print(alert.subject, alert.intro, dict(alert.details))


channels = AlertChannels(
    {
        "log": LogSender(),
        "slack": SlackWebhookSender(poster, "https://hooks.slack.com/services/T000/B000/XXXX"),
    }
)
```

لأي شيء آخر، يطلق كل حظر حدثًا يمكنك الاستماع إليه؛ راجع [الأحداث](actions.md#events) ومثال [fail2ban](fail2ban.md).

## انظر أيضًا {#see-also}

- [الحظر والسماح والتنظيف](actions.md#events): الأحداث.
- [التشغيل على عدة خوادم](several-servers.md): مخزن العدادات المشترك الذي يعدّ فيه التقييد.
