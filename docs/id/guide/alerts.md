# Peringatan

[Semua dokumentasi](README.md)

Shieldon memberi tahu Anda ketika memblokir suatu alamat: melalui Slack,
Discord, atau Telegram, menggunakan klien HTTP dari pustaka standar, tanpa
paket tambahan. Halaman ini membahas cara mengatur saluran, mengujinya,
memilih event, perlindungan terhadap banjir pesan, mengirim peringatan setelah
respons, serta saluran milik Anda sendiri.

## Mengatur saluran {#setting-up-the-channels}

Simpan URL webhook dan token bot di konfigurasi atau environment Anda, lalu
bangun saluran dari nilai-nilai tersebut. `AlertChannels.from_settings()`
melewatkan saluran yang pengaturannya kosong atau tidak ada:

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

Kemudian hubungkan peringatan ke event milik firewall:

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

Untuk memeriksa saluran, kirim pesan uji coba. `channels.send()` mengembalikan
kegagalan setiap saluran, atau `None` jika pesan berhasil terkirim, yang
menyebutkan apa jawaban layanan tersebut atau pengaturan mana yang formatnya
keliru:

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## Event {#events}

`kinds` mencantumkan event yang memicu pengiriman peringatan. Parameter ini
menerima anggota `AlertKind` atau nilainya:

| Jenis | Kapan |
|---|---|
| `ban_escalated` | Pemblokiran sementara berubah menjadi permanen ([eskalasi](how-it-works.md#bans)). |
| `temporary_ban` | Pengunjung yang ditantang diblokir sementara; sering terjadi pada situs yang ramai. |
| `manual_ban` | `BanIp` memblokir suatu alamat. |
| `honeypot_ban` | Klien meminta [URL umpan](honeypot.md) lalu diblokir. |
| `probe_ban` | Klien terus mencoba [jalur yang dicoba pemindai](scanner-probes.md) lalu diblokir; sering terjadi di situs publik mana pun. |
| `stage_ban` | [Tahap milik Anda sendiri](extending.md#asking-for-a-ban) menolak pengunjung dan meminta pemblokiran. |

Nilai bawaannya hanya `ban_escalated`. Pengaturan run-time
`notifications.events` menyimpan daftar yang sama, jika Anda ingin membiarkan
administrator mengubahnya.

## Cara peringatan dikirim {#how-alerts-are-sent}

- **Selama permintaan.** `SendBanAlerts` berjalan di dalam permintaan yang
  menyebabkan pemblokiran, dan tidak pernah memunculkan exception ke
  permintaan tersebut: saluran yang gagal tidak menghentikan saluran lainnya,
  dan kegagalannya diteruskan ke callable `report`,
  `(exception, channel) -> None` (secara bawaan logger `shieldon.alerts`).
  Catat `AlertLog.describe(exception)`, yang tidak pernah mengutip URL atau
  token, alih-alih exception itu sendiri. Tidak ada yang dicoba ulang.
- **Perlindungan banjir pesan.** Dengan `AlertThrottle`, satu peringatan per
  jenis dikirim untuk setiap jendela waktu, bawaannya 10 menit. Pemblokiran
  setelahnya dihitung, dan setelah jendela berakhir, satu ringkasan
  menyebutkan jumlahnya ("example.com: 37 more temporary bans during this
  period"). Ringkasan dikirim bersama peringatan pertama pada jendela
  berikutnya; untuk mengirimnya meskipun tidak ada pemblokiran yang menyusul,
  panggil `alerts.flush()` dari job terjadwal setidaknya sekali per jendela,
  dengan `alerts` yang dibangun dengan cara yang sama (store, `window`,
  `scope`, dan `kinds` yang sama). Jendela mengikuti jam (10:00, 10:10, ...),
  bukan waktu pemblokiran pertama. Hitungan tersimpan di penyimpanan
  penghitung, sehingga setiap worker dan server yang berbagi penyimpanan
  tersebut juga berbagi batas ini.
- **Menunggu.** Dengan pembatas tersebut, satu pemblokiran mengirim paling
  banyak dua pesan per saluran, sehingga permintaan yang menyebabkannya
  menunggu paling lama sekitar 2 x jumlah saluran x timeout klien. Jaga
  timeout tetap singkat, atau kirim peringatan setelah respons (di bawah).
- **Rahasia.** URL webhook dan token bot tidak pernah muncul dalam apa yang
  dimunculkan atau dilaporkan oleh pengirim, juga tidak dalam `repr()`-nya, dan
  pickling menolaknya: pengirim menyimpannya di dalam
  `shieldon.alerts.secret.Secret`.
- **Pengaturan diperiksa saat start-up.** Konstruktor pengirim memunculkan
  `InvalidAlertSetting` (sebuah `ValueError` yang `key`-nya menyebutkan
  pengaturan terkait) jika URL, token, atau chat id-nya tidak valid.
  `AlertChannels.from_settings()` menangkapnya: saluran tersebut dilewatkan,
  galatnya diteruskan ke callable `report`, dan saluran lainnya tetap
  berjalan. `AlertComposer`, `AlertThrottle`, dan `SendBanAlerts` sengaja
  memunculkannya untuk nilai di luar batas, agar salah ketik tidak pernah
  diganti diam-diam: bangun objek-objek ini sekali saja, saat start-up.
- **Bahasa pesan.** `AlertComposer` menulis pesan dalam bahasa Inggris,
  dengan nama dan zona waktu situs Anda; berikan `messages=` untuk menuliskannya
  dalam bahasa lain (`AlertComposer.MESSAGES` mencantumkan setiap kunci), dan
  `plural=` untuk bahasa yang memiliki lebih dari dua bentuk jamak. Semua
  pesan berupa teks biasa di semua saluran.

## Mengirim peringatan setelah respons {#sending-alerts-after-the-response}

Agar pengunjung sama sekali tidak perlu menunggu saluran, tahan event
pemblokiran dengan `DeferredAlerts` dan kirim peringatannya setelah respons
keluar:

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` mengirim peringatan untuk setiap event yang ditahan sejauh ini, dari
thread mana pun, satu kali. Worker yang memanggilnya tetap sibuk sampai semua
peringatan terkirim.

## Telegram {#telegram}

Buat bot dengan @BotFather, tambahkan ke grup atau saluran (atau mulai chat
dengannya), lalu gunakan ID numerik chat tersebut (`-100...` untuk grup dan
saluran) atau `@name` saluran publik. `telegram_api_base` mengarah ke server
Bot API Anda sendiri. Telegram tidak dapat mencegah pesan memicu ping,
sehingga `@username` di dalam nama situs Anda akan memberi notifikasi ke
anggota tersebut; Discord tidak memicu ping kepada siapa pun.

## Saluran lainnya {#other-channels}

Saluran adalah objek apa pun yang memiliki `send(alert)` (kontrak
`AlertSender`); bangun saluran sendiri untuk menambahkannya:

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

Untuk kebutuhan lainnya, setiap pemblokiran mengirim event yang bisa Anda
dengarkan; lihat [Event](actions.md#events) dan contoh
[fail2ban](fail2ban.md).

## Lihat juga {#see-also}

- [Pemblokiran, izin, dan pembersihan](actions.md#events): event-event yang
  tersedia.
- [Berjalan di beberapa server](several-servers.md): penyimpanan penghitung
  bersama tempat pembatas melakukan penghitungan.
