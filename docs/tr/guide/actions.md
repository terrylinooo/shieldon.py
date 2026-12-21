# Yasaklamalar, izinler ve temizlik

[Tüm dokümantasyon](README.md)

Bir yöneticinin yaptığı işler (bir adresi yasaklamak, bir yasaklamayı kaldırmak,
bir adrese izin vermek, süresi dolanları ayıklamak) birer *eylemdir*
(action): depolarıyla birlikte bir kez oluşturduğunuz ve isteğin
değerleriyle çağırdığınız küçük bir sınıf. Eylemler her değişiklik için bir
olay yayınlar; böylece [uyarılar](alerts.md), günlükler ve
[uç senkronizasyonu](edge-firewalls.md) da bunu izler. Bu sayfa yasaklamaları
ve izinleri, saklanan kuralların ve günlüklerin okunmasını ve temizliği ele
alır. PHP paketi aynı işlevleri yönetim paneli, Artisan komutları ve REST
API'si üzerinden sunar; burada bunları kendi yönetim görünümlerinizden,
betiklerinizden veya bir kabuktan çağırırsınız.

## Yasaklamalar ve izinler {#bans-and-allows}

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

- Bir yasaklama, adresin sahip olduğu herhangi bir kuralın (izin dahil) yerini
  alır; bunun tersi de geçerlidir. `UnbanIp` bir izne, `RevokeAllow` ise bir
  yasaklamaya dokunmaz.
- Her biri, geçerli olmayan bir adres veya bir saniye ile yüz yıl
  aralığının dışındaki bir süre için `ValueError` fırlatır (kalıcı olması
  için süreyi vermeyin).
- Elle konulan bir yasaklama doğrulamaya değil, reddetmeye yol açar: bir
  CAPTCHA onu kaldıramaz. Bitiş süresi olsun ya da olmasın,
  [uç güvenlik duvarlarına](edge-firewalls.md) gönderilir.
- `UnbanIp` sonrasında filtreler, saydıkları nedeniyle adresi hâlâ
  doğrulamaya tabi tutabilir; `ResetCounters` bu sayaçları sıfırlar.
- `KeepOffEdge(update)(["198.51.100.7"])` adresleri `edge.never_block`
  listesine ekler; böylece bir sonraki uç senkronizasyonu, güvenlik duvarı
  onları yasaklamaya devam ederken bu adresleri tüm sağlayıcılardan
  kaldırır.
- `ArrangePipeline` aşamaların yeni bir sırasını saklar; bkz.
  [Kural bileşenleri](rule-components.md#changing-the-order-at-run-time).

## Saklanan kurallar {#the-stored-rules}

Kural deposu, kendi yönetim sayfanız için sakladıklarını listeler:

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## Engellenen isteklerin günlüğe kaydedilmesi {#logging-blocked-requests}

Shieldon kendiliğinden hiçbir günlük yazmaz: `Firewall`, engellenen her
istek için `VisitorBlocked` olayını yayınlar ve bunun nereye gideceğine siz
karar verirsiniz. PHP paketinin tuttuğu günlükleri aynı tabloda tutmak için
bir `SqlLogRepository` deposuna bir `LogEntry` ekleyin:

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

Dinleyici istek sırasında çalışır. Bir saldırı sırasında bu, engellenen her
istek için bir yazma işlemi demektir; bunu istek yolunun dışında tutmak
için olayı bunun yerine kendi kuyruğunuza veya iş parçacığınıza devredin.

## Temizlik {#the-clean-up}

Bunu tek bir sunucuda zamanlayın, asla istek yolunda çalıştırmayın:

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` her günlük kaydını korur; aksi hâlde değer 1 ile 36.500
arasındadır. `ExpiredPruned` olayını yayınlar. Birden fazla sunucuda bunu
yalnızca birinde çalıştırın veya çevresinde kendi kilidinizi tutun; bkz.
[Birden fazla sunucuda çalıştırma](several-servers.md).

## Olaylar {#events}

Her eylem, olayını kendisine verdiğiniz dağıtıcı (dispatcher) üzerinden
yayınlar:

| Olay | Ne zaman |
|---|---|
| `VisitorBlocked` | Güvenlik duvarı bir isteği engelledi (izin dışındaki herhangi bir karar). |
| `IpBanned` | Bir adres yasaklandı: `BanIp` ile (`manual` true olur), geçici bir yasakla veya bir aşamanın istediği bir yasakla. |
| `BanEscalated` | Geçici bir yasaklama kalıcı hâle geldi ([kademeli yükseltme](how-it-works.md#bans)). |
| `IpUnbanned`, `IpAllowed`, `AllowRevoked` | `UnbanIp`, `AllowIp`, `RevokeAllow`. |
| `CaptchaPassed` | Bir ziyaretçi CAPTCHA'yı çözdü (`ban_lifted`, bir yasaklamanın kaldırılıp kaldırılmadığını belirtir). |
| `CountersReset` | `ResetCounters`. |
| `ExpiredPruned` | `PruneExpired`. |
| `SettingsUpdated` | `UpdateSettings` ayarları sakladı veya unuttu. |
| `EdgeSynced` | `SyncEdge` çalıştı. |

`shieldon.dispatch.event_dispatcher.EventDispatcher`, olay sınıflarını
dinleyicilere eşleyen tablolar alır ve dinleyicileri sırayla çalıştırır.
Bunun yerine `dispatch(event)` yöntemine sahip herhangi bir nesne de iş
görür; örneğin framework'ünüzün sinyallerine bağlanan bir adaptör.

## Ayrıca bakınız {#see-also}

- [Uyarılar](alerts.md): yasaklama uyarılarını gönderen dinleyiciler.
- [fail2ban](fail2ban.md): kalıcı yasaklamaları bir günlüğe yazan bir
  dinleyici.
- [Depolama](storage.md).
