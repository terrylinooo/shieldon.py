# Cookie JavaScript

[Semua dokumentasi](README.md)

`CookieFilter` menantang klien yang tidak menjalankan JavaScript. Halaman ini
membahas cara mengaktifkannya, skrip yang menyetel cookie, permintaan mana saja
yang membawanya (AJAX, aplikasi satu halaman / single-page app, host lain,
klien API), dan apa yang tidak dapat dihentikan oleh filter ini.

## Mengaktifkannya {#turning-it-on}

1. Tambahkan `CookieFilter` ke pipeline, setelah filter frekuensi:

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. Cetak skripnya di dalam `<head>` pada setiap halaman yang dilindungi
   firewall, sebelum skrip Anda sendiri. `cookie_filter.script(nonce)`
   mengembalikan skrip tersebut, lengkap dengan nonce Content-Security-Policy
   Anda jika Anda memberikannya:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   Hasilnya adalah satu skrip inline yang menyetel cookie selama 30 hari:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   Di dalam template, render string tersebut tanpa escape
   (`{{ cookie_script|safe }}` di Jinja dan Django, `Markup(...)` di Flask).

Browser kemudian mengirim cookie tersebut pada setiap permintaan ke host yang
sama, termasuk panggilan `fetch` dan XHR dari halaman, sehingga semuanya
lolos. Permintaan tanpa cookie dihitung per klien: sebanyak `limit` (5)
permintaan dalam `window` detik (satu jam) akan lolos, karena kunjungan
pertama belum memiliki cookie; permintaan berikutnya akan ditantang, dan klien
diblokir seperti pengunjung lain yang ditantang.

## AJAX dan API {#ajax-and-apis}

Yang menentukan adalah apakah klien menjalankan skrip tersebut, bukan apakah
permintaannya berupa AJAX:

| Permintaan | Memiliki cookie? |
|---|---|
| `fetch` / XHR / htmx dari halaman yang mencetak skrip | Ya, pada host yang sama. |
| Aplikasi satu halaman (SPA) yang HTML-nya tidak dirender oleh aplikasi Python Anda, pada host yang sama | Hanya jika aplikasi menyetel cookie-nya sendiri (di bawah). |
| Front-end di host lain (`app.example.com` memanggil `api.example.com`) | Tidak: cookie hanya disetel untuk host halaman tersebut. |
| curl, aplikasi seluler, webhook, server lain, klien API | Tidak. |

Klien tanpa cookie akan ditantang setelah mencapai `limit` permintaan, dan
tantangan itu tidak dapat diselesaikan oleh klien API. Oleh karena itu,
jauhkan rute untuk klien semacam itu dari middleware firewall: bungkus hanya
bagian situs Anda yang menyajikan halaman, dan pasang API di sampingnya (lihat
[Titik pemasangan](middleware.md#mount-points)). Semua tahap berlaku untuk
setiap permintaan yang dilihat middleware, sehingga filter ini tidak dapat
dimatikan hanya untuk sebagian rute saja.

## Front-end yang tidak dirender oleh aplikasi Anda {#a-front-end-not-rendered-by-your-app}

Front-end yang tidak dirender oleh aplikasi Python Anda menyetel cookie yang
sama sebelum permintaan pertamanya, menggunakan `name` dan `value` yang Anda
berikan kepada filter:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## Yang tidak dihentikan oleh filter ini {#what-it-does-not-stop}

Cookie ini tidak membawa rahasia dan tidak bisa memakai `HttpOnly`, karena
JavaScript yang menulisnya. Bot yang menyetelnya secara manual akan lolos:
filter ini hanya menyaring klien yang tidak menjalankan skrip sama sekali, dan
filter frekuensi tetap menghitung semua pengunjung.

## Lihat juga {#see-also}

- [Cara kerja](how-it-works.md#filters): filter lainnya.
- [Driver CAPTCHA](captcha.md): apa yang dilihat klien saat ditantang.
