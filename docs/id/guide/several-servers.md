# Berjalan di beberapa server

[Semua dokumentasi](README.md)

Shieldon berjalan sama baiknya pada satu server maupun pada beberapa server
aplikasi, VM, atau kontainer di balik load balancer, dan di masing-masing
server pada sebanyak apa pun proses worker dan thread yang dijalankan server
Anda, asalkan semuanya berbagi state di bawah ini. Halaman ini mencantumkan
state mana disimpan di mana, apa yang wajib dibagi bersama, apa yang rusak jika
tidak demikian, serta cara menjalankan job terjadwal dan trusted proxy di
beberapa server.

## Ringkasan singkat {#in-short}

Di balik load balancer, setiap server (dan setiap proses worker di satu
server) wajib berbagi satu basis data untuk aturan, log, dan pengaturan, satu
penyimpanan penghitung, dan secret CAPTCHA yang sama. Jika tidak, masing-masing
menghitung sendiri-sendiri dan klien yang menyebar permintaannya ke semuanya
dapat lolos di bawah batas. Jalankan job terjadwal (pembersihan, sinkronisasi
edge) di satu server.

## Lokasi penyimpanan setiap state {#what-state-lives-where}

| State | Lokasi | Dibagi melalui |
|---|---|---|
| Aturan (pemblokiran, izin, pemblokiran sementara beserta percobaan eskalasinya) | basis data, `shieldon_rules` (`SqlRuleRepository`) | basis data |
| Log, jika Anda menulisnya | basis data, `shieldon_logs` (`SqlLogRepository`) | basis data |
| Pengaturan runtime, urutan alur inspeksi, dan sakelar | basis data, `shieldon_settings` (`SqlSettingsRepository`) | basis data; setiap proses membacanya saat membangun tahap-tahapnya |
| State sinkronisasi edge (proses terakhir, entri yang ditahan) | basis data, `shieldon_edge_syncs`, `shieldon_edge_entries` | basis data |
| Penghitung filter (frekuensi, cookie, referer, multi-sesi), probe pemindai yang dihitung sebelum blokir, pool batas sesi, token CAPTCHA terpakai, batas kesalahan slider, kuota pencarian dan hasil yang diingat untuk crawler tepercaya, pembatas peringatan | penyimpanan penghitung (`SqlCounterStore` atau `CacheCounterStore`) | penyimpanan penghitung |
| Jawaban DNS untuk aturan rDNS | cache yang Anda berikan ke `CachedResolver` | tidak perlu: cache per server hanya melakukan pencarian ulang |
| ID sesi (filter multi-sesi dan batas sesi menghitung berdasarkannya) | cookie sesi pengunjung, dibaca oleh fungsi `session_id` Anda | kunci penandatanganan sesi milik framework Anda, sama di setiap server |
| Token CAPTCHA | formulir pengunjung, ditandatangani dengan `secret` milik driver | secret yang sama di setiap server |
| Salinan latar belakang slider yang diperkecil | `cache_directory`, di disk masing-masing server | tidak perlu: tiap server mendekode gambar sekali |
| Berkas perangkap honeypot | berkas yang Anda berikan ke `TrapFile`, di-commit bersama aplikasi | deploy: tiap server mendapat berkas yang sama |
| Rentang edge, jika diperbarui | direktori yang Anda berikan ke `EdgeRanges.load()` | perbarui di setiap server, atau simpan direktorinya di penyimpanan bersama |

CAPTCHA gambar, proof of work, dan slider tidak menyimpan apa pun di sesi:
tokennya ditandatangani untuk IP pengunjung dan ditandai terpakai di penyimpanan
penghitung, sehingga token yang diterbitkan satu server hanya diterima oleh server
lain jika setiap server memiliki `secret` yang sama dan penyimpanan penghitung
yang sama. reCAPTCHA dan Turnstile diverifikasi langsung ke penyedianya.

Menggambar CAPTCHA memakan CPU pada setiap halaman tantangan: CAPTCHA gambar
dan slider menggambar PNG-nya dengan Python murni, masing-masing beberapa
milidetik; proof of work tidak membebani server, bebannya berada di browser.

## Apa yang wajib dibagi bersama {#what-must-be-shared}

- **Satu basis data** untuk setiap server. Jalankan `SqlSchema(db).create()`
  satu kali per deploy.
- **Satu penyimpanan penghitung**: `SqlCounterStore` pada basis data yang sama
  (atomik), atau `CacheCounterStore` pada cache yang dapat dijangkau setiap
  server, seperti Redis (baca-lalu-tulis, sehingga permintaan bersamaan dapat
  kehilangan satu hitungan). Penyimpanan di dalam proses (`InMemoryCounterStore`)
  hanya menghitung di satu proses worker: dengan empat worker, klien
  mendapatkan empat kali lipat batas.
- **Secret CAPTCHA yang sama** di setiap server, serta kunci penandatanganan
  sesi yang sama untuk filter sesi. Filter sesi menghitung berdasarkan ID sesi
  di cookie pengunjung, bukan isi sesinya, sehingga filter ini memerlukan
  penyimpanan penghitung bersama dan satu kunci penandatanganan, bukan backend sesi
  bersama atau sticky session.

## Apa yang rusak jika tidak demikian {#what-breaks-when-it-is-not}

- **Penyimpanan penghitung per proses atau per server.** Masing-masing menghitung
  sendiri-sendiri. Penyerang yang menyebar permintaan ke N worker mengirim N
  kali batas sebelum filter terpicu; token CAPTCHA yang sudah dipakai di satu
  worker diterima lagi di worker lain, dan masing-masing menghabiskan kuota
  pencarian crawler tepercayanya sendiri.
- **Pengaturan dibaca sekali saat start-up.** Perubahan yang disimpan dengan
  `UpdateSettings` langsung menjangkau proses yang membuatnya (melalui
  `SettingsUpdated`), dan proses lain saat berikutnya membangun tahap-tahapnya;
  lihat [Menerapkan perubahan tanpa restart](configuration.md#applying-changes-without-a-restart).
- **Dua sinkronisasi edge bersamaan.** Sinkronisasi tetap akan selaras pada
  akhirnya, tetapi beberapa penyedia menolak perubahan bersamaan (Cloudflare
  hanya mengizinkan satu operasi massal dalam satu waktu; AWS WAF dan Azure
  memeriksa lock token). Jalankan di satu server, atau pegang kunci milik Anda
  sendiri di sekitarnya.
- **Secret CAPTCHA berbeda di setiap server.** Token yang ditandatangani di
  satu server ditolak di server lain, dan pengunjung melihat "the check
  failed".

## Penjadwalan {#scheduling}

Jalankan job terjadwal dari cron, timer systemd, atau penjadwal milik task
queue Anda, di satu server:

| Job | Seberapa sering |
|---|---|
| `PruneExpired(...)(log_days=30)` dan `counters.prune()` | Harian. Lihat [Pembersihan](actions.md#the-clean-up). |
| Sinkronisasi edge (`EdgeSync.run()` atau `SyncEdge`) | Setiap beberapa menit. Lihat [Firewall edge](edge-firewalls.md#setting-it-up). |
| `alerts.flush()`, dengan pembatas | Minimal sekali per jendela pembatas. Lihat [Peringatan](alerts.md#how-alerts-are-sent). |
| Memperbarui rentang edge (`EdgeRanges.write()`) | Mingguan, di setiap server atau ke penyimpanan bersama. |

## Trusted proxy di balik load balancer dan edge {#trusted-proxies-behind-a-load-balancer-and-an-edge}

Alamat klien harus tetap utuh melewati setiap hop:

- **Hanya load balancer.** Cantumkan alamat atau subnet-nya di
  `VisitorFactory(trusted_proxies=[...])`.
- **Edge (Cloudflare, CloudFront, Google, Azure Front Door) di depan load
  balancer.** Gunakan `VisitorFactory.for_edge(edge, proxies=[...])` dengan
  subnet load balancer di `proxies`: Shieldon lalu mempercayai rentang edge
  serta load balancer Anda, dan menelusuri `X-Forwarded-For` dari kanan
  melewati keduanya. Lihat
  [Firewall edge](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- Konfigurasikan juga penanganan proxy pada framework Anda untuk sisa
  aplikasi, dan buat server hanya dapat dijangkau melalui load balancer, jika
  tidak klien dapat terhubung langsung dan menaruh alamat apa pun sesukanya di
  header.
- Cantumkan alamat server, load balancer, dan NAT gateway di daftar izin IP
  serta di `never_block` milik sinkronisasi edge, sehingga tidak pernah
  diblokir maupun dikirim ke edge.

## Lihat juga {#see-also}

- [Instalasi](installation.md).
- [Penyimpanan](storage.md).
