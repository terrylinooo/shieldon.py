# Memblokir permintaan yang dibuat untuk situs lain

[Semua dokumentasi](README.md)

[Honeypot](honeypot.md) dan [probe pemindai](scanner-probes.md)
memblokir klien karena meminta URL yang tidak pernah diminta oleh pengunjung
situs Anda. Halaman ini menjelaskan mengapa permintaan yang dibuat browser
untuk situs lain ditolak tetapi tidak diblokir secara bawaan, apa yang
ditangkap oleh sakelar yang ikut memblokir permintaan tersebut, dan apa
risikonya.

## Risikonya {#the-risk}

Kedua jenis URL tersebut bersifat publik, sehingga siapa saja dapat menaruhnya
di sebuah halaman: sebuah `<img src="https://your-site/.env">` di forum akan
membuat browser setiap pembaca memintanya, dari alamat pembaca tersebut.
Memblokir permintaan semacam itu memungkinkan halaman mana pun memblokir
pengunjung Anda.

## Apa yang dikirim browser {#what-browsers-send}

Browser menyatakan asal permintaan melalui `Sec-Fetch-Site`:

| Nilai | Permintaan |
|---|---|
| `same-origin` | Dari halaman Anda sendiri. |
| `none` | Alamat yang diketik langsung, atau bookmark. |
| `same-site` | Dari origin lain pada situs yang sama (subdomain saudara). |
| `cross-site` | Dari situs lain mana pun. |

Secara bawaan, permintaan yang dibuat untuk situs atau origin lain
(`cross-site` atau `same-site`) ditolak, tetapi tidak memblokir siapa pun.
Setiap tahap memiliki sakelar untuk ikut memblokir permintaan tersebut, dan
keduanya mati secara bawaan:

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

Pengaturan run-time `honeypot.ban_cross_site` dan `probes.ban_cross_site`
menyimpan sakelar yang sama; lihat
[Konfigurasi](configuration.md#run-time-settings).

## Sakelarnya {#the-switch}

- **Mati** (bawaan): tidak ada orang yang bisa membuat pengunjung Anda
  diblokir dengan menyematkan URL tersebut. Namun, header ini hanyalah
  pengakuan klien, sehingga pemindai yang mengirim `Sec-Fetch-Site: cross-site`
  pada setiap permintaan akan ditolak setiap kali tetapi tidak pernah diblokir.
- **Nyala**: pemindai tersebut diblokir, begitu pula setiap pengunjung yang
  browsernya dibuat oleh suatu halaman untuk meminta URL tersebut (melalui
  gambar, link ping, prefetch, atau tautan yang diikuti), di situs mana pun,
  selama halaman tersebut masih ada.

Sakelar ini hanya menangkap pemindai naif yang memalsukan `cross-site`.
Pemindai yang mengirim apa yang dikirim oleh alamat yang diketik langsung
(`Sec-Fetch-Site: none` dengan `Sec-Fetch-Dest: document`) ditolak setiap
kali tetapi tidak pernah diblokir, bagaimanapun pengaturan sakelar tersebut:
seseorang yang menempelkan URL mengirim header yang sama.

## Mengapa ada dua sakelar {#why-there-are-two-switches}

Sakelar tersebut dipisahkan karena taruhannya berbeda. Jalur probe diketahui
semua orang, sehingga halaman mana pun dapat menyematkannya. Jebakan honeypot
tersembunyi di dalam skrip Anda, dan sebuah halaman harus membaca bundel Anda
untuk menemukannya terlebih dahulu; menyalakan sakelar honeypot biayanya lebih
rendah. Biarkan sakelar probe tetap mati kecuali pemindai semacam itu lebih
mengganggu Anda daripada risiko tersebut.

Browser yang terlalu lama untuk mengirim `Sec-Fetch-*` (Safari sebelum 2023)
tetap diblokir dalam kedua kondisi, seperti pemindai.

## Lihat juga {#see-also}

- [Honeypot](honeypot.md#hits-that-do-not-ban): permintaan lain yang ditolak
  honeypot tanpa pemblokiran.
- [Probe pemindai](scanner-probes.md#hits-that-do-not-ban).
