# Probe pemindai

[Semua dokumentasi](README.md)

Pemindai kerentanan selalu mencoba jalur yang sama di setiap situs:
`/.env`, `/.git/config`, `/wp-login.php`, `/phpmyadmin/`, `/backup.sql`,
`/vendor/phpunit/.../eval-stdin.php`, atau nama web shell. Tahap
`ProbeRule` menolak permintaan tersebut dan memblokir klien yang terus
mencoba. Halaman ini membahas pemblokiran tersebut, katalog jalurnya, cara
memilih grup dan menulis pola, serta mengapa rute Anda sendiri selalu
menang.

## Apa yang dilakukannya {#what-it-does}

`ProbeRule` menolak permintaan ke jalur probe, dengan metode apa pun,
dengan alasan `scan_probe`, dan memblokir klien setelah melakukan sebanyak
`ban_after` permintaan semacam itu dalam `ban_window` detik (secara bawaan
3 kali dalam 10 menit) selama `ban_seconds` (satu hari; `None` berarti
selamanya, yang juga mendorongnya ke [edge firewall](edge-firewalls.md)).
Setiap probe tetap ditolak dalam kondisi apa pun: hitungan tersebut hanya
memberi kelonggaran bagi orang yang tidak sengaja mengikuti satu tautan
usang, sedangkan pemindai mencoba puluhan kali.

- Hitungan disimpan di penyimpanan penghitung yang Anda berikan ke
  `RequestedBans`, sehingga ikut dibagikan ke seluruh server Anda apabila
  penyimpanannya memang terbagi. Tanpa penyimpanan penghitung,
  `RequestedBans` langsung memblokir pada probe pertama.
- Tahap ini menjumlahkan jendela waktu saat ini dan jendela sebelumnya,
  sehingga pemindai yang mengatur jeda probe-nya di tepi jendela tetap
  terhitung.
- Tahap ini menghitung klien IPv6 berdasarkan jaringannya (`ipv6_prefix`,
  /64 secara bawaan), seperti halnya filter frekuensi; setiap alamat yang
  tertangkap hitungan akan diblokir.
- Pemblokiran ini memicu [peringatan](alerts.md) sebagai `probe_ban`;
  keluarkan dari `kinds` pada peringatan di situs publik, karena probe
  merupakan kebisingan latar belakang pada setiap situs publik.

Middleware melihat setiap permintaan, sehingga setiap probe mencapai tahap
ini, apa pun rute Anda.

![Bagaimana probe pemindai bertemu firewall: middleware melihat setiap permintaan sebelum router Anda; tahap probe pemindai membandingkan jalur dengan katalog, meloloskan jalur yang disajikan aplikasi Anda (AppRoutes), dan menolak sisanya dengan 403 yang dicatat sebagai scan_probe, lalu memblokir alamatnya selama satu hari pada probe ketiga dalam 10 menit.](../../images/probes.svg)

## Katalog {#the-catalogue}

Jalur-jalur tersebut dikelompokkan dalam grup, disimpan di
`shieldon.probes.default_catalogue.DefaultCatalogue`, dan diperbarui
bersama paket:

| Grup | Contoh |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/`, pada kedalaman mana pun |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (bukan `wp-content/uploads`) |
| `db_admin` | `phpmyadmin*/`, `adminer*.php` pada kedalaman mana pun; `/pma/`, `/adminer/` dari root |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | jalur Drupal, Joomla, Magento, TYPO3, dan CMS lainnya |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`; `/actuator/` dari root |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` beserta arsipnya, `backup.zip`, `site.tar.gz` dan salinan editor lainnya; `/backup/`, `/backups/` dari root |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | jalur router, gateway VPN, Exchange, Tomcat, WebLogic, dan Solr |
| `php_files` | URL `.php`, `.asp`, `.aspx`, atau `.jsp` apa pun; mati secara bawaan |

Pola yang berupa kata biasa (`backups`, `adminer`, `actuator`) hanya cocok
dari root, sehingga `/settings/backups` tetap menjadi milik Anda. Situs
Python tidak menyajikan berkas `.php`, sehingga menyalakan `php_files`
biasanya aman di sana, dan menangkap setiap probe PHP yang tidak disebutkan
oleh grup lain.

## Memilih grup dan pola {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` mengembalikan grup bawaan paket tanpa grup yang
mati secara bawaan (`DefaultCatalogue.OFF`, yaitu `php_files`); sebagai
gantinya, berikan nama-nama grup yang ingin dikeluarkan. `ProbeCatalogue`
menerima grup-grup sesuai urutan pencobaannya, beserta pengecualian: jalur
yang tidak pernah dianggap probe, seperti jalur yang disajikan web server
Anda tanpa melalui aplikasi, atau yang pernah disajikan dulu (situs yang
bermigrasi dari WordPress masih mempertahankan tautan lama ke
`/wp-content/...`).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Bangun katalog satu kali saat aplikasi dimulai: katalog mengompilasi
pola-polanya pada saat itu. `probes.find(path)` menunjukkan pola mana yang
menangkap suatu jalur, sama seperti penguji yang disediakan panel PHP.
Metode ini menerima jalur sebagaimana dilihat oleh tahap, yaitu sudah
didekode dan di-resolve (`/.env`, bukan `/%2eenv`); untuk jalur permintaan
mentah, berikan `visitor.normalized_path` milik pengunjung. Pengaturan
runtime `probes.disabled_groups`, `probes.enabled_groups`,
`probes.patterns`, `probes.exceptions` serta kunci-kunci pemblokiran
menyimpan pilihan yang sama, jika Anda ingin administrator dapat
mengubahnya; lihat [Konfigurasi](configuration.md#run-time-settings).

## Menulis pola {#writing-a-pattern}

Pola ditulis dengan gaya yang sama seperti pola di katalog, tanpa regular
expression:

| Pola | Yang dicocokkan |
|---|---|
| `/wp-login.php` | Jalur tersebut persis, dari root. |
| `/wp-admin/` | Tanda `/` di akhir: jalur tersebut dan semua di bawahnya. |
| `/*.sql` | `*` mewakili karakter apa pun dalam satu segmen. |
| `**/.env` | Segmen pertama `**` cocok di kedalaman mana pun: `/.env`, `/api/.env`, dan `/django/core/.env` semuanya cocok. |

Huruf besar/kecil diabaikan. Sebuah pola membutuhkan setidaknya 3 karakter
selain `*` dan `/`, dan paling banyak 8 tanda bintang, sehingga tidak ada
pola yang bisa menangkap semua jalur; pola yang tidak memenuhi syarat
memunculkan `InvalidProbePattern`. Pola tidak boleh mengakhiri sebuah
segmen dengan titik, yang memang tidak dipertahankan oleh jalur pembanding.

Jalur dibandingkan dalam bentuk sudah didekode dan di-resolve, `\` dibaca
sebagai `/`, setiap segmen dipotong pada byte NUL dan dibersihkan dari
titik serta spasi di akhir, sehingga `/%2eenv`, `//.env`, `/x/../.env`,
`/.ENV`, dan `/.env.` semuanya menjadi `/.env`.

## Rute aplikasi Anda selalu menang {#a-route-of-your-app-always-wins}

Jalur yang disajikan aplikasi Anda tidak pernah menjadi probe, apa pun isi
polanya: aplikasi yang menyajikan `/info.php` tetap memilikinya. Berikan
rute Anda kepada `ProbeRule` sebagai `AppRoutes`, yaitu objek dengan satu
metode, `answering(visitor)`, yang mengembalikan rute yang menyajikan jalur
pengunjung atau `None`. `StaticAppRoutes` menerima daftar jalur, yang
ditulis sebagai pola:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

Atau tanyakan kepada router framework Anda. `AppRoutes` tidak boleh
memunculkan exception, dan tidak boleh menghitung rute yang menjawab jalur
apa saja (rute *catch-all* seperti `/<path:anything>`, atau fallback):
rute semacam itu akan membuat semua jalur menjadi milik Anda.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

Tahap ini hanya bertanya untuk jalur yang ditangkap sebuah pola, sehingga
router tidak dikonsultasikan pada permintaan biasa. Tanpa `routes`, hanya
pengecualian yang menentukan jalur mana yang menjadi milik Anda.

### Aplikasi single-page dan rute catch-all {#single-page-apps-and-catch-all-routes}

Aplikasi single-page, atau rute catch-all, mengarahkan semua jalur ke satu
handler, sehingga tidak ada jalur probe yang pernah menjadi "milik Anda",
dan tahap ini menolak semuanya sebelum handler dijalankan. Jika front end
Anda merutekan jalur yang tercantum dalam suatu pola (halaman `/backups`,
layar `/adminer`), tambahkan jalur itu ke pengecualian, atau matikan
grupnya; `probes.find()` memberi tahu pola mana yang menangkap suatu jalur.

## Hit yang tidak memicu pemblokiran {#hits-that-do-not-ban}

Selebihnya bekerja sama seperti
[honeypot](honeypot.md#hits-that-do-not-ban):

- Alamat internal ditolak tetapi tidak pernah diblokir.
- Pemblokiran manual tetap berlaku sebagaimana adanya.
- Klien yang mengklaim user agent crawler tepercaya (salah satu `crawlers`
  yang Anda berikan) tanpa berhasil diverifikasi diblokir paling lama
  10 menit.
- Permintaan browser yang dibuat untuk situs lain (tag `<img>` di halaman
  orang lain yang mengarah ke `/.env`) ditolak tetapi tidak diblokir
  kecuali Anda memberikan `ban_cross_site=True`; lihat
  [Memblokir permintaan yang dibuat untuk situs lain](cross-site-bans.md)
  untuk mengetahui apa saja yang ditangkap dan tidak ditangkap oleh opsi
  ini.

Pertahankan tahap ini di bawah aturan IP, aturan tersimpan, dan crawler
tepercaya; izinkan pemindai keamanan milik Anda sendiri sebelum
mengarahkannya ke situs. Halaman yang di-cache di depan aplikasi (CDN,
berkas statis yang disajikan web server) tidak pernah mencapai Python;
begitu pula probe yang sudah dijawab langsung oleh web server, seperti
`/.git/config` di bawah aturan yang menolak dotfile.

## Lihat juga {#see-also}

- [Honeypot](honeypot.md).
- [Memblokir permintaan yang dibuat untuk situs lain](cross-site-bans.md).
- [Komponen aturan](rule-components.md#try-a-request): menguji sebuah
  jalur terhadap alur inspeksi.
