# Middleware ve framework'ler

[Tüm dokümantasyon](README.md)

Shieldon iki adaptörle gelir ve framework'e özgü hiçbir şey içermez:
`shieldon.middleware.WsgiMiddleware` (PEP 3333) ve
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Aşağıdaki her framework bu
iki protokolden birinde çalışır, bu yüzden tarif hep aynıdır: `Guard`
nesnesini başlangıçta bir kez oluşturun ve uygulamayı onunla sarın. Ek bir
paket gerekmez. Bu sayfa middleware'in ne yanıt verdiğini, her framework
için tarifi, bağlama noktalarını (mount point), oturumları, istemcinin
adresini, çalışma anında değiştirilen ayarları ve kararı kendi kodunuzda
uygulamayı kapsar.

- [Middleware ne yanıt verir](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI ve Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp ve diğer sunucular](#aiohttp-and-other-servers)
- [Bağlama noktaları](#mount-points)
- [Oturumlar](#sessions)
- [İstemci adresi](#the-client-address)
- [Çalışma anında değiştirilen ayarlar](#settings-changed-at-run-time)
- [Kararı kendi kodunuzda uygulamak](#acting-on-the-verdict-yourself)

Tarifler `guard` nesnesini kendi modülünüzden içe aktarır; bu modül
[Kurulum](installation.md#build-the-firewall) sayfasında anlatıldığı gibi
oluşturulur:

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Güvenlik duvarını en dışa koyun; böylece asıl işi yapan her şeyden
(oturumlar, kimlik doğrulama, veritabanı) önce çalışır.

## Middleware ne yanıt verir {#what-the-middleware-answers}

Middleware her HTTP isteğini ve WebSocket el sıkışmasını denetler:

- İzin verilen bir istek, hiç dokunulmadan uygulamanıza geçer.
- **deny**: 403 engelleme sayfası. **queue**: 503 sayfası. Karar ne zaman
  geri gelineceğini söylüyorsa ikisi de `Retry-After` taşır (bir filtreye
  yeni takılmış bir ziyaretçi için bu, geçici yasaklamanın süresidir).
- **challenge**: CAPTCHA'yı içeren bir 403 sayfası; form, uygulamanın
  bağlama noktasının altındaki `/shieldon/challenge` adresine
  (`Guard.CHALLENGE_PATH` veya `Guard`'a verdiğiniz `challenge_path`)
  gönderilir ve geri dönülecek sayfayı `return` alanında taşır. Middleware
  bu POST isteğini, PHP paketinin doğrulama rotasının yaptığı gibi,
  denetlemeden kendisi yanıtlar: bir yanıt asla yasaklı bir ziyaretçiden
  gelen bir istek daha sayılmaz ve asla engellenmiş bir ziyaret olarak
  günlüğe yazılmaz. `ResolveChallenge` yanıtı kontrol eder. Çözüldüyse:
  geçici yasaklama kaldırılır, sayaçlar sıfırdan başlar ve ziyaretçi
  istediği sayfaya yönlendirilir (303). Yanlışsa: form, bunu belirterek
  yeniden gösterilir (422). Adresi kalıcı olarak yasaklanmış bir ziyaretçi
  sayfaya geri gönderilir ve orada güvenlik duvarı engelleme sayfasını
  gösterir: CAPTCHA kalıcı bir yasaklamayı asla kaldırmaz.
- **CAPTCHA olmadan challenge** (`captcha` verilmemişse): engelleme
  sayfası.
- Reddedilen bir WebSocket el sıkışması kabul edilmeden önce kapatılır
  (sunucu 403 yanıtı verir).

Her sayfa `Cache-Control: no-store` ile gönderilir. Gövde (body) yalnızca
doğrulama formu için ve yalnızca en fazla 64 KiB
(`Guard.MAX_FORM_BYTES`) boyutunda `application/x-www-form-urlencoded`
olarak okunur; diğer her isteğin gövdesi uygulamanıza bırakılır. Çözülen
bir CAPTCHA'dan sonraki yönlendirme sitenizde kalır: kökten başlayan düz
bir yol olmayan her şey (bir şema, `//host`, ters eğik çizgi, boşluk
karakteri) `/` olur.

Karar, uygulamanız için `environ["shieldon.verdict"]` (WSGI) veya
`scope["state"]["shieldon.verdict"]` (ASGI; Starlette'te
`request.state`) içinde bırakılır; anahtar `Guard.VERDICT` değeridir.
Zaten bir karar taşıyan istek yeniden denetlenmez, bu yüzden bir
uygulamayı iki kez sarmak isteklerini iki kez saymaz.

ASGI middleware denetimi ve yanıtı bir işçi iş parçacığında
(`asyncio.to_thread`) çalıştırır; böylece olay döngüsü (event loop) hiçbir
zaman veritabanını beklemez, ancak depolar ve CAPTCHA birden fazla iş
parçacığından kullanılır: SQLite bağlantısını `check_same_thread=False`
ile açın (`Database` ifadeleri sıraya koyar) veya her depoya kendine ait,
iş parçacığı açısından güvenli bir bağlantı verin. Sayfaları `Guard`
çizer; bunları sitenizin tarzında çizmek için bkz.
[Yapılandırma](configuration.md#the-pages-visitors-see).

## Django {#django}

Django'nun oluşturduğu handler'ı `wsgi.py` veya `asgi.py` içinde sarın:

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

`Guard` Django'nun ayarlarını okuyorsa, onu `DJANGO_SETTINGS_MODULE`
ayarlandıktan sonra oluşturun. `runserver` da `wsgi.py` dosyasını
kullanır.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI ve Starlette {#fastapi-and-starlette}

`add_middleware()` uygulamayı `app` olarak, diğer argümanları ise adlarıyla
geçirir:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Starlette'te de aynısıdır (`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` de çalışır). En son eklenen middleware ilk çalışır, bu
yüzden Shieldon'unkini diğerlerinden sonra ekleyin.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Yukarıdaki gibi uygulamanın tamamını sarın. Litestar kendisine verilen
middleware'i (`middleware=[DefineMiddleware(...)]`) yalnızca bir rotayla
eşleşen istekler için çalıştırır; bu şekilde kaydedilirse Shieldon
doğrulama formunun `POST` isteğini hiç görmez, bir ziyaretçi CAPTCHA'yı
asla çözemez ve rotası olmayan bir yol (`/.env`, bir honeypot tuzağı) hiç
denetlenmez.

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

Rotalarınızı Falcon uygulamasına onu sarmadan önce ekleyin veya ona bir
referans tutun.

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

Sanic'in kendi sunucusu ASGI middleware çalıştırmaz. Uygulamayı bir ASGI
sunucusuyla (Uvicorn, Hypercorn) sunun ve sarın:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp ve diğer sunucular {#aiohttp-and-other-servers}

Ne WSGI ne de ASGI konuşan bir sunucu için `Guard`'ı doğrudan kullanın:
Visitor nesnesini `VisitorFactory.from_request()` ile oluşturun, doğrulama
formunu denetlemeden yanıtlayın ve senkron çağrıları bir iş parçacığında
çalıştırın, böylece olay döngüsü hiçbir zaman veritabanını beklemez:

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

`Guard.respond()` ve `Guard.answer()` yanıtın tamamıdır: durum kodu,
başlıklar (varsa `Retry-After` ve `Location` ile birlikte) ve gövde. Bir
önekin altına bağlanmış bir uygulama için, formun da onun altına
gönderilmesi amacıyla öneki her ikisine `base` olarak verin.

## Bağlama noktaları {#mount-points}

Doğrulama formu, uygulamanın bağlama noktasının (`SCRIPT_NAME` veya
`uvicorn --root-path` ile ayarlanan ASGI `root_path`) altındaki
`/shieldon/challenge` adresine gönderilir ve middleware bunu rotalarınıza
ulaşılmadan önce yanıtlar: hiçbir rota eklemezsiniz. Bu yol başka bir şey
tarafından kullanılıyorsa `Guard(challenge_path=...)` ile başka bir yol
verin.

Bazı rotaları güvenlik duvarının dışında tutmak için (örneğin istemcileri
CAPTCHA çözemeyen bir API), sitenizin yalnızca güvenlik duvarının
koruması gereken kısmını sarın ve geri kalanını framework'ünüzün
dağıtıcısıyla (dispatcher) onun yanına bağlayın.

## Oturumlar {#sessions}

`MultiSessionFilter` ve `SessionLimitFilter` oturuma göre sayar. Her iki
adaptör de ziyaretçinin oturum kimliğini WSGI environ'dan veya ASGI
scope'tan okuyan bir `session_id` fonksiyonu alır. Bir oturum çerezi
için:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

ASGI için `cookie` başlığını `scope["headers"]` içinden aynı şekilde
okuyun. Filtreler oturumun içeriğini değil, yalnızca kimliği sayar ve onu
SHA-256 özeti olarak saklar.

## İstemci adresi {#the-client-address}

Her iki adaptör de üçüncü argüman olarak istemcinin adresini okuyan bir
`VisitorFactory` alır. Bir yük dengeleyicinin veya CDN'in arkasındaysanız
onu listeleyin, aksi halde her ziyaretçi proxy gibi görünür:
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])` veya Cloudflare'in
arkasında `VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` (ayrıca
`AWS`, `GOOGLE`, `AZURE`); bkz.
[Kurulum](installation.md#behind-a-cdn-or-a-load-balancer).

İstemci adresi olmayan bir istek (`REMOTE_ADDR` veya ASGI scope'undaki
`client`) `ValueError` fırlatır: güvenlik duvarı adres olmadan
çalışamaz. Sunucuya bir Unix soketi üzerinden ulaşan bir proxy'nin
arkasında olan budur (`gunicorn --bind unix:...` veya `uvicorn --uds ...`
önündeki nginx): proxy'nin istemcinin adresini göndermesini sağlayın
(nginx'te `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`)
ve sokete güvenin: `VisitorFactory(trust_unix_socket=True)`, karşı tarafın
adresi olmadığında adresi başlıktan okur. Bunu yalnızca sokete
proxy'nizden başka hiçbir şey ulaşamıyorsa yapın.

## Çalışma anında değiştirilen ayarlar {#settings-changed-at-run-time}

Her iki adaptör de `Guard` yerine istek başına bir kez çağrılan bir
fonksiyon alabilir; böylece yeni ayarlardan yeniden oluşturulan bir Guard
bir sonraki istekten itibaren geçerli olur; bkz.
[Yapılandırma](configuration.md#applying-changes-without-a-restart).

## Kararı kendi kodunuzda uygulamak {#acting-on-the-verdict-yourself}

Middleware ince bir katmandır; yaptığını kendi view'unuzda veya
handler'ınızda da yapabilirsiniz. Aynı akış, açıkça yazılmış haliyle:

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

Formun gönderildiği rotada ise isteği denetlemezsiniz (aksi halde her
yanıt bir istek daha sayılır):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Bir kararı bir allow kararıyla karşılaştırarak değil,
`verdict.is_allowed()` ile test edin: hiçbir aşamanın karar vermediği bir
istek, kendine ait bir kararla (`Verdict.undecided_allow()`) içeri alınır.

## Ayrıca bakınız {#see-also}

- [Kurulum](installation.md): `Guard` oluşturma.
- [Yapılandırma](configuration.md#the-pages-visitors-see): sayfalar.
- [CAPTCHA sürücüleri](captcha.md).
