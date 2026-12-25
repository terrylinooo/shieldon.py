<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Status Build"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Versi Terbaru"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Versi Python"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="Lisensi MIT"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <strong>Bahasa Indonesia</strong> ·
  <a href="README.ar.md">العربية</a>
</p>

Firewall aplikasi web untuk Python, dengan middleware ASGI dan WSGI untuk
framework apa pun: port dari [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core.

Shieldon memeriksa setiap permintaan sebelum aplikasi Anda memprosesnya. Firewall ini
menolak alamat dan crawler yang tidak Anda inginkan, memverifikasi mesin pencari melalui DNS,
menghitung seberapa cepat dan tidak wajarnya setiap klien menjelajah, serta menampilkan CAPTCHA
kepada klien yang terlihat seperti skrip. Pengunjung yang menyelesaikannya dapat terus
menjelajah; skrip yang terus membanjiri permintaan dapat diblokir secara permanen, dan
pemblokiran permanen dapat dikirim ke Cloudflare, AWS WAF, Google Cloud Armor, atau
Azure WAF sehingga klien ditolak sebelum mencapai server Anda.

Shieldon hanya membutuhkan pustaka standar (SQLite melalui `sqlite3`, HTTP melalui
`urllib`, CAPTCHA gambar melalui encoder PNG kecil bawaan), bertipe
(`py.typed`, diperiksa dengan `mypy --strict`), dan diuji dengan cakupan baris 100%
di Python 3.12, 3.13, dan 3.14. Shieldon mempertahankan aturan deteksi, default,
tabel tersimpan, dan format data dari paket PHP, sehingga aplikasi Python
dan aplikasi PHP dapat berbagi satu basis data.

## Cara kerjanya dalam bertahan

![Lapisan Shieldon: permintaan melewati firewall edge (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF) yang menjatuhkan klien terblokir, lalu firewall server opsional yang dijalankan oleh fail2ban, kemudian middleware ASGI atau WSGI di aplikasi Python Anda, yang alur inspeksinya mengizinkan, menolak, menantang dengan CAPTCHA, atau mengantrekan setiap permintaan. Pemblokiran yang kedaluwarsa tetap berada di aplikasi; pemblokiran permanen dan manual dikirim keluar ke edge.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Setiap permintaan berjalan melalui serangkaian tahapan di aplikasi Anda. Aturan memutuskan
berdasarkan tampilan permintaan, sementara filter berdasarkan perilaku klien. Tahapan
pertama yang mencapai keputusan yang menentukan:

| Keputusan | Yang didapat pengunjung |
|---|---|
| allow | Aplikasi Anda. |
| deny | Halaman 403. |
| challenge | Halaman 403 dengan CAPTCHA. Menyelesaikannya akan mencabut pemblokiran sementara dan mengembalikan pengunjung ke halaman yang mereka minta. |
| queue | Halaman 503 yang menyatakan bahwa situs sedang sibuk. |

Klien yang mencurigakan mendapatkan CAPTCHA dan pemblokiran sementara; klien yang terus
memaksa dapat diblokir selamanya, dan pemblokiran permanen dapat dikirim keluar ke
firewall edge Anda. Pada satu server tanpa edge di depannya,
[fail2ban](https://terrylinooo.github.io/shieldon.py/id/guide/fail2ban.html) dapat menolaknya di firewall server itu sendiri.
Lihat [Cara kerja](https://terrylinooo.github.io/shieldon.py/id/guide/how-it-works.html).

## Fitur

- **[Aturan](https://terrylinooo.github.io/shieldon.py/id/guide/how-it-works.html#rules)**: daftar izin dan daftar tolak IP,
  pemblokiran tersimpan, user agent, header, dan reverse DNS.
- **[Crawler tepercaya](https://terrylinooo.github.io/shieldon.py/id/guide/how-it-works.html#rules)**: Google, Bing,
  dan lainnya diverifikasi melalui DNS; peniru akan ditolak.
- **[Filter perilaku](https://terrylinooo.github.io/shieldon.py/id/guide/how-it-works.html#filters)**: laju permintaan,
  [cookie JavaScript](https://terrylinooo.github.io/shieldon.py/id/guide/javascript-cookie.html), referer, sesi per
  klien, dan pengunjung online.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/id/guide/captcha.html)**: gambar, proof of work, atau teka-teki
  geser tanpa pihak ketiga, maupun reCAPTCHA dan Turnstile.
- **[Honeypot](https://terrylinooo.github.io/shieldon.py/id/guide/honeypot.html)**: URL umpan yang tersembunyi di dalam
  JavaScript Anda memblokir pemindai yang memintanya.
- **[Probe pemindai](https://terrylinooo.github.io/shieldon.py/id/guide/scanner-probes.html)**: `/.env`, `/wp-login.php`,
  dan jalur lain yang dicoba pemindai akan ditolak, dan pemindai yang terus
  mencoba akan diblokir.
- **[Komponen aturan](https://terrylinooo.github.io/shieldon.py/id/guide/rule-components.html)**: susun ulang serta aktifkan
  atau nonaktifkan tahapan saat runtime, diperiksa oleh penilai urutan, dan bangun aturan dari
  data.
- **[Firewall edge](https://terrylinooo.github.io/shieldon.py/id/guide/edge-firewalls.html)**: pemblokiran permanen dikirim ke
  Cloudflare, AWS WAF, Google Cloud Armor, atau Azure WAF, tanpa SDK cloud.
- **[Peringatan](https://terrylinooo.github.io/shieldon.py/id/guide/alerts.html)**: Slack, Discord, dan Telegram, dengan
  perlindungan banjir notifikasi.
- **[Pengaturan dan aksi saat runtime](https://terrylinooo.github.io/shieldon.py/id/guide/actions.html)**: blokir, cabut blokir, izinkan,
  bersihkan, dan ubah batas tanpa perlu deploy ulang.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/id/guide/middleware.html)**: satu middleware ASGI dan satu middleware WSGI,
  dengan resep untuk Django, Flask, FastAPI, Starlette, Litestar, Quart,
  Falcon, Pyramid, Bottle, Sanic, dan aiohttp.
- **[Beberapa server](https://terrylinooo.github.io/shieldon.py/id/guide/several-servers.html)**: SQLite, MySQL, MariaDB,
  atau PostgreSQL melalui driver DB-API yang Anda pasang, dipakai bersama oleh setiap
  server dan worker.

## Instalasi

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 atau lebih baru, tanpa ketergantungan runtime. Lihat
[Instalasi](https://terrylinooo.github.io/shieldon.py/id/guide/installation.html).

## Mulai cepat

Bungkus aplikasi Anda dengan middleware. Untuk aplikasi ASGI (FastAPI,
Starlette, Litestar, Quart, handler ASGI milik Django, ...):

```python
import sqlite3

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

from myapp import app, settings  # your ASGI application and its settings

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()  # creates what is missing; safe to run on every start

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=["127.0.0.1"]),
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

guard = Guard(
    firewall,
    # A random secret of at least 16 bytes, kept out of your code.
    captcha=ImageCaptcha(settings.CAPTCHA_SECRET, counters, clock),
    resolve=ResolveChallenge(rules, pipeline),
)

app = AsgiMiddleware(app, guard)
```

Alur inspeksi ini tetap di dalam kode. Agar panel admin dapat mengubah urutan
tahapan, menyalakan dan mematikannya, serta menambahkan komponen saat
aplikasi berjalan, bangun firewall dari sebuah konfigurasi sebagai gantinya
("Memilih penyimpanan" di bawah).

Untuk aplikasi WSGI (Flask, handler WSGI milik Django, Pyramid, Bottle, Falcon,
...), bungkus dengan `WsgiMiddleware` sebagai pengganti baris terakhir di atas:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Di balik CDN atau load balancer, beri tahu Shieldon terlebih dahulu, jika tidak setiap pengunjung
akan terlihat seperti alamat proxy dan proxy itu sendiri yang akan diblokir:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Jadwalkan pembersihan (aturan yang kedaluwarsa, log lama, penghitung yang kedaluwarsa) di satu
server, misalnya setiap hari dari cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[Instalasi](https://terrylinooo.github.io/shieldon.py/id/guide/installation.html) membahas seluruh penyiapan secara lengkap, dan
[Middleware dan framework](https://terrylinooo.github.io/shieldon.py/id/guide/middleware.html) memuat resep untuk setiap
framework.

## Memilih penyimpanan

Alih-alih membuat setiap penyimpanan di dalam kode, Anda dapat memilih tempat
semuanya disimpan dalam sebuah konfigurasi, seperti yang dilakukan
`config/shieldon.php` milik paket PHP, lalu membiarkan
`shieldon.config.build()` membuat penyimpanan, bagian-bagian firewall, dan
opsi panel admin dari konfigurasi tersebut. Membuat setiap penyimpanan
sendiri (seperti pada mulai cepat) tetap berfungsi, untuk apa pun yang tidak
dicakup oleh konfigurasi.

| Kunci | Nilai | Keterangan |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Tempat aturan, log, pengaturan, status edge, serta akun, kebijakan autentikasi dua faktor, batas laju, dan (secara default) sesi panel disimpan. `memory` menyimpan semuanya di dalam proses: hanya untuk pengujian dan demo, tidak ada yang bertahan setelah restart. Tanpa driver: `sqlite` jika `path` diatur, selain itu `memory`. |
| `database.path` | sebuah file | File SQLite, dibuka dengan `sqlite3` dari pustaka standar; dibuat jika belum ada, hanya dapat dibaca oleh pemiliknya. |
| `database.connection` | koneksi Anda | Koneksi DB-API 2.0, atau fungsi tanpa argumen yang membukanya; wajib untuk `mysql` dan `pgsql`. `build()` memanggil fungsi tersebut satu kali dan mempertahankan satu koneksi itu selama `Setup` hidup: koneksi tidak pernah dibuka ulang (misalnya setelah `wait_timeout` MySQL), jadi penyambungan ulang dan pooling menjadi urusan aplikasi Anda. Koneksi tetap milik Anda: Shieldon tidak pernah menutupnya, dan koneksi yang dibuka oleh fungsi tersebut tersedia sebagai `setup.database.connection`. |
| `database.prefix` | `shieldon_` | Prefiks tabel. |
| `counters.driver` | `database`, `cache`, `memory` | Tempat penghitung filter dan CAPTCHA disimpan; `database` secara default (`memory` dengan basis data `memory`). `database` berarti di mana pun `database.driver` menyimpan data, jadi di dalam proses dengan `memory`. |
| `counters.cache` | cache Anda | Sebuah `Cache` (`shieldon.contracts.cache`) untuk driver `cache`, seperti adapter Redis. |
| `panel.sessions.driver`, `panel.sessions.cache` | seperti `counters` | Tempat sesi panel admin disimpan. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | Opsi panel (`PanelOptions`, lihat [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Tanpa kunci rahasia, panel tidak disajikan, dan perintah `shieldon` tetap berfungsi. |

`ShieldonConfig.from_mapping()`, `from_json()`, `from_file()`, dan
`from_env()` membaca konfigurasi, dan variabel lingkungan `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY`, dan `SHIELDON_PANEL_SESSION_MINUTES` mengisi
apa yang tidak diatur olehnya: kunci yang diatur konfigurasi mengalahkan
lingkungan, dan lingkungan mengalahkan nilai default. Namun, lingkungan tidak
pernah menggambarkan separuh dari basis data lain: jika konfigurasi memberikan
`database.path`, `SHIELDON_DB_DRIVER` tidak digunakan, dan jika konfigurasi
memberikan `database.connection` atau driver selain `sqlite`,
`SHIELDON_DB_PATH` juga tidak digunakan. `from_mapping()` dan `from_file()`
membaca lingkungan proses secara default; kode yang membangun seluruh
konfigurasinya sendiri (termasuk pengujian) meneruskan `env={}` agar tidak
ada variabel `SHIELDON_*` liar yang ikut masuk. Kesalahan berupa
`ConfigError` yang menyebutkan kuncinya, beserta variabel asal sebuah nilai,
seperti
`database.connection is required for driver mysql ... (database.driver from SHIELDON_DB_DRIVER)`.
Tidak ada yang bersifat global: `build()` mengembalikan sebuah `Setup` yang
memuat semuanya, untuk dipasang oleh aplikasi Anda.

Driver yang cocok bergantung pada berapa banyak proses dan server yang
berbagi firewall:

| Lokasi | Basis data | Penghitung | Sesi panel |
| --- | --- | --- | --- |
| Satu proses (pengujian, demo) | `memory` | `memory` | `memory` |
| Beberapa proses di satu server (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Beberapa server | `mysql`, `pgsql` | `database`, atau `cache` pada Redis bersama | `database`, atau `cache` pada Redis bersama |

`memory` berlaku per proses: di bawah `gunicorn -w 4` setiap worker memiliki
pemblokiran, penghitung, dan sesi panelnya sendiri, sehingga pengunjung yang
diblokir oleh satu worker tetap dibiarkan masuk oleh worker berikutnya.
`sqlite` adalah file di satu host: proses-proses di host itu berbagi file
tersebut, server lain tidak bisa. Penghitung `database` bersifat atomik (satu
pernyataan SQL per hitungan). Penghitung `cache` membaca dan menulis dalam
dua langkah, seperti milik paket PHP, sehingga dua permintaan pada saat yang
sama dapat kehilangan satu hitungan: filter kemudian terpicu sedikit lebih
lambat. Pilih penghitung ini karena beban yang diambilnya dari basis data,
bukan karena ketepatannya.

Sebuah file SQLite:

```python
from shieldon.config import ShieldonConfig, build
from shieldon.middleware import AsgiMiddleware

from myapp import app, settings  # your ASGI application and its settings

shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": "/var/lib/myapp/shieldon.sqlite"},
            "panel": {"secret_key": settings.SHIELDON_PANEL_KEY},
        }
    )
)
shieldon.migrate()  # creates the tables that are missing; safe on every start

app = AsgiMiddleware(app, shieldon.guard(), visitors=shieldon.visitors())
panel = shieldon.asgi_panel()  # Starlette / FastAPI: app.mount("/shieldon", panel)
```

`shieldon.guard()` adalah `Guard` milik middleware pada `shieldon.firewall()`,
yang membaca pada setiap permintaan apa yang disimpan halaman Pengaturan
panel: berapa lama pengunjung yang ditantang tetap diblokir
(`bans.temporary_seconds`), CAPTCHA yang dipakai (`captcha.driver`, di antara
yang Anda berikan ke `build(captchas={"image": ImageCaptcha(...), "pow": ...})`),
dan apakah halaman blokir menampilkan alasan serta tautan kontak (`pages.*`).
Di balik Cloudflare, CloudFront, load balancer Google, atau Azure Front Door,
berikan `build(trusted_edge=TrustedEdge.CLOUDFLARE)`: `shieldon.visitors()`
kemudian membaca alamat klien dari header edge, dengan memercayai rentang IP
edge sebagaimana disimpan oleh halaman Firewall edge di panel (di dalam basis
data, sehingga perubahan berlaku di setiap server dalam satu menit).
Jadwalkan tugas-tugas yang membaca sisanya:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(atau `shieldon.prune()` dan `shieldon.sync_edge()` dari tugas Anda
sendiri). Pemblokiran permanen yang dibuat firewall juga memulai sinkronisasi
edge di latar belakang saat `edge.sync_on_change` aktif, dan
`shieldon.ban_alerts(channels)` mengirim peringatan untuk peristiwa yang
disebutkan `notifications.events` (daftarkan `listeners()`-nya ke
`EventDispatcher` yang Anda berikan ke `build(events=...)`).

`shieldon.firewall()` menjalankan tahapan default paket PHP (aturan IP,
aturan tersimpan, crawler tepercaya, honeypot, probe pemindai, aturan user
agent dan header, filter frekuensi), masing-masing dibangun dari pengaturan
yang berlaku, dengan urutan dan sakelar yang disimpan halaman Komponen aturan
di panel, termasuk komponen yang dibuat di sana. Perubahan yang disimpan di
panel berlaku pada permintaan berikutnya, di setiap proses dan server yang
berbagi basis data, tanpa restart: firewall membaca pengaturan tersimpan
pada setiap permintaan (satu kueri, tanpa cache; satu kueri lagi, hanya untuk
baris-baris tersebut, selama ada komponen yang aktif) dan membangun ulang
tahapannya hanya jika ada yang berubah.

Pilih tahapan, dalam urutan default-nya, dengan `stages`: id salah satu
tahapan bawaan Shieldon, yang dibangun Shieldon dari pengaturan
(`"ip"`, `"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`,
`"user_agent"`, `"header"`, `"rdns"`, `"frequency"`, `"cookie"`,
`"referer"`, `"multi_session"`, `"session_limit"`), kelas tahapan milik Anda
sendiri, atau tahapan yang sudah dibangun. Tahapan Shieldon yang tidak Anda
sertakan tetap tercantum di panel, dalam keadaan nonaktif. `factories`
membangun tahapan berdasarkan id-nya, hanya ketika tahapan itu aktif, dari
sebuah `StageContext` (pengaturan yang berlaku, tata letak, penyimpanan), dan
dapat menggantikan cara salah satu tahapan bawaan Shieldon dibangun:

```python
from shieldon.config import build
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.pipeline.stage_context import StageContext

from myapp.firewall import CountryRule  # a stage of your own (describe() gives "country")


def country(context: StageContext) -> CountryRule:
    return CountryRule(context.settings.strings("rules.ip.deny"))


shieldon = build(
    config,
    stages=["ip", "rule_list", "trusted_bots", "user_agent", CountryRule, "frequency"],
    factories={"country": country},
)
app = AsgiMiddleware(app, Guard(shieldon.firewall()))
```

`InspectionPipeline` yang Anda bangun sendiri tetap berfungsi
(`shieldon.firewall(pipeline)`, atau `Firewall(pipeline)` seperti pada mulai
cepat), untuk penggunaan tingkat lanjut: alur ini menjalankan tahapannya
persis seperti yang diberikan, sehingga urutan dan sakelar yang disimpan di
panel tidak berlaku baginya. Panel hanya dapat mengetahuinya dalam satu
kasus: jika panggilan `shieldon.firewall(pipeline)` terakhir dilakukan di
proses yang menyajikan panel, halaman Sistem menampilkan peringatan
(panggilan `shieldon.firewall()` berikutnya menghapusnya). `Firewall(...)`
yang Anda bangun sendiri, atau panggilan `shieldon.firewall(pipeline)` di
proses atau worker lain, tidak dapat terlihat: halaman Sistem kemudian hanya
menyatakan bahwa tahapan tersimpan dapat dibangun dan bahwa
`shieldon.firewall()` menjalankannya, tanpa menampilkan peringatan.
`shieldon.resolve_challenge()` mengatur ulang hitungan alur inspeksi yang
dijalankan oleh panggilan `shieldon.firewall()` terakhir; berikan alur Anda
(`resolve_challenge(pipeline)`) jika Anda membangun `Firewall` sendiri.

Hal yang sama dari file JSON, atau hanya dari lingkungan:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (atau PostgreSQL dengan `"pgsql"`) pada koneksi aplikasi Anda;
driver-nya Anda pilih sendiri (PyMySQL, mysqlclient, MySQL Connector,
psycopg, psycopg2...), karena Shieldon tidak memiliki dependensi. JSON tidak
dapat menyimpan koneksi, jadi berikan sebagai objek:

```python
import pymysql

from shieldon.config import ShieldonConfig, build


def connect() -> pymysql.Connection:
    return pymysql.connect(
        host="db.internal",
        user="myapp",
        password=settings.DB_PASSWORD,
        database="myapp",
        charset="utf8mb4",
    )


config = ShieldonConfig.from_file(
    "/etc/myapp/shieldon.json",  # {"database": {"driver": "mysql"}, "panel": {...}}
    objects={"database.connection": connect},
)
shieldon = build(config)
```

Penghitung dan sesi panel di Redis, sisanya di basis data: sebuah `Cache`
hanya terdiri dari empat metode, sehingga adapter di atas redis-py cukup
beberapa baris:

```python
import json

import redis

from shieldon.config import ShieldonConfig, build


class RedisCache:
    def __init__(self, client: redis.Redis) -> None:
        self._client = client

    def get(self, key: str, default: object = None) -> object:
        value = self._client.get(key)
        return default if value is None else json.loads(value)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        return bool(self._client.set(key, json.dumps(value), ex=ttl))

    def delete(self, key: str) -> bool:
        self._client.delete(key)
        return True

    def has(self, key: str) -> bool:
        return bool(self._client.exists(key))


cache = RedisCache(redis.Redis(host="cache.internal"))
shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "mysql", "connection": connect},
            "counters": {"driver": "cache", "cache": cache},
            "panel": {
                "secret_key": settings.SHIELDON_PANEL_KEY,
                "sessions": {"driver": "cache", "cache": cache},
            },
        }
    )
)
```

Perintah `shieldon` membaca konfigurasi yang sama (`--config FILE`, atau
variabel lingkungan): `shieldon migrate --config /etc/myapp/shieldon.json`
membuat tabel, `shieldon admin create ada --config /etc/myapp/shieldon.json`
membuat Owner pertama. Perintah ini tidak dapat membuka koneksi MySQL atau
PostgreSQL Anda, jadi untuk basis data tersebut jalankan dari skrip Anda
sendiri, dengan konfigurasi yang dibangun aplikasi Anda:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Panel admin (pratinjau)

Panel admin Shieldon (frontend React milik paket PHP, sudah di-build dan
dibundel di dalam wheel, sehingga Node tidak diperlukan) berjalan sebagai
aplikasi ASGI atau WSGI tersendiri di bawah `/shieldon`. Pratinjau ini
menangani login (kata sandi, lalu kode TOTP atau kode pemulihan jika
autentikasi dua faktor aktif), menyimpan sesi di sisi server di balik cookie
buram dengan token CSRF, meminta kata sandi lagi sebelum perubahan sensitif
(mode sudo), membatasi tebakan kata sandi dan kode, serta menyajikan halaman
Akun: kata sandi, autentikasi dua faktor, dan kode pemulihan. Panel juga
menyajikan halaman lainnya: dasbor, aturan, log firewall, log audit
(disimpan di tabel `panel_audit` tersendiri), pengguna, pengaturan, dan
halaman Sistem dengan pemeriksaan kesehatannya, serta halaman Firewall edge
(pengujian dan daftar blokir setiap penyedia, rentang IP jaringan edge) dan
halaman Komponen aturan (alur inspeksi, temuan atas urutannya, penguji
permintaan, dan penguji probe). Firewall yang dibangun `shieldon.firewall()`
menjalankan tahapan sebagaimana disimpan halaman Komponen aturan, sehingga
apa yang ditampilkan dasbor dan halaman itu adalah apa yang dijalankan
firewall; panel yang tidak diberi alur inspeksi
(`PanelOptions(pipeline=...)`, yang diatur oleh `build()`) tidak dapat
mengetahuinya, dan halaman Sistemnya menyatakan hal itu. Setiap perubahan
yang dibuat halaman-halaman ini (aturan, pengaturan, logo, pengguna dan
kebijakan autentikasi dua faktor, daftar blokir, rentang IP, dan sinkronisasi
edge, alur inspeksi dan komponennya) melewati action Core yang sama pada
penyimpanan firewall, sehingga berlaku pada permintaan berikutnya, di setiap
proses yang berbagi penyimpanan tersebut. REST API dan server MCP belum ada
di port ini. Halaman-halamannya membahas paket ini (pengaturannya,
`ShieldonConfig`, kelas, dan perintahnya), bukan paket PHP asal salinannya.
Lihat
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
untuk tahap-tahap pengembangannya.

Buat Owner pertama dari baris perintah (panel tidak memiliki halaman
pendaftaran), di file SQLite yang menyimpan akun:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Lalu pasang panel di samping aplikasi Anda; `shieldon.asgi_panel()` dari
konfigurasi ("Memilih penyimpanan" di atas) juga memberinya aturan, log, dan
pengaturan firewall untuk ditampilkan, serta menyimpan log audit di basis
data:

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions
from shieldon.panel.stores import (
    PanelSchema,
    SqlAccountStore,
    SqlAuditLog,
    SqlLimitStore,
    SqlSessionStore,
    SqlTwoFactorPolicyStore,
)
from shieldon.storage.sql.database import Database

from myapp import settings  # your settings

panel_db = Database(sqlite3.connect("/var/lib/myapp/panel.sqlite", check_same_thread=False))
PanelSchema(panel_db).create()

panel = AsgiPanel(
    PanelOptions(
        secret_key=settings.SHIELDON_PANEL_KEY,  # 32 characters or more, kept secret
        accounts=SqlAccountStore(panel_db),
        sessions=SqlSessionStore(panel_db),
        limits=SqlLimitStore(panel_db),
        two_factor_policy=SqlTwoFactorPolicyStore(panel_db),
        audit=SqlAuditLog(panel_db),
        # The firewall's stores, the pages show: rules=, logs=, settings=, edge_state=,
        # and its pipeline (pipeline=setup.pipeline) so they show the stages it runs
    )
)
# Starlette / FastAPI: app.mount("/shieldon", panel)
```

`WsgiPanel` sama untuk WSGI. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
mencantumkan setiap opsi, cara frontend disalin dari repositori PHP lalu
di-build, dan apa saja yang berbeda.

## Dokumentasi

Dokumentasi lengkap tersedia di
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/id/).

- **Memulai:** [Instalasi](https://terrylinooo.github.io/shieldon.py/id/guide/installation.html),
  [Cara kerja](https://terrylinooo.github.io/shieldon.py/id/guide/how-it-works.html),
  [Konfigurasi](https://terrylinooo.github.io/shieldon.py/id/guide/configuration.html),
  [Middleware dan framework](https://terrylinooo.github.io/shieldon.py/id/guide/middleware.html).
- **Perlindungan:** [Komponen aturan](https://terrylinooo.github.io/shieldon.py/id/guide/rule-components.html),
  [Honeypot](https://terrylinooo.github.io/shieldon.py/id/guide/honeypot.html),
  [Probe pemindai](https://terrylinooo.github.io/shieldon.py/id/guide/scanner-probes.html),
  [Memblokir permintaan untuk situs lain](https://terrylinooo.github.io/shieldon.py/id/guide/cross-site-bans.html),
  [Cookie JavaScript](https://terrylinooo.github.io/shieldon.py/id/guide/javascript-cookie.html),
  [Driver CAPTCHA](https://terrylinooo.github.io/shieldon.py/id/guide/captcha.html).
- **Operasi:** [Pemblokiran, izin, dan pembersihan](https://terrylinooo.github.io/shieldon.py/id/guide/actions.html),
  [Penyimpanan](https://terrylinooo.github.io/shieldon.py/id/guide/storage.html),
  [Peringatan](https://terrylinooo.github.io/shieldon.py/id/guide/alerts.html),
  [Firewall edge](https://terrylinooo.github.io/shieldon.py/id/guide/edge-firewalls.html),
  [Pemblokiran di server dengan fail2ban](https://terrylinooo.github.io/shieldon.py/id/guide/fail2ban.html),
  [Berjalan di beberapa server](https://terrylinooo.github.io/shieldon.py/id/guide/several-servers.html),
  [Batasan yang diketahui](https://terrylinooo.github.io/shieldon.py/id/guide/known-limitations.html).
- **Memperluas:** [Memperluas Shieldon](https://terrylinooo.github.io/shieldon.py/id/guide/extending.html).
- **Kontributor:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) menjelaskan bagaimana port ini
  mengikuti kode sumber PHP beserta setiap perbedaan yang disengaja;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) mencantumkan perubahan untuk setiap rilis.

## Pengembangan

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## Juga tersedia untuk

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), dengan integrasi Laravel kelas satu ([dokumentasi](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Penulis

Dibuat oleh **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Bahasa Indonesia)](https://terryl.in/id/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Lisensi

MIT. Lihat [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
