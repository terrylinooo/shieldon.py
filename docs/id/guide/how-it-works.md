# Cara kerja

[Semua dokumentasi](README.md)

Halaman ini menjelaskan apa yang dilakukan Shieldon terhadap sebuah permintaan:
istilah yang digunakan, lapisan tempat ia bertahan, alur inspeksi yang dilalui
setiap permintaan, putusan yang dapat dihasilkan, aturan dan filter yang
menghasilkannya, serta pemblokiran yang menyusul. Halaman-halaman yang ditautkan
dari sini membahas setiap bagian secara lengkap.

## Istilah {#terms}

| Istilah | Arti |
|---|---|
| Tahap (*Stage*) | Satu langkah dalam alur inspeksi: berupa aturan atau filter. |
| Aturan (*Rule*) | Tahap yang memutuskan berdasarkan ciri permintaan (alamat, user agent, header, jalur). |
| Filter | Tahap yang memutuskan berdasarkan perilaku klien dari waktu ke waktu (hitungannya). |
| Komponen (*Component*) | Tahap yang dibangun dari data, bukan kode (kondisi dan sebuah aksi); lihat [Komponen aturan](rule-components.md). |
| Putusan (*Verdict*) | Keputusan suatu tahap: allow (izinkan), deny (tolak), challenge (tantangan), atau queue (antre). |
| Diblokir (*Blocked*) | Permintaan yang mendapat putusan apa pun selain allow. |
| Crawler tepercaya (*Trusted crawler*) | Crawler mesin pencari (Google, Bing, dan lainnya) yang diverifikasi melalui DNS. |
| Pemblokiran sementara (*Temporary ban*) | Pemblokiran yang dimulai ketika suatu tahap (biasanya filter) memberikan tantangan kepada pengunjung; berakhir setelah beberapa waktu, atau ketika pengunjung menyelesaikan CAPTCHA. |
| Pemblokiran permanen (*Permanent ban*) | Pemblokiran yang tidak pernah berakhir dengan sendirinya dan tidak dapat diangkat oleh CAPTCHA: pemblokiran hasil eskalasi, pemblokiran manual tanpa kedaluwarsa, atau pemblokiran yang diminta oleh tahap tanpa kedaluwarsa. Pemblokiran ini, beserta pemblokiran manual dengan kedaluwarsa, dapat didorong ke [firewall edge](edge-firewalls.md). |
| Pemblokiran manual (*Manual ban*) | Pemblokiran yang dibuat kode Anda dengan `BanIp`, dengan atau tanpa kedaluwarsa. CAPTCHA tidak dapat mengangkatnya. |
| Pemblokiran yang diminta tahap (*Stage-requested ban*) | Pemblokiran yang diminta oleh suatu tahap saat menolak permintaan, seperti milik honeypot: selama satu hari secara bawaan, atau tanpa kedaluwarsa. |

## Lapisan pertahanan {#layers}

![Lapisan Shieldon: permintaan melewati daftar blokir edge (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF) yang menjatuhkan klien yang diblokir, lalu lapisan server opsional yang menjalankan fail2ban, kemudian middleware ASGI atau WSGI aplikasi Python Anda dan alur inspeksi yang mengembalikan allow, deny 403, challenge CAPTCHA, atau queue 503; pemblokiran yang kedaluwarsa tetap berada di aplikasi, sedangkan pemblokiran permanen (melalui eskalasi, nonaktif secara bawaan) dan pemblokiran manual didorong ke edge dan dapat ditulis ke log untuk fail2ban.](../../images/layers.svg)

Shieldon bertahan secara berlapis. Dari luar ke dalam, sebuah permintaan akan bertemu dengan:

- **Edge.** Cloudflare, AWS WAF, Google Cloud Armor, atau Azure WAF, di depan
  server. Pemblokiran permanen dapat didorong ke sana, sehingga klien yang
  diblokir dijatuhkan sebelum membebani server sedikit pun. Di balik edge,
  Shieldon membaca alamat asli klien dari header edge tersebut. Lihat
  [Firewall edge](edge-firewalls.md).
- **Server** (opsional). fail2ban, di antara edge dan aplikasi. Shieldon tidak
  pernah mengubah firewall milik server, tetapi beberapa baris kode Anda
  sendiri dapat menulis setiap pemblokiran permanen ke log yang dibaca
  fail2ban, sehingga firewall server menjatuhkan klien sebelum Python berjalan.
  Ini cocok untuk satu server yang diakses langsung oleh pengunjung; di balik
  edge, server hanya melihat alamat edge. Lihat [fail2ban](fail2ban.md).
- **Aplikasi.** Middleware berjalan di depan kode Anda. Aturannya memutuskan
  berdasarkan tampilan permintaan, filternya berdasarkan perilaku klien; klien
  yang mencurigakan mendapat CAPTCHA dan pemblokiran sementara, dan klien yang
  terus membandel dapat diblokir selamanya.

## Alur inspeksi {#the-inspection-pipeline}

![Cara permintaan bergerak melalui alur inspeksi: tahap-tahap berjalan berurutan, aturan IP dan aturan tersimpan terlebih dahulu, lalu crawler tepercaya, honeypot, probe pemindai, dan aturan lainnya, kemudian filter; tahap pertama yang mengembalikan putusan menjadi penentu; allow meloloskan permintaan ke aplikasi, deny menjawab 403, challenge menampilkan CAPTCHA dan memulai pemblokiran sementara, queue menjawab 503; permintaan yang tidak diputuskan tahap mana pun akan diizinkan.](../../images/pipeline.svg)

Setiap permintaan menjadi sebuah `Visitor` (IP, user agent, header, sesi,
metode, jalur), yang dibangun oleh `VisitorFactory` dari environ WSGI atau
scope ASGI. `Firewall` menjalankannya melalui `InspectionPipeline`: tahap-tahap
yang Anda cantumkan, secara berurutan. Tahap pertama yang mengembalikan putusan
menjadi penentu; pengunjung yang melewati semua tahap akan diizinkan.

Urutan yang masuk akal untuk tahap-tahap bawaan Shieldon (`BuiltinStages.CLASSES`),
sekaligus urutan bawaan paket PHP:

| Tahap | Aktif di nilai bawaan paket PHP | Dasar keputusannya |
|---|---|---|
| `IpRule` | Ya | Daftar izin dan daftar tolak IP. |
| `RuleListRule` | Ya | Izin dan pemblokiran yang tersimpan di basis data. |
| `TrustedBotRule` | Ya | Crawler tepercaya: mesin pencari, diverifikasi melalui DNS. |
| `HoneypotRule` | Ya (tidak melakukan apa pun sampai berkas perangkap tersedia) | Permintaan ke [URL umpan](honeypot.md). |
| `ProbeRule` | Ya | Jalur yang dicoba oleh [pemindai kerentanan](scanner-probes.md). |
| `UserAgentRule` | Ya | User agent. |
| `HeaderRule` | Ya (daftarnya berawal kosong) | Header permintaan. |
| `RdnsRule` | Tidak | Nama reverse DNS klien. |
| `FrequencyFilter` | Ya | Berapa banyak permintaan yang dikirim klien. |
| `CookieFilter` | Tidak | Apakah klien menjalankan skrip [cookie JavaScript](javascript-cookie.md). |
| `RefererFilter` | Tidak | Permintaan tanpa `Referer`. |
| `MultiSessionFilter` | Tidak | Jumlah sesi per klien. |
| `SessionLimitFilter` | Tidak | Pengunjung yang online secara bersamaan. |

Di Python, alur inspeksi berisi tepat tahap-tahap yang Anda cantumkan.
Pertahankan aturan sebelum filter: IP yang diizinkan atau crawler tepercaya
akan melewati setiap tahap setelah aturannya. `OrderJudge` memeriksa sebuah
urutan dan menyebutkan kesalahan yang ditemukannya; lihat
[Komponen aturan](rule-components.md#the-order-check). Permintaan yang tidak
diputuskan oleh tahap mana pun mendapatkan `Verdict.undecided_allow()`, yaitu
izin: uji putusan dengan `verdict.is_allowed()`, jangan pernah dengan
membandingkannya dengan `Verdict.allow()`.

## Putusan {#verdicts}

| Putusan | Apa yang diterima pengunjung dari middleware |
|---|---|
| allow | Aplikasi Anda. |
| deny | Halaman 403. |
| challenge | Halaman 403 berisi [CAPTCHA](captcha.md). Menyelesaikannya akan mengangkat pemblokiran sementara pengunjung, mengulang hitungannya dari awal, dan mengembalikannya ke halaman yang diminta. |
| queue | Halaman 503 yang menyatakan situs sedang sibuk (batas online). |

`Retry-After` juga dikirim bersama halaman 403 ketika blokir memiliki akhir,
secara sengaja: pemblokiran sementara memiliki akhir, dan header inilah yang
sudah umum dibaca klien untuk "coba lagi nanti". Bagi pengunjung yang baru saja
memicu filter, nilainya adalah durasi pemblokiran sementara, bukan jendela
waktu filter.

Kode alasan internal (seperti `minutely_limit`) tidak pernah ditampilkan kecuali
Anda memberikan `DefaultPages(show_reason=True)`: berguna untuk tim dukungan,
tetapi memberi tahu scraper batas mana yang terkena. Lihat
[Konfigurasi](configuration.md#the-pages-visitors-see).

## Aturan {#rules}

**Aturan** memutuskan berdasarkan ciri permintaan:

- `IpRule`: alamat IPv4 dan IPv6 serta rentang CIDR. Daftar izin selalu menang;
  `deny_all=True` menolak semua pihak yang tidak diizinkan.
- `RuleListRule`: izin dan pemblokiran yang tersimpan di basis data (izin dan
  pemblokiran manual, pemblokiran sementara, pemblokiran yang diminta oleh
  tahap). Berikan `Escalation` kepadanya untuk mengubah pemblokiran sementara
  menjadi permanen (lihat di bawah).
- `TrustedBotRule`: Google, Bing, Yahoo, Yandex, Facebook, dan Twitter, serta
  crawler apa pun yang Anda tambahkan, diverifikasi dengan reverse dan forward
  DNS. Crawler tepercaya diizinkan; peniru yang memakai user agent mereka akan
  ditolak. Setiap hasil diingat per alamat, dan alamat baru diverifikasi dalam
  batas kuota pencarian per klien dan secara keseluruhan, sehingga banjir
  crawler palsu tidak dapat menahan seluruh worker dalam pencarian DNS.
- `HoneypotRule`: memblokir klien yang meminta URL umpan; lihat
  [Honeypot](honeypot.md).
- `ProbeRule`: menolak jalur yang dicoba pemindai kerentanan, seperti
  `/.env` atau `/wp-login.php`, dan memblokir klien yang terus mencoba; lihat
  [Probe pemindai](scanner-probes.md).
- `UserAgentRule`: potongan user agent yang ditolak, serta opsi menolak user
  agent kosong.
- `HeaderRule`: nilai header yang ditolak, dan header yang dikirim setiap
  browser yang wajib dimiliki oleh permintaan.
- `RdnsRule`: menolak nama host di bawah domain yang Anda cantumkan, serta
  opsi menolak klien tanpa nama host atau yang nama host-nya tidak meresolvasi
  kembali. Tahap ini melakukan pencarian DNS pada setiap permintaan (di-cache
  per alamat jika Anda memberinya `CachedResolver`) tanpa kuota pencarian, jadi
  gunakan hanya di balik sesuatu yang membatasinya, seperti CDN atau rate
  limit pada proxy.

[Konfigurasi](configuration.md#the-stages) mencantumkan opsi setiap aturan.

## Filter {#filters}

**Filter** menghitung apa yang dilakukan setiap klien, dan memberikan tantangan
kepada klien yang melampaui batas:

- `FrequencyFilter`: permintaan per detik, menit, jam, dan hari (`None`,
  nilai bawaannya, menonaktifkan satu batas).
- `CookieFilter`: cookie yang disetel oleh JavaScript; lihat
  [Cookie JavaScript](javascript-cookie.md).
- `RefererFilter`: permintaan tanpa `Referer`.
- `MultiSessionFilter`: sesi berbeda per klien. Berikan fungsi `session_id`
  kepada middleware; lihat [Middleware dan framework](middleware.md#sessions).
- `SessionLimitFilter`: pengunjung yang online secara bersamaan. Alih-alih
  tantangan, pengunjung yang melampaui batas akan diantrekan (503). Pengunjung
  dihitung berdasarkan sesi, sehingga bot yang membuang cookie sesinya akan
  mengambil kursi baru di setiap permintaan: pertahankan filter frekuensi di
  depannya.

Satu klien adalah satu alamat IPv4 atau satu jaringan IPv6 (`/64` secara
bawaan, `ipv6_prefix`). Hitungannya disimpan di penyimpanan penghitung, yang
harus dipakai bersama oleh setiap worker: `SqlCounterStore`, atau
`CacheCounterStore` di atas cache milik Anda sendiri. Lihat
[Penyimpanan](storage.md#counter-stores).

## Pemblokiran {#bans}

- **Pemblokiran sementara.** Berikan `TemporaryBans` kepada `Firewall`, maka
  pengunjung yang diberi tantangan oleh suatu tahap (biasanya filter) akan
  diblokir selama `seconds` (satu jam) dan melihat CAPTCHA pada setiap
  permintaan sampai mereka menyelesaikannya atau pemblokirannya berakhir. Tanpa
  itu, tantangan hanya berlangsung selama jendela waktu yang terpicu.
- **Eskalasi** (nonaktif kecuali Anda memberikan `Escalation` kepada
  `RuleListRule`). Pengunjung yang diblokir tetapi terus mengirim permintaan
  secara beruntun dalam waktu singkat akan diblokir selamanya: `attempts` (10)
  permintaan, masing-masing paling lama `within` (5) detik setelah permintaan
  sebelumnya; jeda lebih lama dari `reset_after` (1.800) detik mengulang
  hitungan dari awal. Fitur ini memakan satu penulisan basis data per
  permintaan dari pengunjung yang diblokir. Gunakan dengan hati-hati:
  pemblokiran permanen tidak pernah kedaluwarsa, dan pengguna sungguhan juga
  bisa memicunya (seseorang yang memuat ulang halaman tantangan, aplikasi
  single-page yang mengirim beberapa permintaan per tampilan, banyak pengguna
  di balik satu IP bersama, crawler media sosial yang mengambil tautan
  berkali-kali). Jawaban atas CAPTCHA tidak dihitung: middleware menerima
  formulir tantangan tanpa memeriksanya.
- **Pemblokiran manual** dibuat dengan `BanIp` dan diangkat dengan `UnbanIp`;
  lihat [Pemblokiran, izin, dan pembersihan](actions.md). CAPTCHA tidak dapat
  mengangkatnya.
- **Pemblokiran yang diminta tahap.** [Honeypot](honeypot.md) dan
  [probe pemindai](scanner-probes.md) memblokir klien secara langsung, selama
  satu hari secara bawaan, melalui `RequestedBans` yang Anda berikan kepada
  `Firewall`; [tahap buatan Anda sendiri](extending.md#asking-for-a-ban) juga
  dapat melakukannya.

```python
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
        # ...
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Pemblokiran dibaca oleh `RuleListRule`. Tanpa tahap ini di alur inspeksi,
pemblokiran sementara tetap tersimpan tetapi tidak ada yang menindaklanjutinya,
jadi jangan sertakan `TemporaryBans` juga. Pemblokiran permanen dapat didorong
ke [firewall edge](edge-firewalls.md) dan ke [fail2ban](fail2ban.md).

## Lihat juga {#see-also}

- [Komponen aturan](rule-components.md): mengurutkan tahap, mengaktifkan/menonaktifkannya,
  dan membangun tahap Anda sendiri dari data.
- [Konfigurasi](configuration.md): setiap opsi aturan, filter, dan pemblokiran.
- [Batasan yang diketahui](known-limitations.md).
