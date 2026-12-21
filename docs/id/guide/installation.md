# Instalasi

[Semua dokumentasi](README.md)

Panduan ini memasang Shieldon di aplikasi web Python: paketnya, tabel-tabelnya,
firewall, middleware, alamat klien di balik proxy, dan pembersihan terjadwal.
Panduan ini diakhiri dengan apa yang perlu dilakukan setelah memperbarui
Shieldon. Untuk middleware di framework Anda, lihat
[Middleware dan framework](middleware.md).

## Persyaratan {#requirements}

- Python 3.12 atau lebih baru. Shieldon **tidak memiliki dependensi runtime**:
  hanya pustaka standar (SQLite melalui `sqlite3`, HTTP melalui `urllib`,
  CAPTCHA gambar dan teka-teki geser melalui encoder PNG bawaan yang kecil).
- Basis data untuk aturan tersimpan, log, dan pengaturan: SQLite, yang sudah
  disertakan pustaka standar, atau MySQL, MariaDB, dan PostgreSQL melalui
  driver DB-API 2.0 yang Anda pasang (PyMySQL, mysqlclient, MySQL Connector,
  MariaDB Connector, psycopg, psycopg2, atau pg8000). Lihat [Penyimpanan](storage.md).
- Penyimpanan penghitung yang dipakai bersama oleh setiap worker: basis data
  (`SqlCounterStore`), atau cache milik Anda sendiri seperti Redis (`CacheCounterStore`).
- Framework apa pun yang mendukung WSGI (PEP 3333) atau ASGI 3, atau tanpa framework sama sekali.
- Google reCAPTCHA dan Cloudflare Turnstile memerlukan kuncinya masing-masing;
  tiga CAPTCHA yang di-host sendiri hanya memerlukan sebuah secret. Lihat
  [Driver CAPTCHA](captcha.md).

## Memasang paket {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## Membuat tabel {#create-the-tables}

`SqlSchema(db).create()` membuat tabel dan indeks yang belum ada. Setiap
pernyataannya idempoten, sehingga aman dijalankan pada setiap deploy, dan
menjalankannya lagi setelah upgrade akan menambahkan apa yang dibawa versi baru:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

Tabel-tabelnya bernama `shieldon_rules`, `shieldon_logs`, dan seterusnya;
argumen kedua `Database` mengubah prefiksnya. Tabel ini sama dengan tabel
paket PHP, sehingga aplikasi Python dan aplikasi PHP dapat berbagi satu basis data.

> **Buat tabel sebelum Anda memasang middleware di depan aplikasi Anda.**
> Aturan tersimpan dibaca pada setiap permintaan. Selama tabelnya belum ada,
> dan setiap kali basis data mati, permintaan yang melewati middleware akan
> gagal dengan error alih-alih lolos tanpa diperiksa: firewall gagal tertutup
> (fail closed).

## Membangun firewall {#build-the-firewall}

Bangun penyimpanan, tahap-tahap, dan `Firewall` sekali saja, ketika proses
dimulai, di dalam modul Anda sendiri (`myapp/firewall.py` di bawah ini):

```python
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository

from myapp import config  # your own settings, outside the web root

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),  # e.g. ["127.0.0.1", "203.0.113.7"]
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

# A random secret of at least 16 bytes, kept out of your code.
captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)
resolve = ResolveChallenge(rules, pipeline)
guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Tahap-tahap berjalan sesuai urutan yang Anda cantumkan, dan tahap pertama yang
menghasilkan putusan menjadi penentu; [Cara kerja](how-it-works.md#the-inspection-pipeline)
memberikan urutan lengkapnya dan [Konfigurasi](configuration.md#the-stages)
memuat opsi setiap tahap. Berbeda dengan paket PHP, tidak ada yang aktif secara
bawaan: `FrequencyFilter` tanpa batas tidak menghitung apa pun, jadi berikan
batas yang Anda inginkan (5, 60, 1.000, dan 5.000 adalah nilai bawaan paket PHP).

`secrets.token_urlsafe(32)` menghasilkan secret CAPTCHA. Simpan di konfigurasi
atau environment Anda, dengan nilai yang sama di setiap server.

## Membungkus aplikasi Anda {#wrap-your-application}

Pasang middleware di depan aplikasi Anda, di lapisan paling luar, agar
berjalan sebelum apa pun yang melakukan pekerjaan sungguhan (sesi, autentikasi,
basis data):

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[Middleware dan framework](middleware.md) memuat resep untuk setiap framework,
serta jawaban middleware kepada pengunjung yang diblokir atau diberi tantangan.

## Di balik CDN atau load balancer {#behind-a-cdn-or-a-load-balancer}

Di balik CDN atau load balancer, koneksi datang dari proxy, bukan dari
pengunjung. Sampai Shieldon diberi tahu, setiap pengunjung memiliki alamat
proxy: mereka semua berbagi satu set penghitung, beberapa menit yang sibuk
akan memberi tantangan kepada semua orang, dan pemblokiran jatuh pada proxy,
dan bersamanya pada setiap pengunjung. Siapkan ini sebelum Anda memasang
middleware di depan aplikasi, dengan `VisitorFactory` yang Anda berikan kepadanya:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **Di balik edge**, `VisitorFactory.for_edge()` membaca alamat klien dari
  header edge, dan hanya ketika koneksi datang dari rentang alamat yang
  dipublikasikan edge tersebut. Jika ada load balancer milik Anda sendiri di
  antara edge dan aplikasi, cantumkan juga (`proxies=[...]`). Lihat
  [IP klien asli di balik edge](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **Di balik load balancer atau reverse proxy milik Anda sendiri**,
  cantumkan alamatnya di `trusted_proxies`; Shieldon menelusuri
  `X-Forwarded-For` dari kanan dengan melewati alamat-alamat tersebut.
- **Di balik nginx melalui Unix socket** (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`), server sama sekali tidak melihat alamat klien dan
  setiap permintaan memunculkan `ValueError`. Minta nginx mengirimkan alamat
  klien (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) dan
  gunakan `VisitorFactory(trust_unix_socket=True)`, hanya jika tidak ada
  apa pun selain proxy Anda yang dapat menjangkau socket tersebut.

## Menjadwalkan pembersihan {#schedule-the-clean-up}

Aturan yang kedaluwarsa, log lama, dan penghitung yang kedaluwarsa dihapus
oleh job terjadwal, tidak pernah saat menangani permintaan. Jalankan di satu
server, misalnya setiap hari dari cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

Lihat [Pemblokiran, izin, dan pembersihan](actions.md#the-clean-up).

## Setelah memperbarui Shieldon {#after-updating-shieldon}

Setelah `pip install --upgrade shieldon`, jalankan `SqlSchema(db).create()`
sekali lagi (atau biarkan proses deploy Anda menjalankannya) untuk tabel dan
indeks baru, lalu mulai ulang worker Anda. [CHANGELOG.md](../../../CHANGELOG.md)
mencantumkan perubahan untuk setiap rilis.

## Lihat juga {#see-also}

- [Cara kerja](how-it-works.md): apa yang dilakukan middleware terhadap setiap
  permintaan.
- [Konfigurasi](configuration.md): opsi setiap tahap.
- [Penyimpanan](storage.md): MySQL, MariaDB, dan PostgreSQL.
