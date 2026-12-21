# Middleware und Frameworks

[Gesamte Dokumentation](README.md)

Shieldon liefert zwei Adapter und nichts Framework-Spezifisches:
`shieldon.middleware.WsgiMiddleware` (PEP 3333) und
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Jedes der unten genannten
Frameworks läuft auf einem dieser beiden Protokolle, daher ist das Rezept
immer dasselbe: Bauen Sie den `Guard` einmal beim Start und umhüllen Sie
damit die Anwendung. Ein zusätzliches Paket ist nicht nötig. Diese Seite
behandelt, was die Middleware antwortet, das Rezept für jedes Framework,
Mount-Points, Sessions, die Adresse des Clients, zur Laufzeit geänderte
Einstellungen und wie Sie in Ihrem eigenen Code auf die Entscheidung
reagieren.

- [Was die Middleware antwortet](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI und Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp und andere Server](#aiohttp-and-other-servers)
- [Mount-Points](#mount-points)
- [Sessions](#sessions)
- [Die Client-Adresse](#the-client-address)
- [Zur Laufzeit geänderte Einstellungen](#settings-changed-at-run-time)
- [Selbst auf die Entscheidung reagieren](#acting-on-the-verdict-yourself)

Die Rezepte importieren `guard` aus einem eigenen Modul, aufgebaut wie unter
[Installation](installation.md#build-the-firewall) beschrieben:

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Setzen Sie die Firewall ganz nach außen, damit sie vor allem läuft, was
echte Arbeit verrichtet (Sessions, Authentifizierung, die Datenbank).

## Was die Middleware antwortet {#what-the-middleware-answers}

Die Middleware prüft jede HTTP-Anfrage und jeden WebSocket-Handshake:

- Eine erlaubte Anfrage geht unverändert an Ihre Anwendung weiter.
- **deny**: eine Sperrseite mit 403. **queue**: eine Seite mit 503. Beide
  enthalten `Retry-After`, wenn die Entscheidung angibt, wann der Besucher
  wiederkommen kann (bei einem Besucher, der gerade einen Filter ausgelöst
  hat, die Dauer der temporären Sperre).
- **challenge**: eine Seite mit 403 und dem CAPTCHA, in einem Formular, das
  an `/shieldon/challenge` (`Guard.CHALLENGE_PATH` oder den
  `challenge_path`, den Sie `Guard` übergeben) unterhalb des Mount-Points
  der Anwendung sendet, mit der Seite, zu der zurückgekehrt werden soll, im
  Feld `return`. Die Middleware beantwortet diesen POST selbst, ohne ihn zu
  prüfen, so wie es die Challenge-Route des PHP-Pakets tut: Eine Antwort
  zählt nie als weitere Anfrage eines gesperrten Besuchers und wird nie als
  blockierter Besuch protokolliert. `ResolveChallenge` prüft sie. Gelöst:
  Die temporäre Sperre wird aufgehoben, die Zähler beginnen von vorn, und
  der Besucher wird (303) zu der angeforderten Seite weitergeleitet. Falsch:
  erneut das Formular, mit einem entsprechenden Hinweis (422). Ein Besucher,
  dessen Adresse dauerhaft gesperrt ist, wird zur Seite zurückgeschickt, wo
  die Firewall die Sperrseite anzeigt: Ein CAPTCHA hebt niemals eine
  dauerhafte Sperre auf.
- **challenge ohne CAPTCHA** (kein `captcha` angegeben): die Sperrseite.
- Ein abgelehnter WebSocket-Handshake wird geschlossen, bevor er
  angenommen wird (der Server antwortet mit 403).

Jede Seite wird mit `Cache-Control: no-store` ausgeliefert. Der Body wird
nur für das Challenge-Formular gelesen, und nur als
`application/x-www-form-urlencoded` mit höchstens 64 KiB
(`Guard.MAX_FORM_BYTES`); den Request-Body jeder anderen Anfrage überlässt
die Middleware Ihrer Anwendung. Die Weiterleitung nach einem gelösten
CAPTCHA bleibt auf Ihrer Website: Alles, was kein einfacher Pfad ab dem
Wurzelverzeichnis ist (ein Schema, `//host`, ein Backslash, Leerraum), wird
zu `/`.

Die Entscheidung wird Ihrer Anwendung in `environ["shieldon.verdict"]`
(WSGI) bzw. `scope["state"]["shieldon.verdict"]` (ASGI, `request.state` in
Starlette) hinterlegt, wobei `Guard.VERDICT` der Schlüssel ist. Eine
Anfrage, die bereits eine Entscheidung enthält, wird nicht erneut geprüft;
wird eine Anwendung also zweimal umhüllt, werden ihre Anfragen nicht
doppelt gezählt.

Die ASGI-Middleware führt die Prüfung und die Antwort in einem
Worker-Thread aus (`asyncio.to_thread`), sodass die Event-Loop nie auf die
Datenbank wartet; die Stores und das CAPTCHA werden daher aus mehreren
Threads verwendet: Öffnen Sie die SQLite-Verbindung mit
`check_same_thread=False` (`Database` serialisiert die Anweisungen), oder
geben Sie jedem Store eine eigene threadsichere Verbindung. Die Seiten
werden von `Guard` gerendert; unter
[Konfiguration](configuration.md#the-pages-visitors-see) erfahren Sie, wie
Sie sie im Stil Ihrer Website gestalten.

## Django {#django}

Umhüllen Sie den Handler, den Django erzeugt, in `wsgi.py` oder `asgi.py`:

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

Bauen Sie den `Guard` erst, nachdem `DJANGO_SETTINGS_MODULE` gesetzt ist,
falls er Djangos Einstellungen liest. Auch `runserver` verwendet `wsgi.py`.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI und Starlette {#fastapi-and-starlette}

`add_middleware()` übergibt die Anwendung als `app` und die übrigen
Argumente als benannte Argumente:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Bei Starlette funktioniert es genauso (`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` geht ebenfalls). Die zuletzt hinzugefügte Middleware läuft
zuerst, fügen Sie die von Shieldon also nach den anderen hinzu.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Umhüllen Sie wie oben die gesamte Anwendung. Litestar führt die ihm
übergebene Middleware (`middleware=[DefineMiddleware(...)]`) nur für
Anfragen aus, die zu einer Route passen. Auf diesem Weg registriert, sieht
Shieldon daher nie den `POST` des Challenge-Formulars, ein Besucher kann
das CAPTCHA nie lösen, und ein Pfad ohne Route (`/.env`, eine
Honeypot-Falle) wird nie geprüft.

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

Fügen Sie Ihre Routen der Falcon-App hinzu, bevor Sie sie umhüllen, oder
behalten Sie eine Referenz auf sie.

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

Sanics eigener Server führt keine ASGI-Middleware aus. Betreiben Sie die
App mit einem ASGI-Server (Uvicorn, Hypercorn) und umhüllen Sie sie:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp und andere Server {#aiohttp-and-other-servers}

Für einen Server, der weder WSGI noch ASGI spricht, verwenden Sie `Guard`
direkt: Bauen Sie den Visitor mit `VisitorFactory.from_request()`,
beantworten Sie das Challenge-Formular, ohne es zu prüfen, und führen Sie
die synchronen Aufrufe in einem Thread aus, damit die Event-Loop nie auf
die Datenbank wartet:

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

`Guard.respond()` und `Guard.answer()` liefern die vollständige Antwort:
den Status, die Header (mit `Retry-After` und `Location`, sofern vorhanden)
und den Body. Bei einer App, die unterhalb eines Präfixes eingehängt ist,
übergeben Sie beiden das Präfix als `base`, damit auch das Formular
unterhalb davon sendet.

## Mount-Points {#mount-points}

Das Challenge-Formular sendet an `/shieldon/challenge` unterhalb des
Mount-Points der Anwendung (`SCRIPT_NAME` oder der ASGI-`root_path`, den
`uvicorn --root-path` setzt), und die Middleware beantwortet es, bevor Ihre
Routen erreicht werden: Sie fügen keine Route hinzu. Geben Sie
`Guard(challenge_path=...)` einen anderen Pfad, falls dieser bereits
belegt ist.

Um einige Routen von der Firewall auszunehmen (etwa eine API, deren Clients
kein CAPTCHA lösen können), umhüllen Sie nur den Teil Ihrer Website, den
die Firewall schützen soll, und hängen den Rest mit dem Dispatcher Ihres
Frameworks daneben ein.

## Sessions {#sessions}

`MultiSessionFilter` und `SessionLimitFilter` zählen pro Session. Beide
Adapter nehmen eine `session_id`-Funktion entgegen, die die Session-ID des
Besuchers aus dem WSGI-Environ oder dem ASGI-Scope liest. Für ein
Session-Cookie:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

Bei ASGI lesen Sie den `cookie`-Header auf dieselbe Weise aus
`scope["headers"]`. Die Filter zählen die ID, nie den Inhalt der Session,
und speichern sie als SHA-256-Hash.

## Die Client-Adresse {#the-client-address}

Beide Adapter nehmen als drittes Argument eine `VisitorFactory` entgegen,
die die Adresse des Clients ausliest. Hinter einem Load Balancer oder
einem CDN müssen Sie diesen eintragen, sonst sieht jeder Besucher wie der
Proxy aus: `VisitorFactory(trusted_proxies=["10.0.0.0/8"])`, oder
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` hinter Cloudflare (ebenso
`AWS`, `GOOGLE`, `AZURE`); siehe
[Installation](installation.md#behind-a-cdn-or-a-load-balancer).

Eine Anfrage ohne Client-Adresse (`REMOTE_ADDR` bzw. `client` im
ASGI-Scope) löst einen `ValueError` aus: Ohne Adresse kann die Firewall
nicht arbeiten. Genau das passiert hinter einem Proxy, der den Server über
einen Unix-Socket erreicht (nginx vor `gunicorn --bind unix:...` oder
`uvicorn --uds ...`): Lassen Sie den Proxy die Adresse des Clients
mitsenden (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`
in nginx) und vertrauen Sie dem Socket:
`VisitorFactory(trust_unix_socket=True)` liest die Adresse aus dem Header,
wenn die Gegenstelle keine hat. Tun Sie das nur, wenn ausschließlich Ihr
Proxy den Socket erreichen kann.

## Zur Laufzeit geänderte Einstellungen {#settings-changed-at-run-time}

Beide Adapter akzeptieren anstelle des `Guard` eine Funktion, die einmal
pro Anfrage aufgerufen wird. So gilt ein aus neuen Einstellungen neu
gebauter Guard ab der nächsten Anfrage; siehe
[Konfiguration](configuration.md#applying-changes-without-a-restart).

## Selbst auf die Entscheidung reagieren {#acting-on-the-verdict-yourself}

Die Middleware ist eine dünne Schicht; was sie tut, können Sie auch in
einer eigenen View oder einem eigenen Handler tun. Derselbe Ablauf,
ausgeschrieben:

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

Und auf der Route, an die das Formular sendet und die Sie nicht prüfen
(sonst zählt jede Antwort als weitere Anfrage):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Prüfen Sie eine Entscheidung mit `verdict.is_allowed()`, nicht durch
Vergleich mit einer allow-Entscheidung: Eine Anfrage, über die keine Stufe
entscheidet, wird mit einer eigenen Entscheidung durchgelassen
(`Verdict.undecided_allow()`).

## Siehe auch {#see-also}

- [Installation](installation.md): den `Guard` aufbauen.
- [Konfiguration](configuration.md#the-pages-visitors-see): die Seiten.
- [CAPTCHA-Treiber](captcha.md).
