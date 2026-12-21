# Konfigurasi

[Semua dokumentasi](README.md)

Shieldon for Python dikonfigurasi di dalam kode: Anda membangun tahap-tahap
beserta opsinya dan menyerahkannya kepada `Firewall`. Sebagian opsi juga dapat
diubah saat berjalan, disimpan di basis data, dan ditumpuk di atas konfigurasi
statis Anda. Halaman ini mencantumkan opsi dan nilai bawaan setiap tahap,
pengaturan run-time dan cara menerapkannya tanpa restart, serta halaman yang
dilihat pengunjung.

## Tahap-tahap {#the-stages}

Setiap opsi adalah argumen konstruktor. Tabel berikut mencantumkan apa yang
dibutuhkan setiap tahap serta opsinya beserta nilai bawaannya:

| Tahap | Membutuhkan | Opsi (nilai bawaan) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Alamat dan rentang CIDR, IPv4 dan IPv6. |
| `RuleListRule` | repositori aturan, clock | `escalation=None`: sebuah `Escalation(attempts=10, within=5, reset_after=1800)` mengubah pemblokiran sementara yang berulang menjadi permanen. |
| `TrustedBotRule` | resolver, penyimpanan penghitung, clock | `bots=None` (`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` dan `lookups_total=100` (per menit; `None` untuk tanpa batas global), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | berkas perangkap atau set perangkap | `ban_seconds=86400` (`None` untuk selamanya), `crawlers=()`, `ban_cross_site=False`. Lihat [Honeypot](honeypot.md). |
| `ProbeRule` | katalog probe | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. Lihat [Probe pemindai](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (potongan teks biasa, tidak peka huruf besar-kecil), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (nama header yang dipetakan ke potongan teks), `require=()` (header yang wajib dikirim, seperti `Accept-Language`). |
| `RdnsRule` | resolver | `deny=()` (domain), `require_hostname=False`, `require_forward_match=False`. Tanpa opsi yang disetel, tahap ini tidak melakukan pencarian apa pun. |
| `FrequencyFilter` | penyimpanan penghitung, clock | `per_second`, `per_minute`, `per_hour`, `per_day`, masing-masing `None` (nonaktif) secara bawaan; `ipv6_prefix=64`. |
| `CookieFilter` | penyimpanan penghitung, clock | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. Lihat [Cookie JavaScript](javascript-cookie.md). |
| `RefererFilter` | penyimpanan penghitung, clock | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | penyimpanan penghitung | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | penyimpanan penghitung | `limit=1000` pengunjung online, `period=300` detik setelah permintaan terakhir mereka, `ipv6_prefix=64`. |

Dan apa yang diterima `Firewall` selain alur inspeksi:

| Argumen | Fungsinya |
|---|---|
| `events` | Event dispatcher, untuk log dan [peringatan](alerts.md). `EventDispatcher` adalah implementasi minimal. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: memblokir pengunjung yang diberi tantangan sampai mereka menyelesaikan CAPTCHA. Lihat [Pemblokiran](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: menyimpan pemblokiran yang diminta oleh honeypot, probe pemindai, dan tahap buatan Anda sendiri. Tanpa `counters`, pemblokiran terjadi pada permintaan pertama alih-alih menunggu `ban_after`. |
| `clock` | Clock untuk waktu event; `SystemClock` secara bawaan. |

Seluruh alur inspeksi, dalam urutan yang masuk akal untuk tahap-tahap Shieldon,
dengan batas bawaan paket PHP:

```python
from shieldon.dns.system_resolver import SystemResolver
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        TrustedBotRule(SystemResolver(), counters, clock),
        HoneypotRule(TrapFile("/var/lib/myapp/shieldon-honeypot.json")),
        ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
        UserAgentRule(deny=["Ahrefs", "MJ12bot", "SemrushBot", "DotBot"]),
        HeaderRule(require=["Accept"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
        CookieFilter(counters, clock),
        RefererFilter(counters, clock),
        MultiSessionFilter(counters),
        SessionLimitFilter(counters, limit=1000),
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Hilangkan tahap yang tidak Anda inginkan: tahap yang tidak ada di daftar tidak
memakan biaya apa pun. Setiap konstruktor memeriksa opsinya dan memunculkan
`ValueError` (atau `TypeError`) untuk opsi yang tidak sesuai, sehingga salah
ketik akan menghentikan proses saat start-up alih-alih diam-diam melemahkan firewall.

## Pengaturan run-time {#run-time-settings}

`SettingsSchema.defaults()` mencantumkan pengaturan yang boleh berubah saat
berjalan, beserta nilai yang diterima masing-masing. Kuncinya mengikuti
konfigurasi paket PHP:

| Kunci | Isinya |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | Daftar milik aturan IP. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | Opsi aturan-aturan lainnya. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | Batas dan jendela waktu filter. |
| `bans.temporary_seconds`, `bans.escalation.*` | Durasi pemblokiran sementara dan eskalasi. |
| `honeypot.*`, `probes.*` | Pemblokiran, grup, pola, dan pengecualian milik honeypot dan probe pemindai. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | Nama driver CAPTCHA, opsi halaman, masa simpan log, dan event peringatan. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | Urutan tahap dan sakelarnya; lihat [Komponen aturan](rule-components.md). |
| `edge.*` | [Firewall edge](edge-firewalls.md), termasuk kredensialnya. |

Shieldon menyimpan dan memeriksa nilai-nilai ini; kode Anda yang membacanya
saat membangun tahap-tahap (lihat di bawah), sehingga kunci yang tidak pernah
Anda baca tidak mengubah apa pun. Apa pun yang menyebut nama kelas, koneksi,
atau berkas sengaja tetap statis: sebuah pengaturan tidak boleh memuat kode.
Nilai yang tersimpan berada di sebuah `SettingsRepository`, seperti
`SqlSettingsRepository`.

`Settings.resolve()` memberikan pengaturan yang berlaku: konfigurasi statis
Anda (dict bersarang) dengan nilai tersimpan di atasnya, masing-masing diberi
tipe dan diperiksa. String dari environment dibaca sesuai tipenya ("60" sebagai
60, "false" sebagai False); nilai yang tidak sesuai memunculkan `InvalidSetting`
(sebuah `ValueError` yang `key`-nya menyebut nama pengaturan tersebut) alih-alih
dilewati, sehingga salah ketik tidak pernah melemahkan firewall tanpa disadari.

```python
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
static = {"filters": {"frequency": {"per_second": 5, "per_minute": 60}}}

settings = Settings.resolve(static, store.all(), schema)
per_minute = settings.nullable_integer("filters.frequency.per_minute")
```

Bangun tahap-tahap Anda dari pengaturan yang berlaku, sehingga perubahan yang
dibuat saat berjalan diterapkan mulai permintaan berikutnya, seperti di bawah ini.

### Mengubah pengaturan {#changing-a-setting}

`UpdateSettings` mengubahnya. Hanya kunci yang ada di skema yang diterima,
masing-masing diberi tipe, dan hasilnya di-resolve di atas konfigurasi statis
sebelum apa pun ditulis, sehingga nilai yang akan merusak permintaan berikutnya
ditolak di sini:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` dipanggil dengan pengaturan yang akan berlaku dan kunci yang
  diubah, sebelum apa pun ditulis; munculkan `ValueError` untuk menolaknya
  (misalnya driver CAPTCHA yang kuncinya tidak Anda miliki).
- Berikan event dispatcher (`events=`), maka ia akan men-dispatch
  `SettingsUpdated` setelah setiap perubahan.
- Tambahkan pengaturan Anda sendiri dengan `schema.with_settings(...)`; lihat
  [Memperluas Shieldon](extending.md#your-own-settings).

### Menerapkan perubahan tanpa restart {#applying-changes-without-a-restart}

Middleware menerima sebuah fungsi sebagai pengganti `Guard`, dan memanggilnya
sekali per permintaan (middleware ASGI memanggilnya di thread worker). Bangun
Guard dari pengaturan yang berlaku di sana, simpan, dan buang ketika
pengaturannya berubah. `SettingsUpdated` hanya di-dispatch di proses yang
membuat perubahan, sehingga batas waktu membuat worker lainnya ikut menyesuaikan:

```python
import threading
import time

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard


def build_guard(settings: Settings) -> Guard:
    """Your stages and Guard, from the settings in force."""
    pipeline = InspectionPipeline(
        [
            IpRule(allow=settings.strings("rules.ip.allow"), deny=settings.strings("rules.ip.deny")),
            RuleListRule(rules, clock),
            FrequencyFilter(
                counters,
                clock,
                per_second=settings.nullable_integer("filters.frequency.per_second"),
                per_minute=settings.nullable_integer("filters.frequency.per_minute"),
            ),
        ]
    )
    firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock))
    captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)

    return Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))


class CurrentGuard:
    """The Guard built from the settings in force, built again when they change."""

    def __init__(self, seconds: float = 30.0) -> None:
        self._seconds = seconds
        self._lock = threading.Lock()
        self._guard: Guard | None = None
        self._built = 0.0

    def __call__(self) -> Guard:
        with self._lock:
            if self._guard is None or time.monotonic() - self._built > self._seconds:
                self._guard = build_guard(Settings.resolve(static, store.all(), schema))
                self._built = time.monotonic()

            return self._guard

    def forget(self, event: SettingsUpdated) -> None:
        with self._lock:
            self._guard = None


current_guard = CurrentGuard()
events = EventDispatcher({SettingsUpdated: [current_guard.forget]})
update = UpdateSettings(store, schema, static, events)

app = AsgiMiddleware(app, current_guard)  # or WsgiMiddleware
```

Jauhkan penyimpanan (koneksi basis data, penyimpanan penghitung) dari
`build_guard()` dan pakai bersama: hanya tahap-tahap dan batasnya yang perlu
dibangun ulang.

### Kredensial {#credentials}

Kredensial penyedia edge (`edge.providers.cloudflare.api_token`, ...) juga
boleh disimpan, sehingga edge dapat disiapkan tanpa deploy. Kredensial ini
disimpan dalam keadaan tersegel, tidak pernah sebagai teks biasa: berikan
`SecretBox` kepada `UpdateSettings` (`secrets=`), yaitu objek dengan
`seal(secret) -> str` dan `open(sealed) -> str` di atas enkripsi terautentikasi
milik Anda sendiri; jika tidak, kredensial tersebut ditolak. Pustaka standar
tidak memiliki enkripsi terautentikasi, sehingga Shieldon tidak menyertakan
`SecretBox`: tulis sendiri di aplikasi Anda di atas pustaka yang Anda percayai,
seperti `Fernet` atau `AESGCM` dari [cryptography](https://cryptography.io/),
dengan kunci yang disimpan di luar basis data. `settings.secret(key, box)`
membuka kembali sebuah secret dan mengembalikan `Secret`, yang `repr()`-nya
tidak pernah menampilkan nilainya; secret tersimpan yang tidak dapat dibuka
(kuncinya berubah, atau isinya telah diubah) memunculkan `UnreadableSecret`,
yang menyebut nama pengaturannya dan tidak pernah nilainya.

## Halaman yang dilihat pengunjung {#the-pages-visitors-see}

`Guard` menggambar halaman blokir (403 atau 503) dan halaman tantangan (403,
atau 422 setelah jawaban yang salah) dengan `DefaultPages`: halaman sederhana
berbahasa Inggris tanpa sumber daya eksternal. Dua argumen dapat mengubahnya:

- `pages`: objek dengan `blocked(verdict)` dan
  `challenge(form, styles, options)`, masing-masing mengembalikan dokumen
  HTML utuh, untuk menggambar halaman dengan gaya dan bahasa situs Anda.
  `styles` adalah stylesheet CAPTCHA (slider memilikinya) untuk sebuah
  `<style>` di dalam `<head>`, dengan `options.nonce`.
  `DefaultPages(show_reason=True)` menambahkan kode alasan, seperti
  `minutely_limit`, ke halaman blokir.
- `form_options`: fungsi yang menerima pengunjung dan apakah jawaban terakhir
  mereka gagal, lalu mengembalikan `FormOptions` milik CAPTCHA: bahasa
  (`FormOptions("zh-TW")`), teks per driver (`"image.label"`,
  `"pow.working"`, `"noscript"`, ...) dan nonce Content-Security-Policy Anda,
  yang dipasang driver pada `<script>` dan `<style>` miliknya.

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages


class SitePages:
    def blocked(self, verdict: Verdict) -> str:
        return "<!doctype html><title>Blocked</title><p>Your request was blocked.</p>"

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        nonce = f' nonce="{options.nonce}"' if options.nonce else ""
        style = f"<style{nonce}>{styles}</style>" if styles else ""
        return f"<!doctype html><title>Check</title>{style}<h1>One moment</h1>{form}"


def form_options(visitor: Visitor, retry: bool) -> FormOptions:
    language = "zh-TW" if (visitor.header("Accept-Language") or "").startswith("zh") else "en"
    return FormOptions(language, nonce=None, retry=retry)


guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=SitePages(), form_options=form_options)
debug_guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=DefaultPages(show_reason=True))
```

## Lihat juga {#see-also}

- [Instalasi](installation.md).
- [Pemblokiran, izin, dan pembersihan](actions.md): aksi yang mengubah aturan
  dan pengaturan.
- [Memperluas Shieldon](extending.md#your-own-settings): pengaturan buatan Anda sendiri.
