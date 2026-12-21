<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Status Build"></a>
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
```

## Juga tersedia untuk

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), dengan integrasi Laravel kelas satu ([dokumentasi](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Penulis

Dibuat oleh **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Bahasa Indonesia)](https://terryl.in/id/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Lisensi

MIT. Lihat [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
