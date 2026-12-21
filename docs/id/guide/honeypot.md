# Honeypot

[Semua dokumentasi](README.md)

Pemindai mengekstrak endpoint API dari skrip suatu situs lalu mencobanya.
Honeypot memberi mereka umpan untuk ditemukan: URL umpan yang tampak
seperti endpoint pembayaran, pesanan, dan akun, disembunyikan di dalam
JavaScript hasil build Anda, yang tidak akan pernah diminta oleh manusia.
Halaman ini membahas apa yang terjadi ketika salah satunya diminta,
permintaan yang ditolak tanpa pemblokiran, cara menyiapkan perangkap, dan
cara menjaganya tetap bekerja.

![Honeypot: TrapGenerator menulis jalur umpan ke shieldon-honeypot.json; proses build front end Anda menuliskannya ke dalam JavaScript hasil build; pemindai yang meminta umpan mencapai middleware lalu ditolak dan diblokir, sementara permintaan browser lintas situs ditolak tetapi tidak diblokir secara bawaan.](../../images/honeypot.svg)

## Apa yang dilakukan perangkap {#what-a-trap-does}

Permintaan ke sebuah perangkap, dengan metode apa pun, ditolak dan
alamatnya diblokir selama `ban_seconds` (satu hari; `None` berarti
selamanya, yang juga mendorongnya ke [edge firewall](edge-firewalls.md);
pemblokiran yang kedaluwarsa tetap berada di aplikasi). Peristiwa ini
mendapat alasan `honeypot`, dan memicu [peringatan](alerts.md) sebagai
`honeypot_ban`. Tahap ini hanya meminta pemblokiran: berikan
`RequestedBans` kepada `Firewall` untuk menyimpannya.

## Hit yang tidak memicu pemblokiran {#hits-that-do-not-ban}

Beberapa hit ditolak tanpa memicu pemblokiran, agar tidak ada yang bisa
membalikkan honeypot untuk menjebak pengunjung Anda sendiri:

- Permintaan browser yang bukan berasal dari fetch skrip situs sendiri:
  hanya `Sec-Fetch-Site` bernilai `same-origin` (atau `none`),
  `Sec-Fetch-Dest` bernilai `empty`, `Sec-Fetch-Mode` bernilai `cors`
  (atau `same-origin`), dan tanpa `Sec-Purpose` yang diblokir. Tag `<img>`
  di situs lain yang mengarah ke perangkap, tautan ke sana, serta
  `<a ping>` atau `<link rel=prefetch>` dalam HTML yang diposting pengguna
  Anda tidak akan memblokir siapa pun. Permintaan tanpa satu pun header
  tersebut (pemindai, skrip, klien baris perintah) tetap diblokir, kecuali
  jika mengirimkan `Sec-Purpose` (prefetch atau prerender).

  Header tersebut adalah klaim dari klien: pemindai yang mengirim
  `Sec-Fetch-Site: cross-site` pada setiap permintaan akan lolos dari
  pemblokiran. Setiap permintaannya ke perangkap tetap ditolak, tetapi
  alamatnya tidak diblokir untuk bagian situs lainnya. Untuk tetap
  memblokirnya, berikan `ban_cross_site=True`: permintaan yang menyatakan
  `Sec-Fetch-Site: cross-site` atau `same-site` kemudian akan tetap memicu
  pemblokiran apa pun nilai header lainnya. Konsekuensinya adalah serangan
  yang dicegah oleh setelan bawaan: halaman apa pun yang dibuka pengunjung
  Anda dapat menaruh perangkap di dalam `<img>` dan membuat mereka
  terblokir. Perangkap disembunyikan di skrip Anda, sehingga halaman
  tersebut harus membaca bundle Anda untuk menemukannya; lihat
  [Memblokir permintaan yang dibuat untuk situs lain](cross-site-bans.md).
- Alamat internal (loopback, privat, CGNAT). Di balik proxy yang tidak
  dipercayai oleh `VisitorFactory`, semua klien tampak sebagai proxy;
  memblokirnya akan memblokir semua orang. Percayakan proxy Anda terlebih
  dahulu; lihat
  [Instalasi](installation.md#behind-a-cdn-or-a-load-balancer).

## Penyiapan {#setting-it-up}

1. Buat berkas perangkap satu kali dan commit bersama aplikasi:

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   Kode ini menulis jalur seperti `/api/v2/payments/paypal/capture/8f3a1c`
   atau `/billing/invoices/2210984/pdf`, masing-masing dengan sebuah nama
   (`paymentsPaypalCapture`). `allowed` menentukan apakah suatu jalur boleh
   dipakai: tolak jalur yang dilayani aplikasi Anda, dan generator akan
   membuat jalur lain.

2. Masukkan jalur-jalur tersebut ke dalam JavaScript hasil build Anda, di
   tempat yang diperiksa pemindai dan tidak pernah dipanggil oleh halaman
   mana pun. Berkasnya berupa JSON biasa; baca berkas itu dalam proses
   build Anda dan tulis sebuah modul yang diimpor oleh bundle Anda,
   misalnya peta endpoint:

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   Impor modul tersebut dari skrip yang dimuat halaman Anda (dan rujuk
   modul itu, agar bundler tetap menyertakannya), sebagai string yang akan
   dianggap endpoint oleh pemindai mana pun yang membaca skrip tersebut.
   Kode itu tidak pernah dipanggil: tidak mengirim permintaan apa pun.

3. Letakkan `HoneypotRule` di alur inspeksi di bawah aturan IP dan aturan
   tersimpan, dan berikan `RequestedBans` kepada `Firewall`:

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. Deploy bersama berkas perangkapnya. Middleware melihat setiap
   permintaan, sehingga perangkap selalu mencapai tahap ini apa pun rute
   Anda; tidak diperlukan rute. Pada [beberapa server](several-servers.md),
   berkas ini dikirim bersama setiap deploy, seperti halnya kode.

## Mengelola perangkap {#managing-the-traps}

Gunakan satu `TrapFile` untuk setiap proses: objek ini membaca berkas satu
kali dan menyimpan hasil bacaannya selama berkas tidak berubah, sehingga
setiap permintaan hanya memakan satu `stat()`. `traps.problem()`
menjelaskan mengapa sebuah berkas tidak dapat dipakai (tidak ada, tidak
dapat dibaca, bukan kumpulan perangkap yang valid); `traps.load()` tidak
pernah memunculkan exception, dan tanpa perangkap tahap ini meloloskan
semua orang.

Untuk merotasi perangkap, tulis berkas baru, bangun ulang front end, dan
deploy keduanya bersamaan. Tahap ini membaca berkas baru pada permintaan
berikutnya. Sebuah permintaan cocok dengan perangkap apa pun huruf besar
kecil dan metodenya, dengan query string dan tanda `/` di akhir diabaikan.

## Posisinya dalam urutan {#where-it-sits-in-the-order}

Pertahankan `HoneypotRule` di bawah aturan IP, aturan tersimpan, dan
crawler tepercaya ([pengecekan urutan](rule-components.md#the-order-check)
akan memperingatkan jika tidak): alamat yang diizinkan dan crawler
tepercaya, yang merender skrip dan mungkin mengikuti URL yang
ditemukannya, akan melewatinya.

Klien yang mengklaim user agent crawler (salah satu `crawlers` yang Anda
berikan) namun gagal diverifikasi oleh tahap crawler tepercaya (kuota
pencariannya habis, atau DNS gagal) diblokir paling lama 10 menit; tanpa
tahap tersebut di atasnya, tidak ada yang memeriksa klaim itu, jadi
biarkan `crawlers` kosong agar klien tersebut diblokir seperti biasa.
Pengunjung yang sudah berada dalam pemblokiran sementara akan menerima
halaman tantangan pada jalur perangkap, sebagaimana di halaman mana pun:
pemblokiran baru berlaku setelah pemblokiran sementara. Izinkan sistem
pemantau dan pemindai keamanan milik Anda sendiri sebelum mengarahkannya
ke situs.

## Lihat juga {#see-also}

- [Probe pemindai](scanner-probes.md): tahap lain yang memblokir
  berdasarkan URL yang tidak pernah diminta pengunjung.
- [Memblokir permintaan yang dibuat untuk situs lain](cross-site-bans.md).
