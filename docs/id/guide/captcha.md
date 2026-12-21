# Driver CAPTCHA

[Semua dokumentasi](README.md)

Pengunjung yang ditantang akan melihat halaman berisi CAPTCHA.
Menyelesaikannya akan mencabut pemblokiran sementara mereka dan mengulang
hitungan filter dari awal, sehingga permintaan berikutnya dapat lewat. Halaman
ini membandingkan driver yang tersedia, menjelaskan cara driver yang di-host
sendiri menyimpan tokennya, serta membahas proof of work dan teka-teki slider
secara rinci: apa yang dibuktikan masing-masing, apa yang tidak dapat
dihentikannya, dan berapa biayanya.

## Memilih driver {#choosing-a-driver}

Berikan kepada `Guard` driver yang harus diselesaikan pengunjung yang
ditantang, beserta `ResolveChallenge` yang memeriksa jawabannya:

| Driver | Yang dilakukan pengunjung | Pihak ketiga |
|---|---|---|
| `ImageCaptcha` | Mengetik karakter dari sebuah gambar. | Tidak ada. |
| `ProofOfWorkCaptcha` | Tidak ada: browser bekerja sejenak lalu mengirimkan formulirnya sendiri. | Tidak ada. |
| `SliderCaptcha` | Menyeret potongan puzzle ke celah pada sebuah gambar (atau menggunakan tombol panah). | Tidak ada. |
| `ReCaptcha`, `ReCaptchaV3` | Mencentang kotak centang Google, atau tidak melakukan apa-apa (v3 memberi skor di latar belakang). | Google. |
| `Turnstile` | Biasanya tidak ada; Cloudflare yang memutuskan. | Cloudflare. |

```python
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

secret = config.CAPTCHA_SECRET  # at least 16 bytes: secrets.token_urlsafe(32)

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")

# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
poster = UrllibFormPoster(UrllibClient(timeout=5))
captcha = ReCaptcha(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY)
captcha = ReCaptchaV3(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY, min_score=0.5)
captcha = Turnstile(poster, config.TURNSTILE_SITE_KEY, config.TURNSTILE_SECRET_KEY)

guard = Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
```

- Driver gambar dan slider menggambar gambarnya dengan encoder PNG kecil dari
  pustaka standar; tidak ada yang perlu dipasang.
- Pada `ReCaptchaV3`, pengunjung yang mendapat skor di bawah `min_score` (0.5)
  tidak memiliki puzzle cadangan dan akan terus melihat pesan "the check
  failed" hingga masa blokir berakhir, jadi jangan mengandalkannya sendirian
  untuk halaman yang wajib bisa diakses orang.
- Skrip milik penyedia harus diizinkan oleh Content-Security-Policy Anda;
  teruskan nonce Anda di `FormOptions` yang dikembalikan oleh
  `Guard(form_options=...)` (lihat
  [Konfigurasi](configuration.md#the-pages-visitors-see)).
- Untuk menambahkan driver milik Anda sendiri, lihat
  [Memperluas Shieldon](extending.md#your-own-captcha).

## Formulir tantangan {#the-challenge-form}

Formulir dari middleware dikirim ke `/shieldon/challenge` (di bawah titik
pemasangan aplikasi; `Guard(challenge_path=...)` mengubahnya) dengan halaman
tujuan kembali di kolom `return`, lalu mengarahkan pengunjung ke sana setelah
tantangan terselesaikan. Middleware menjawab POST tersebut sendiri tanpa
menginspeksinya, seperti yang dilakukan rute tantangan paket PHP, sehingga
sebuah jawaban tidak pernah dihitung untuk memberatkan pengunjung (oleh filter
maupun eskalasi) dan tidak pernah dicatat sebagai kunjungan yang diblokir.
Formulir ini tidak memerlukan sesi maupun token CSRF: ia hanya bertindak untuk
IP yang meminta, dan hanya setelah CAPTCHA diselesaikan.

Setiap jawaban membebani server dengan satu pemeriksaan; token driver yang
di-host sendiri berlaku untuk satu kali percobaan, dan batas kesalahan slider
(di bawah) menahan klien setelah beberapa jawaban salah. Paket PHP membatasi
rute tantangannya hingga 10 jawaban per menit; middleware tidak dapat
melakukannya, jadi untuk membatasi seberapa sering sebuah klien boleh
menjawab, pasang rate limit untuk permintaan POST ke jalur tantangan di proxy
Anda (misalnya `limit_req` milik nginx).

## Token yang di-host sendiri {#self-hosted-tokens}

Ketiga driver yang di-host sendiri tidak menyimpan sesi: formulir membawa token
yang terikat ke IP pengunjung, berlaku untuk satu kali percobaan, dan ditandai
terpakai di penyimpanan penghitung (counter store). Token ini ditandatangani
dengan `secret` yang Anda berikan kepada driver, minimal 16 byte, dan disimpan
di server. Pada beberapa server, masing-masing server memerlukan secret yang
sama dan penyimpanan penghitung yang sama; lihat
[Berjalan di beberapa server](several-servers.md).

## Proof of work {#proof-of-work}

Proof of work (`ProofOfWorkCaptcha`) bekerja dengan prinsip yang mirip dengan
[ALTCHA](https://altcha.org/): halaman mempublikasikan hash SHA-256 dari
sebuah salt acak dan angka rahasia, lalu skrip di browser mencoba berbagai
angka sampai menemukannya, kemudian mengirimkan formulir; server memeriksa
jawabannya dengan satu kali hash. Skrip disematkan langsung di dalam halaman,
termasuk pada halaman HTTP; tidak ada berkas eksternal, cookie, atau pelacakan.

- Yang dibuktikannya adalah bahwa klien menjalankan JavaScript; membakar CPU
  bukanlah tujuannya. Pemecah otomatis berbasis skrip (pencarian yang sama
  dalam kode native) hanya butuh beberapa milidetik per token, dan
  menyelesaikannya akan mencabut tantangan serta mengulang hitungan filter,
  sehingga klien semacam itu hanya tertahan oleh rate limit pada jawaban;
  eskalasi juga tidak menangkapnya. Untuk menghentikan scraper, gunakan
  `ImageCaptcha`, `Turnstile`, atau `ReCaptcha`.
- `max_number` mengatur tingkat kesulitannya, yaitu jumlah angka maksimum yang
  dicoba browser (1.000 hingga 10.000.000). Kasus terburuk pada nilai bawaan
  250.000: sekitar 0,3 detik di Chrome desktop, 1 hingga 1,5 detik di ponsel
  kelas menengah, dan sekitar 3 detik di ponsel kelas bawah yang lama;
  rata-ratanya adalah separuh dari waktu tersebut. Menggandakan `max_number`
  akan menggandakan semua waktu tersebut.
- Jika memakai Content-Security-Policy, teruskan nonce-nya di `FormOptions`
  atau skrip akan diblokir. CAPTCHA gambar tidak memerlukan skrip.
- Setelah percobaan gagal, halaman menunggu pengunjung menekan tombol alih-alih
  mengirim formulir sendiri.

## Teka-teki slider {#slider-puzzle}

Teka-teki slider (`SliderCaptcha`) mengikuti interaksi
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha): celah
berbentuk potongan puzzle dipotong dari sebuah gambar, dan pengunjung menyeret
potongan tersebut ke celahnya dengan mouse, jari, atau pena, atau
menggerakkannya dengan tombol panah lalu menekan Enter atau tombol kirim.
Melepaskan tarikan akan mengunci pegangan dan mengirimkan formulir sesaat
kemudian; tidak ada tanda lulus sebelum server memeriksanya.

### Yang tidak dihentikan oleh slider {#what-it-does-not-stop}

Keunggulannya dibanding CAPTCHA gambar hanyalah kemudahan penggunaan di layar
sentuh, tidak lebih:

- **Tebakan buta.** Skrip yang sama sekali tidak melihat gambar dan langsung
  mengirimkan sembarang nilai x dalam jangkauan akan berhasil pada
  (2 x tolerance + 1) / jumlah posisi dari percobaannya: sekitar 5% pada nilai
  bawaan. Driver menolak pengaturan di atas 6% (`MAX_BLIND_RATE`). Setiap
  keberhasilan mencabut tantangan dan mengulang hitungan dari awal.
- **Menemukan celah.** Celah terlihat jelas pada gambar. Bayangan celah berubah
  di setiap render, yang menggagalkan perbandingan kelipatan tetap; namun
  template matching, deteksi tepi, atau model visi masih dapat menemukannya.
  Umpan yang lebih samar dengan bentuk lain mungkin dipotong di sebelah
  kanannya: ini membuat manusia memperhatikan bentuknya dan tidak menambah
  perlindungan apa pun terhadap mesin.
- **Seretan palsu.** Pemeriksaan seretan (minimal `min_duration` ms, 300 secara
  bawaan; jejak pointer yang bukan garis lurus sempurna dengan kecepatan
  konstan) dibuat oleh browser pengunjung, dan jawaban lewat keyboard tidak
  memiliki jejak sama sekali, sehingga bot dapat mengirim data apa saja yang
  lolos pemeriksaan. Pemeriksaan ini hanya menaikkan biaya pembuatan skrip,
  tidak lebih.

### Batas kesalahan {#the-miss-limit}

Yang menahan skrip adalah **batas kesalahan (miss limit)**: setelah
`max_misses` jawaban salah (3), klien, yang dihitung sebagaimana filter
menghitungnya (satu alamat IPv4, atau jaringan IPv6 sepanjang `ipv6_prefix`
bit), harus menunggu hingga `miss_window` detik (600) dan formulirnya
menampilkan berapa menit lagi. Setiap jawaban langsung memakai jatah
percobaannya saat tiba, sebelum diperiksa, sehingga jawaban yang dikirim
serentak juga dihitung. Hanya jawaban dengan token asli yang dihitung,
sehingga tidak ada yang bisa mengunci alamat lain. Untuk scraper, gunakan
`Turnstile` atau `ReCaptcha`.

Biaya dari batas kesalahan: **semua orang di balik satu alamat dianggap satu
klien.** Pengunjung di balik NAT operator, di kantor, atau pada /64 sekolah
berbagi kuota tersebut; ketika salah satu dari mereka salah tiga kali, setiap
pengunjung di sana yang ditantang harus menunggu hingga sepuluh menit.
Naikkan `max_misses`, perpendek `miss_window` (60 hingga 86.400), atur
`max_misses=0` untuk mematikan batas ini, atau pilih driver lain untuk situs
yang banyak pengunjungnya berada di balik alamat bersama.

### Memeriksa jawaban {#checking-an-answer}

Hanya x yang dirahasiakan, dan nilainya tidak pernah meninggalkan server: token
membawa HMAC dari nilai tersebut, lalu server memeriksa nilai x yang dikirim
beserta piksel dalam rentang `tolerance` (4, dari 1 hingga 10) darinya. Satu
jawaban per token, benar atau salah.

### Ukuran, gambar, dan biaya {#size-pictures-and-cost}

Gambar berukuran `width` kali `height` (320 kali 160; 200 hingga 640 kali 100
hingga 400 piksel) dan potongannya `piece_size` (50; 30 hingga 80). Setiap
`form()` menggambar dua gambar PNG dengan Python murni, disematkan inline
sebagai URI `data:`: gambar utama (256 warna) dan potongannya.

`backgrounds` menerima gambar PNG milik Anda sendiri (maksimal 12 megapiksel;
sekitar dua kali ukuran teka-teki sudah sangat cukup), dipotong agar pas.
Penggunaan pertama gambar besar akan mendekodenya; salinan yang diperkecil
menjadi dua kali ukuran teka-teki disimpan di dalam proses dan, jika
`cache_directory` disetel, di disk, hanya dapat dibaca oleh pemiliknya,
sehingga worker baru tidak perlu mendekodenya lagi. Direktori tersebut dibuat
jika belum ada dan harus dapat ditulis oleh pengguna situs.

### Style dan aksesibilitas {#styles-and-accessibility}

- Gambar ikut mengecil mengikuti halaman. Style-nya berasal dari `styles()`
  (driver ini mengimplementasikan `HasStyles`), yang dimasukkan middleware ke
  `<head>` halaman tantangan; halaman milik Anda sendiri memerlukannya di dalam
  `<style>`-nya. Seperti pada proof of work, CSP memerlukan nonce.
- Pegangan berupa `role="slider"` dengan nilainya, petunjuk keyboard-nya
  dibacakan saat menerima fokus, dan setiap pergerakan keyboard mengaktifkan
  tombol formulir. Pengunjung yang tidak dapat melihat gambar tidak bisa
  menyelesaikannya: sediakan cara untuk menghubungi Anda di halaman tantangan,
  atau pilih driver lain.

## Lihat juga {#see-also}

- [Cara kerja](how-it-works.md#bans): pemblokiran sementara yang dicabut oleh
  CAPTCHA.
- [Middleware dan framework](middleware.md#what-the-middleware-answers):
  halaman tantangan.
- [Memperluas Shieldon](extending.md#your-own-captcha): membuat driver milik
  Anda sendiri.
