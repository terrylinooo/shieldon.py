# Uyarılar

[Tüm dokümantasyon](README.md)

Shieldon bir adresi yasakladığında size Slack, Discord veya Telegram
üzerinden, standart kütüphanenin HTTP istemcisiyle ve ek bir paket
gerektirmeden haber verir. Bu sayfada kanalların ayarlanması ve test
edilmesi, olayların seçilmesi, aşırı uyarı koruması, uyarıların yanıttan
sonra gönderilmesi ve kendi kanallarınız ele alınmaktadır.

## Kanalları ayarlama {#setting-up-the-channels}

Webhook URL'lerini ve bot belirtecini yapılandırmanızda veya ortam
değişkenlerinde tutun ve kanalları bunlardan oluşturun.
`AlertChannels.from_settings()`, ayarları boş veya eksik olan bir kanalı
dışarıda bırakır:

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

Ardından uyarıları güvenlik duvarının olaylarına bağlayın:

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

Kanalları kontrol etmek için bir test iletisi gönderin. `channels.send()`
her kanal için başarısızlığı ya da teslim edildiyse `None` döndürür;
başarısızlık, servisin ne yanıt verdiğini veya hangi ayarın hatalı
biçimlendirildiğini belirtir:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## Olaylar {#events}

`kinds`, uyarı gönderecek olayları listeler. `AlertKind` üyelerini veya
bunların değerlerini kabul eder:

| Tür | Ne zaman |
|---|---|
| `ban_escalated` | Geçici bir yasaklama kalıcı hâle geldiğinde ([kademeli yükseltme](how-it-works.md#bans)). |
| `temporary_ban` | Doğrulamaya tabi tutulan bir ziyaretçi bir süreliğine yasaklandığında; yoğun bir sitede sık gerçekleşir. |
| `manual_ban` | `BanIp` bir adresi yasakladığında. |
| `honeypot_ban` | Bir istemci bir [tuzak URL'si](honeypot.md) talep edip yasaklandığında. |
| `probe_ban` | Bir istemci [tarayıcıların denediği yolları](scanner-probes.md) yoklamaya devam edip yasaklandığında; herkese açık her sitede sık gerçekleşir. |
| `stage_ban` | [Kendi yazdığınız bir aşama](extending.md#asking-for-a-ban) bir ziyaretçiyi reddedip yasaklama istediğinde. |

Varsayılan değer yalnızca `ban_escalated` olayıdır. Bir yöneticinin bunu
değiştirmesine izin vermek isterseniz, `notifications.events` çalışma
zamanı ayarı aynı listeyi tutar.

## Uyarılar nasıl gönderilir? {#how-alerts-are-sent}

- **İstek sırasında.** `SendBanAlerts`, yasaklamaya neden olan istek içinde
  çalışır ve hiçbir zaman o isteğe hata fırlatmaz: başarısız olan bir kanal
  diğerlerini durdurmaz ve hata `report` çağrılabilirine,
  `(exception, channel) -> None` (varsayılan olarak `shieldon.alerts`
  günlükçüsü) gider. İstisnanın kendisi yerine, hiçbir zaman bir URL veya
  belirteç alıntılamayan `AlertLog.describe(exception)` çıktısını günlüğe
  kaydedin. Hiçbir şey yeniden denenmez.
- **Aşırı uyarı koruması.** Bir `AlertThrottle` ile pencere başına (varsayılan
  olarak 10 dakika) her türden bir uyarı gönderilir. Bundan sonraki
  yasaklamalar sayılır ve pencere bittiğinde kaç tane olduğunu belirten tek bir
  özet gönderilir ("example.com: 37 more temporary bans during this
  period"). Özet, sonraki bir pencerenin ilk uyarısıyla birlikte gider;
  ardından hiç yasaklama gelmese bile gönderilmesi için, aynı şekilde
  oluşturulmuş `alerts` ile (aynı depo, `window`, `scope` ve `kinds`)
  zamanlanmış bir işten pencere başına en az bir kez `alerts.flush()`
  çağırın. Pencereler ilk yasaklamayı değil saati izler (10:00, 10:10, ...).
  Sayım sayaç deposunda tutulur; bu nedenle onu paylaşan her işçi süreç ve
  sunucu sınırı da paylaşır.
- **Bekleme.** Kısıtlama ile bir yasaklama kanal başına en fazla iki ileti
  gönderir; dolayısıyla yasaklamaya neden olan istek en kötü durumda yaklaşık
  2 x kanal sayısı x istemcinin zaman aşımı kadar bekler. Zaman aşımını
  kısa tutun veya uyarıları yanıttan sonra gönderin (aşağıda).
- **Gizli bilgiler.** Webhook URL'leri ve bot belirteci, gönderenlerin
  fırlattığı veya bildirdiği hiçbir şeyde ve onların `repr()` çıktısında
  görünmez; pickle ile serileştirme de bunları reddeder: gönderenler bunları
  bir `shieldon.alerts.secret.Secret` içinde tutar.
- **Başlangıçta kontrol edilen ayarlar.** Bir gönderenin kurucusu, URL'si,
  belirteci veya sohbet kimliği hatalı biçimlendirilmişse
  `InvalidAlertSetting` (`key` niteliği ayarı belirten bir `ValueError`)
  fırlatır. `AlertChannels.from_settings()` bunu yakalar: kanal dışarıda
  bırakılır, hata `report` çağrılabilirine gider ve diğer kanallar
  çalışmaya devam eder. `AlertComposer`, `AlertThrottle` ve `SendBanAlerts`
  sınırların dışındaki bir değer için bunu bilerek fırlatır; böylece bir
  yazım hatası hiçbir zaman sessizce başka bir değerle değiştirilmez: bunları
  başlangıçta bir kez oluşturun.
- **İfade dili.** `AlertComposer` iletileri sitenizin adı ve saat dilimiyle
  İngilizce yazar; başka bir dilde yazmak için `messages=` verin
  (`AlertComposer.MESSAGES` tüm anahtarları listeler); ikiden fazla çoğul
  biçimi olan bir dil için de `plural=` verin. İletiler her yerde düz
  metindir.

## Uyarıları yanıttan sonra gönderme {#sending-alerts-after-the-response}

Ziyaretçinin kanalları hiç beklememesi için yasaklama olaylarını
`DeferredAlerts` ile bekletin ve uyarılarını yanıt gönderildikten sonra
yollayın:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()`, o ana kadar bekletilen tüm olayların uyarılarını herhangi bir iş
parçacığından, bir kez gönderir. Onu çağıran işçi süreç, uyarılar
gönderilene kadar meşgul kalır.

## Telegram {#telegram}

@BotFather ile bir bot oluşturun, grubunuza veya kanalınıza ekleyin (ya da
botla bir sohbet başlatın) ve sohbetin sayısal kimliğini (gruplar ve
kanallar için `-100...`) veya herkese açık bir kanalın `@name` adını
kullanın. `telegram_api_base` kendi Bot API sunucunuza işaret eder.
Telegram bir iletinin bildirim göndermesini engelleyemez; bu nedenle
sitenizin adındaki bir `@username` ifadesi o üyeye bildirim gönderir;
Discord kimseyi etiketlemez.

## Diğer kanallar {#other-channels}

Kanal, `send(alert)` yöntemine sahip herhangi bir nesnedir (`AlertSender`
sözleşmesi); bir kanal eklemek için kanalları kendiniz oluşturun:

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

Başka her şey için, her yasaklama dinleyebileceğiniz bir olay yayınlar;
[Olaylar](actions.md#events) bölümüne ve [fail2ban](fail2ban.md) örneğine
bakın.

## Ayrıca bakınız {#see-also}

- [Yasaklamalar, izinler ve temizlik](actions.md#events): olaylar.
- [Birden fazla sunucuda çalıştırma](several-servers.md): kısıtlamanın
  sayım yaptığı paylaşılan sayaç deposu.
