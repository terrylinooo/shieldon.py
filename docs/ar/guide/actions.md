# الحظر والسماح والتنظيف

[جميع الوثائق](README.md)

ما يقوم به المسؤول (حظر عنوان، أو رفع حظر، أو السماح لعنوان، أو حذف ما انتهت صلاحيته) هو *إجراء* (action): صنف صغير تبنيه مرة واحدة مع مخازنه وتستدعيه بقيم الطلب. تُطلق الإجراءات حدثًا (event) لكل تغيير، فتتبعها [التنبيهات](alerts.md) والسجلات و[المزامنة مع الحافة](edge-firewalls.md). تغطي هذه الصفحة الحظر والسماح، وقراءة القواعد المخزّنة والسجلات، والتنظيف. تقدّم حزمة PHP الوظائف نفسها عبر لوحة التحكم وأوامر Artisan وواجهة REST API؛ أما هنا فتستدعيها من واجهات الإدارة أو السكربتات أو الصدفة (shell) الخاصة بك.

## الحظر والسماح {#bans-and-allows}

```python
from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp
from shieldon.dispatch.event_dispatcher import EventDispatcher

events = EventDispatcher()  # or the one your alerts listen to

BanIp(rules, clock, events)("203.0.113.7")  # for good
BanIp(rules, clock, events)("203.0.113.8", 86400)  # for a day
UnbanIp(rules, events)("203.0.113.8")  # the lifted ban, or None
AllowIp(rules, clock, events)("198.51.100.7")  # skips every later stage
RevokeAllow(rules, events)("198.51.100.7")  # the revoked allow, or None
ResetCounters(pipeline, events)("192.0.2.10")  # the filters start counting over
```

- يحل الحظر محل أي قاعدة كانت للعنوان، بما في ذلك قاعدة السماح، والعكس صحيح. لا يمس `UnbanIp` قاعدة السماح، ولا يمس `RevokeAllow` قاعدة الحظر.
- يطلق كل منها `ValueError` عند تمرير عنوان غير صالح، أو مدة خارج النطاق من ثانية واحدة إلى مئة عام (احذفها للحظر الدائم).
- الحظر اليدوي يُرفض فيه الطلب ولا يُتحدى: فلا يمكن لـ CAPTCHA رفعه. ويُدفع إلى [جدران الحماية على الحافة](edge-firewalls.md)، سواء كان له تاريخ انتهاء أم لا.
- بعد `UnbanIp` قد تظل المرشّحات تتحدى العنوان بسبب ما أحصته عليه؛ ويعيد `ResetCounters` تلك العدادات من الصفر.
- يضيف `KeepOffEdge(update)(["198.51.100.7"])` عناوين إلى `edge.never_block`، فتزيلها مزامنة الحافة التالية من كل مزود بينما يواصل جدار الحماية حظرها.
- يخزّن `ArrangePipeline` ترتيبًا جديدًا للمراحل؛ راجع [مكوّنات القواعد](rule-components.md#changing-the-order-at-run-time).

## القواعد المخزّنة {#the-stored-rules}

يسرد مستودع القواعد ما يحتويه، لتستخدمه في صفحة إدارة خاصة بك:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## تسجيل الطلبات المحظورة {#logging-blocked-requests}

لا يكتب Shieldon أي سجل من تلقاء نفسه: يُطلق `Firewall` الحدث `VisitorBlocked` لكل طلب محظور، وأنت من يقرر أين يذهب. للاحتفاظ بالسجلات التي تحتفظ بها حزمة PHP، في الجدول نفسه، أضف `LogEntry` إلى `SqlLogRepository`:

```python
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

logs = SqlLogRepository(db)


def log_blocked(event: VisitorBlocked) -> None:
    logs.append(LogEntry.from_verdict(event.visitor, event.verdict, event.occurred_at))


events = EventDispatcher({VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

for entry in logs.query(LogQuery(ip="203.0.113.7", limit=20)):
    print(entry.occurred_at, entry.action.value, entry.reason, entry.path)
```

يعمل المستمع (listener) أثناء الطلب. وفي أثناء الهجوم يعني ذلك عملية كتابة واحدة لكل طلب محظور؛ ولإبعاده عن مسار الطلب، سلّم الحدث بدلًا من ذلك إلى طابور (queue) أو خيط (thread) خاص بك.

## التنظيف {#the-clean-up}

جدوِله على خادم واحد، وليس على مسار الطلب أبدًا:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

تحتفظ القيمة `log_days=None` بكل إدخالات السجل؛ وإلا فالقيمة من 1 إلى 36,500. ويُطلق الحدث `ExpiredPruned`. عند وجود عدة خوادم، شغّله على خادم واحد، أو أحطه بقفل (lock) خاص بك؛ راجع [التشغيل على عدة خوادم](several-servers.md).

## الأحداث {#events}

يُطلق كل إجراء حدثه عبر الموزّع (dispatcher) الذي تمرره إليه:

| الحدث | متى |
|---|---|
| `VisitorBlocked` | حظر جدار الحماية طلبًا (أي حكم عدا السماح). |
| `IpBanned` | حُظر عنوان: عبر `BanIp` (تكون `manual` صحيحة)، أو حظر مؤقت، أو حظر طلبته إحدى المراحل. |
| `BanEscalated` | تحوّل حظر مؤقت إلى دائم ([التصعيد](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`، `AllowIp`، `RevokeAllow`. |
| `CaptchaPassed` | حلّ زائر CAPTCHA (تبيّن `ban_lifted` ما إذا رُفع حظر). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | خزّن `UpdateSettings` إعدادات أو أزالها. |
| `EdgeSynced` | جرى تشغيل `SyncEdge`. |

يأخذ `shieldon.dispatch.event_dispatcher.EventDispatcher` خرائط تربط أصناف الأحداث بالمستمعين، ويشغّلهم بالترتيب. ويمكن استخدام أي كائن يملك `dispatch(event)` بدلًا منه، مثل محوّل (adapter) إلى إشارات (signals) إطار العمل الذي تستخدمه.

## انظر أيضًا {#see-also}

- [التنبيهات](alerts.md): المستمعون الذين يرسلون تنبيهات الحظر.
- [fail2ban](fail2ban.md): مستمع يكتب حالات الحظر الدائم إلى سجل.
- [التخزين](storage.md).
