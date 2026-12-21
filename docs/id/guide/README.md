# Dokumentasi Shieldon for Python

Panduan untuk memasang, mengonfigurasi, dan menjalankan Shieldon for Python,
firewall aplikasi web untuk aplikasi web Python apa pun, dengan middleware ASGI
dan WSGI. Mulailah dengan [Instalasi](installation.md) dan
[Cara kerja](how-it-works.md); halaman lainnya dapat dibaca dalam urutan apa pun.
Halaman depan proyek ini adalah [README](../../../README.md).

Paket ini adalah port dari Core [Shieldon](https://github.com/terrylinooo/shieldon)
3.x, paket PHP-nya, dengan aturan deteksi, nilai bawaan, tabel tersimpan, dan
format data yang sama. Halaman Laravel milik paket PHP (panel admin, REST API,
server MCP, perintah Artisan) tidak memiliki padanan di Python: di sini Anda
merangkai firewall di dalam kode, dan mengubahnya saat berjalan dengan
[aksi](actions.md) serta [pengaturan run-time](configuration.md#run-time-settings).

## Memulai {#getting-started}

| Dokumen | Isi |
|---|---|
| [Instalasi](installation.md) | Persyaratan, paket, tabel, membangun firewall, alamat klien di balik CDN atau load balancer, pembersihan terjadwal, memperbarui Shieldon. |
| [Cara kerja](how-it-works.md) | Istilah, lapisan, alur inspeksi, putusan, aturan, filter, dan pemblokiran. |
| [Konfigurasi](configuration.md) | Opsi setiap tahap, pengaturan run-time, dan halaman yang dilihat pengunjung. |
| [Middleware dan framework](middleware.md) | Apa yang dijawab middleware ASGI dan WSGI, serta resep untuk Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic, dan aiohttp. |

## Perlindungan {#protection}

| Dokumen | Isi |
|---|---|
| [Komponen aturan](rule-components.md) | Mengurutkan dan mengaktifkan/menonaktifkan tahap, pemeriksaan urutan, komponen yang dibangun dari data, mencoba sebuah permintaan. |
| [Honeypot](honeypot.md) | URL umpan yang tersembunyi di JavaScript Anda dan memblokir siapa pun yang memintanya. |
| [Probe pemindai](scanner-probes.md) | Menolak jalur yang dicoba pemindai kerentanan, dan memblokir mereka yang terus mencoba. |
| [Memblokir permintaan untuk situs lain](cross-site-bans.md) | Mengapa permintaan yang dibuat browser untuk situs lain tidak diblokir secara bawaan, dan sakelar yang membuatnya diblokir. |
| [Cookie JavaScript](javascript-cookie.md) | Memberi tantangan kepada klien yang tidak menjalankan JavaScript, dan menjaga klien AJAX serta API tetap berfungsi. |
| [Driver CAPTCHA](captcha.md) | Gambar, proof of work, teka-teki geser, reCAPTCHA, dan Turnstile: apa yang dibuktikan dan berapa biaya masing-masing. |

## Operasi {#operations}

| Dokumen | Isi |
|---|---|
| [Pemblokiran, izin, dan pembersihan](actions.md) | Memblokir dan mengizinkan alamat dari kode Anda, serta membersihkan apa yang sudah kedaluwarsa. |
| [Penyimpanan](storage.md) | Penyimpanan SQL di SQLite, MySQL, MariaDB, atau PostgreSQL, penyimpanan penghitung, dan tabel-tabelnya. |
| [Peringatan](alerts.md) | Peringatan pemblokiran di Slack, Discord, dan Telegram, serta perlindungan banjir notifikasi. |
| [Firewall edge](edge-firewalls.md) | Mendorong pemblokiran permanen ke Cloudflare, AWS WAF, Google Cloud Armor, atau Azure WAF, dan membaca alamat klien di balik edge. |
| [Pemblokiran di server dengan fail2ban](fail2ban.md) | Menjatuhkan alamat yang diblokir pada satu server yang diakses langsung. |
| [Berjalan di beberapa server](several-servers.md) | State apa yang disimpan di mana, dan apa yang harus dibagikan oleh setiap server. |
| [Batasan yang diketahui](known-limitations.md) | Kompromi yang perlu Anda ketahui. |

## Memperluas {#extending}

| Dokumen | Isi |
|---|---|
| [Memperluas Shieldon](extending.md) | Tahap, driver CAPTCHA, penyimpanan, dan pengaturan buatan Anda sendiri. |

## Untuk kontributor {#for-contributors}

[PORTING.md](../../../PORTING.md) menjelaskan bagaimana port ini mengikuti kode
sumber PHP, dan mencantumkan setiap perbedaan yang disengaja.
[CHANGELOG.md](../../../CHANGELOG.md) mencantumkan perubahan untuk setiap rilis.
