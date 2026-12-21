# Batasan yang diketahui

[Semua dokumentasi](README.md)

Hal-hal yang tidak dilakukan Shieldon for Python, atau dilakukan dengan
kompromi yang perlu Anda ketahui sebelum mengandalkannya.

- **Pemblokiran berlaku per alamat, hitungan berlaku per jaringan.**
  Pemblokiran sementara dan eskalasi berlaku per alamat IP, sedangkan filter
  menghitung klien IPv6 per `/64` (`ipv6_prefix`). Klien yang merotasi alamat
  di dalam `/64`-nya akan langsung memicu filter lagi, karena hitungannya
  dipakai bersama, tetapi setiap alamat baru mendapat pemblokirannya sendiri.
  Mengikat pemblokiran pada jaringan juga akan memblokir semua orang yang
  berbagi jaringan itu, dan pemblokiran permanen pada `/64` terlalu tumpul
  untuk dijadikan bawaan.
- **Firewall menerapkan fail-closed.** Jika basis data mati, permintaan yang
  melewati middleware akan gagal alih-alih lolos tanpa diperiksa (lihat
  [Instalasi](installation.md#create-the-tables)).
- **Inti (core) bersifat sinkron.** Penyimpanan dan pencarian DNS bersifat blocking.
  Middleware ASGI menjalankan firewall di sebuah worker thread
  (`asyncio.to_thread`), sehingga event loop tidak pernah menunggu, tetapi
  setiap permintaan memakai satu thread dari executor bawaan selama sedang
  diperiksa.
- **Pencarian DNS memblokir worker.** Aturan crawler tepercaya dan rDNS memblokir
  sebuah thread hingga resolver menjawab. Crawler tepercaya membatasi jumlah
  pencariannya; jaga agar timeout resolver tetap singkat (misalnya
  `options timeout:1 attempts:1` di `/etc/resolv.conf`, atau gunakan resolver
  caching lokal), dan berikan `CachedResolver` kepada `RdnsRule`.
- **Upsert MySQL menggunakan `VALUES(column)`**, yang sudah usang sejak MySQL
  8.0.20 tetapi masih didukung, agar MariaDB dan MySQL 5.7 tetap berjalan.
- **Tidak ada panel admin, REST API, maupun server MCP.** Semua itu adalah
  integrasi Laravel milik paket PHP. Port Python menyertakan aksi, query, dan
  pemeriksaan yang menjadi landasannya (`BanIp`, `UpdateSettings`,
  `ArrangePipeline`, `OrderJudge`, `PipelineTrial`, `Dashboard`), untuk
  halaman admin buatan Anda sendiri.
- **Tidak ada pembatasan laju (rate limit) pada formulir tantangan.**
  Middleware tidak dapat menambahkan throttle di depan `/shieldon/challenge`
  seperti yang dilakukan rute milik paket PHP; pasang throttle di proxy Anda
  (lihat [Driver CAPTCHA](captcha.md#the-challenge-form)).
- **Komponen** tidak dapat membaca query string maupun body (`Visitor` tidak
  menyimpan keduanya).
- **Shieldon tidak pernah mengubah firewall milik server sendiri.** Aplikasi
  web Anda tidak boleh berjalan sebagai root, sehingga nftables dan iptables
  sengaja dibiarkan apa adanya. Untuk menjatuhkan klien yang diblokir sebelum
  Python berjalan, gunakan [firewall edge](edge-firewalls.md), atau
  [fail2ban](fail2ban.md) pada satu server yang diakses langsung.

## Lihat juga {#see-also}

- [PORTING.md](../../../PORTING.md): setiap perbedaan yang disengaja dari paket
  PHP.
- [CHANGELOG.md](../../../CHANGELOG.md).
