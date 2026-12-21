# Middleware dan framework

[Semua dokumentasi](README.md)

Shieldon menyediakan dua adapter dan tidak ada yang khusus untuk framework
tertentu: `shieldon.middleware.WsgiMiddleware` (PEP 3333) dan
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Setiap framework di bawah
berjalan di atas salah satu dari kedua protokol tersebut, sehingga resepnya
selalu sama: bangun `Guard` satu kali saat aplikasi dimulai, lalu bungkus
aplikasinya. Tidak diperlukan paket tambahan. Halaman ini membahas apa yang
dijawab middleware, resep untuk setiap framework, titik mount, sesi, alamat
klien, pengaturan yang diubah saat runtime, dan cara menindaklanjuti putusan
di kode Anda sendiri.

- [Apa yang dijawab middleware](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI dan Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp dan server lain](#aiohttp-and-other-servers)
- [Titik mount](#mount-points)
- [Sesi](#sessions)
- [Alamat klien](#the-client-address)
- [Pengaturan yang diubah saat runtime](#settings-changed-at-run-time)
- [Menindaklanjuti putusan sendiri](#acting-on-the-verdict-yourself)

Resep-resep di bawah mengimpor `guard` dari modul milik Anda sendiri, yang
dibangun seperti di [Instalasi](installation.md#build-the-firewall):

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Letakkan firewall di lapisan paling luar, agar berjalan sebelum apa pun yang
melakukan pekerjaan sungguhan (sesi, autentikasi, basis data).

## Apa yang dijawab middleware {#what-the-middleware-answers}

Middleware memeriksa setiap permintaan HTTP dan handshake WebSocket:

- Permintaan yang diizinkan diteruskan ke aplikasi Anda tanpa diubah.
- **deny**: halaman blokir 403. **queue**: halaman 503. Keduanya membawa
  `Retry-After` jika putusan menyebutkan kapan harus kembali (bagi
  pengunjung yang baru saja memicu sebuah filter, yaitu lamanya pemblokiran
  sementara).
- **challenge**: halaman 403 berisi CAPTCHA, dalam formulir yang dikirim
  (POST) ke `/shieldon/challenge` (`Guard.CHALLENGE_PATH`, atau
  `challenge_path` yang Anda berikan ke `Guard`), di bawah titik mount
  aplikasi, dengan halaman tujuan kembali di field `return`. Middleware
  menjawab POST tersebut sendiri, tanpa memeriksanya, sebagaimana rute
  tantangan pada paket PHP: sebuah jawaban tidak pernah dihitung sebagai
  satu permintaan tambahan dari pengunjung yang diblokir, dan tidak pernah
  dicatat sebagai kunjungan yang diblokir. `ResolveChallenge` yang
  memeriksanya. Jika terpecahkan: pemblokiran sementara dicabut, hitungan
  dimulai dari awal, dan pengunjung diarahkan (303) ke halaman yang
  dimintanya. Jika salah: formulir ditampilkan lagi beserta keterangannya
  (422). Pengunjung yang alamatnya diblokir permanen dikembalikan ke halaman
  tersebut, tempat firewall menampilkan halaman blokir: CAPTCHA tidak pernah
  mencabut pemblokiran permanen.
- **challenge tanpa CAPTCHA** (tidak ada `captcha` yang diberikan): halaman
  blokir.
- Handshake WebSocket yang ditolak ditutup sebelum diterima (server
  menjawab 403).

Setiap halaman dikirim dengan `Cache-Control: no-store`. Body hanya dibaca
untuk formulir tantangan, dan hanya sebagai
`application/x-www-form-urlencoded` berukuran paling besar 64 KiB
(`Guard.MAX_FORM_BYTES`); body permintaan lainnya diserahkan ke aplikasi
Anda. Pengalihan setelah CAPTCHA terpecahkan tetap berada di situs Anda:
apa pun yang bukan jalur biasa dari root (skema, `//host`, backslash, spasi)
menjadi `/`.

Putusan ditinggalkan untuk aplikasi Anda di `environ["shieldon.verdict"]`
(WSGI) atau `scope["state"]["shieldon.verdict"]` (ASGI, `request.state` di
Starlette), dengan `Guard.VERDICT` sebagai kuncinya. Permintaan yang sudah
membawa putusan tidak diperiksa lagi, sehingga membungkus aplikasi dua kali
tidak membuat permintaannya dihitung dua kali.

Middleware ASGI menjalankan pemeriksaan dan jawabannya di thread worker
(`asyncio.to_thread`), sehingga event loop tidak pernah menunggu basis data,
dan penyimpanan serta CAPTCHA dipakai dari beberapa thread: buka koneksi
SQLite dengan `check_same_thread=False` (`Database` menyerialkan
pernyataannya), atau berikan setiap penyimpanan koneksinya sendiri yang
aman untuk thread. Halaman-halamannya digambar oleh `Guard`; lihat
[Konfigurasi](configuration.md#the-pages-visitors-see) untuk menggambarnya
sesuai gaya situs Anda.

## Django {#django}

Bungkus handler yang dibangun Django, di `wsgi.py` atau `asgi.py`:

```python
# myproject/wsgi.py
from django.core.wsgi import get_wsgi_application
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

application = WsgiMiddleware(get_wsgi_application(), guard)
```

```python
# myproject/asgi.py
from django.core.asgi import get_asgi_application
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

application = AsgiMiddleware(get_asgi_application(), guard)
```

Bangun `Guard` setelah `DJANGO_SETTINGS_MODULE` diatur jika `Guard` membaca
pengaturan Django. `runserver` juga memakai `wsgi.py`.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI dan Starlette {#fastapi-and-starlette}

`add_middleware()` meneruskan aplikasi sebagai `app`, dan argumen lainnya
berdasarkan nama:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Starlette sama saja (`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` juga berfungsi). Middleware yang ditambahkan terakhir
berjalan pertama, jadi tambahkan middleware Shieldon setelah yang lain.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Bungkus seluruh aplikasi, seperti di atas. Litestar menjalankan middleware
yang diberikan kepadanya (`middleware=[DefineMiddleware(...)]`) hanya untuk
permintaan yang cocok dengan sebuah rute, sehingga jika didaftarkan dengan
cara itu, Shieldon tidak pernah melihat `POST` dari formulir tantangan,
pengunjung tidak akan pernah bisa memecahkan CAPTCHA, dan jalur tanpa rute
(`/.env`, perangkap honeypot) tidak pernah diperiksa.

## Quart {#quart}

```python
from quart import Quart
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = Quart(__name__)
app.asgi_app = AsgiMiddleware(app.asgi_app, guard)
```

## Falcon {#falcon}

```python
import falcon
import falcon.asgi
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

from myproject.firewall import guard

app = WsgiMiddleware(falcon.App(), guard)  # WSGI
# app = AsgiMiddleware(falcon.asgi.App(), guard)   # ASGI
```

Tambahkan rute Anda ke aplikasi Falcon sebelum membungkusnya, atau simpan
referensi ke aplikasi tersebut.

## Pyramid {#pyramid}

```python
from pyramid.config import Configurator
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

with Configurator() as config:
    config.scan()
    app = WsgiMiddleware(config.make_wsgi_app(), guard)
```

## Bottle {#bottle}

```python
import bottle
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = WsgiMiddleware(bottle.default_app(), guard)
# bottle.run(app=app)
```

## Sanic {#sanic}

Server bawaan Sanic tidak menjalankan middleware ASGI. Sajikan aplikasi
dengan server ASGI (Uvicorn, Hypercorn) dan bungkus aplikasinya:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp dan server lain {#aiohttp-and-other-servers}

Untuk server yang tidak berbicara WSGI maupun ASGI, gunakan `Guard` secara
langsung: bangun Visitor dengan `VisitorFactory.from_request()`, jawab
formulir tantangan tanpa memeriksanya, dan jalankan panggilan sinkronnya di
sebuah thread agar event loop tidak pernah menunggu basis data:

```python
import asyncio

from aiohttp import web
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import Guard

from myproject.firewall import guard

visitors = VisitorFactory()


@web.middleware
async def shieldon(request: web.Request, handler):
    target = request.rel_url.raw_path_qs  # the path and query as sent
    visitor = visitors.from_request(
        request.remote or "",
        method=request.method,
        target=target,
        headers=list(request.headers.items()),
    )

    if guard.is_challenge_form(request.method, request.path):
        form = {}
        size = request.content_length
        if size is None or size <= Guard.MAX_FORM_BYTES:
            # read() takes the whole body (up to the app's client_max_size);
            # parse_form() refuses one over Guard.MAX_FORM_BYTES.
            form = Guard.parse_form(await request.read(), request.content_type)
        answer = await asyncio.to_thread(guard.answer, visitor, form)
    else:
        verdict = await asyncio.to_thread(guard.inspect, visitor)
        request[Guard.VERDICT] = verdict

        if verdict.is_allowed():
            return await handler(request)

        answer = await asyncio.to_thread(guard.respond, visitor, verdict, target)

    return web.Response(status=answer.status, headers=dict(answer.headers), body=answer.body)


app = web.Application(middlewares=[shieldon])
```

`Guard.respond()` dan `Guard.answer()` adalah jawaban lengkapnya: status,
header (dengan `Retry-After` dan `Location` jika ada) serta body. Untuk
aplikasi yang di-mount di bawah sebuah prefiks, berikan prefiks tersebut
sebagai `base` ke keduanya, agar formulir juga dikirim ke bawah prefiks itu.

## Titik mount {#mount-points}

Formulir tantangan dikirim ke `/shieldon/challenge` di bawah titik mount
aplikasi (`SCRIPT_NAME`, atau `root_path` ASGI yang diatur oleh
`uvicorn --root-path`), dan middleware menjawabnya sebelum permintaan
mencapai rute Anda: Anda tidak perlu menambahkan rute. Berikan jalur lain
ke `Guard(challenge_path=...)` jika jalur tersebut sudah dipakai.

Untuk mengecualikan sebagian rute dari firewall (misalnya API yang kliennya
tidak bisa memecahkan CAPTCHA), bungkus hanya bagian situs yang perlu
dijaga firewall, lalu mount sisanya berdampingan dengannya menggunakan
dispatcher framework Anda.

## Sesi {#sessions}

`MultiSessionFilter` dan `SessionLimitFilter` menghitung berdasarkan sesi.
Kedua adapter menerima fungsi `session_id` yang membaca id sesi pengunjung
dari environ WSGI atau scope ASGI. Untuk cookie sesi:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

Untuk ASGI, baca header `cookie` dari `scope["headers"]` dengan cara yang
sama. Filter-filter tersebut menghitung id-nya, tidak pernah isi sesinya,
dan menyimpannya sebagai hash SHA-256.

## Alamat klien {#the-client-address}

Kedua adapter menerima `VisitorFactory` sebagai argumen ketiga, yaitu yang
membaca alamat klien. Di balik load balancer atau CDN, daftarkan proxy
tersebut, atau setiap pengunjung akan tampak sebagai proxy:
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`, atau
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` di balik Cloudflare (juga
`AWS`, `GOOGLE`, `AZURE`); lihat
[Instalasi](installation.md#behind-a-cdn-or-a-load-balancer).

Permintaan tanpa alamat klien (`REMOTE_ADDR`, atau `client` pada scope
ASGI) memunculkan `ValueError`: firewall tidak dapat bekerja tanpanya. Hal
ini terjadi di balik proxy yang menjangkau server melalui Unix socket
(nginx di depan `gunicorn --bind unix:...` atau `uvicorn --uds ...`):
minta proxy mengirimkan alamat klien
(`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` di nginx)
dan percayai socket tersebut: `VisitorFactory(trust_unix_socket=True)`
membaca alamat dari header ketika peer tidak memilikinya. Lakukan ini hanya
jika tidak ada pihak lain selain proxy Anda yang dapat menjangkau socket
tersebut.

## Pengaturan yang diubah saat runtime {#settings-changed-at-run-time}

Kedua adapter menerima sebuah fungsi sebagai pengganti `Guard`, yang
dipanggil satu kali per permintaan, sehingga Guard yang dibangun ulang dari
pengaturan baru berlaku mulai permintaan berikutnya; lihat
[Konfigurasi](configuration.md#applying-changes-without-a-restart).

## Menindaklanjuti putusan sendiri {#acting-on-the-verdict-yourself}

Middleware hanyalah lapisan tipis; Anda dapat melakukan apa yang
dilakukannya di view atau handler milik Anda sendiri. Alur yang sama,
ditulis secara lengkap:

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.enums.action import Action
from shieldon.enums.challenge_outcome import ChallengeOutcome
from shieldon.http.visitor_factory import VisitorFactory

visitor = VisitorFactory().from_wsgi_environ(environ)
verdict = firewall.inspect(visitor)

if verdict.action is Action.CHALLENGE:
    # A 403 page with:
    # <form method="post" action="/your/challenge/route">
    #   <input type="hidden" name="return" value="{the page asked for}">
    #   {captcha.form(visitor, FormOptions("en"))}
    #   <button>Continue</button></form>
    page = captcha.form(visitor, FormOptions("en"))
elif not verdict.is_allowed():
    retry_after = verdict.visible_context().get("retry_after")
    ...  # 403 (or 503 for Action.QUEUE), with Retry-After when retry_after is set
```

Lalu pada rute tujuan pengiriman formulir, yang tidak Anda periksa (jika
diperiksa, setiap jawaban dihitung sebagai satu permintaan tambahan):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Uji putusan dengan `verdict.is_allowed()`, bukan dengan membandingkannya
dengan putusan izinkan: permintaan yang tidak diputuskan oleh tahap mana pun
diizinkan dengan putusannya sendiri (`Verdict.undecided_allow()`).

## Lihat juga {#see-also}

- [Instalasi](installation.md): membangun `Guard`.
- [Konfigurasi](configuration.md#the-pages-visitors-see): halaman-halamannya.
- [Driver CAPTCHA](captcha.md).
