# Middleware y frameworks

[Toda la documentación](README.md)

Shieldon incluye dos adaptadores y nada específico de ningún framework:
`shieldon.middleware.WsgiMiddleware` (PEP 3333) y
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Todos los frameworks de esta
página funcionan sobre uno de los dos protocolos, de modo que la receta es
siempre la misma: construya el `Guard` una sola vez, al arrancar, y envuelva
la aplicación. No se necesita ningún paquete adicional. Esta página cubre lo
que responde el middleware, la receta para cada framework, los puntos de
montaje, las sesiones, la dirección del cliente, los ajustes modificados en
tiempo de ejecución y cómo actuar sobre el veredicto en su propio código.

- [Qué responde el middleware](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI y Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp y otros servidores](#aiohttp-and-other-servers)
- [Puntos de montaje](#mount-points)
- [Sesiones](#sessions)
- [La dirección del cliente](#the-client-address)
- [Ajustes modificados en tiempo de ejecución](#settings-changed-at-run-time)
- [Actuar usted mismo sobre el veredicto](#acting-on-the-verdict-yourself)

Las recetas importan `guard` desde un módulo propio, construido como se
indica en [Instalación](installation.md#build-the-firewall):

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Coloque el firewall en la capa más externa, para que se ejecute antes que
cualquier cosa que haga trabajo real (sesiones, autenticación, la base de
datos).

## Qué responde el middleware {#what-the-middleware-answers}

El middleware inspecciona cada petición HTTP y cada handshake de WebSocket:

- Una petición permitida continúa hacia su aplicación, sin modificaciones.
- **deny**: una página de bloqueo 403. **queue**: una página 503. Ambas
  llevan `Retry-After` cuando el veredicto indica cuándo volver (para un
  visitante que acaba de activar un filtro, la duración del bloqueo
  temporal).
- **challenge**: una página 403 con el CAPTCHA, en un formulario que envía
  por POST a `/shieldon/challenge` (`Guard.CHALLENGE_PATH`, o el
  `challenge_path` que usted le pase a `Guard`), bajo el punto de montaje de
  la aplicación, con la página a la que volver en el campo `return`. El
  middleware responde ese POST por sí mismo, sin inspeccionarlo, igual que
  la ruta de desafío del paquete PHP: una respuesta nunca cuenta como una
  petición más de un visitante bloqueado, ni se registra nunca como una
  visita bloqueada. `ResolveChallenge` la comprueba. Si se resuelve, el
  bloqueo temporal se levanta, los contadores empiezan de cero y el
  visitante es redirigido (303) a la página que solicitó. Si es incorrecta,
  se vuelve a mostrar el formulario indicándolo (422). Un visitante cuya
  dirección está bloqueada de forma permanente es devuelto a la página,
  donde el firewall muestra la página de bloqueo: un CAPTCHA nunca levanta
  un bloqueo permanente.
- **challenge sin CAPTCHA** (no se pasó `captcha`): la página de bloqueo.
- Un handshake de WebSocket rechazado se cierra antes de ser aceptado (el
  servidor responde 403).

Todas las páginas se envían con `Cache-Control: no-store`. El cuerpo solo se
lee para el formulario de desafío, y solo como
`application/x-www-form-urlencoded` de 64 KiB como máximo
(`Guard.MAX_FORM_BYTES`); el cuerpo de cualquier otra petición queda para su
aplicación. La redirección tras resolver un CAPTCHA se mantiene en su sitio:
todo lo que no sea una ruta simple desde la raíz (un esquema, `//host`, una
barra invertida, espacios en blanco) se convierte en `/`.

El veredicto queda disponible para su aplicación en
`environ["shieldon.verdict"]` (WSGI) o `scope["state"]["shieldon.verdict"]`
(ASGI, `request.state` en Starlette), siendo `Guard.VERDICT` la clave. Una
petición que ya lo contiene no se vuelve a inspeccionar, de modo que
envolver una aplicación dos veces no cuenta sus peticiones dos veces.

El middleware ASGI ejecuta la inspección y la respuesta en un hilo de
trabajo (`asyncio.to_thread`), para que el bucle de eventos nunca espere a
la base de datos; por eso los almacenes y el CAPTCHA se usan desde varios
hilos: abra la conexión SQLite con `check_same_thread=False` (`Database`
serializa las sentencias), o dé a cada almacén una conexión propia segura
para hilos. Las páginas las dibuja `Guard`; consulte
[Configuración](configuration.md#the-pages-visitors-see) para dibujarlas con
el estilo de su sitio.

## Django {#django}

Envuelva el handler que construye Django, en `wsgi.py` o `asgi.py`:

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

Construya el `Guard` después de definir `DJANGO_SETTINGS_MODULE` si lee los
ajustes de Django. `runserver` también usa `wsgi.py`.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI y Starlette {#fastapi-and-starlette}

`add_middleware()` pasa la aplicación como `app` y los demás argumentos por
nombre:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Starlette funciona igual (`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` también sirve). El middleware añadido en último lugar se
ejecuta primero, así que añada el de Shieldon después de los demás.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Envuelva la aplicación completa, como arriba. Litestar ejecuta el middleware
que recibe (`middleware=[DefineMiddleware(...)]`) solo para las peticiones
que coinciden con una ruta, de modo que, registrado de esa forma, Shieldon
nunca ve el `POST` del formulario de desafío, un visitante nunca puede
resolver el CAPTCHA y una ruta sin handler (`/.env`, una trampa del
honeypot) nunca se inspecciona.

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

Añada sus rutas a la aplicación Falcon antes de envolverla, o conserve una
referencia a ella.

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

El servidor propio de Sanic no ejecuta middleware ASGI. Sirva la aplicación
con un servidor ASGI (Uvicorn, Hypercorn) y envuélvala:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp y otros servidores {#aiohttp-and-other-servers}

Para un servidor que no habla ni WSGI ni ASGI, use `Guard` directamente:
construya el Visitor con `VisitorFactory.from_request()`, responda al
formulario de desafío sin inspeccionarlo y ejecute las llamadas síncronas
en un hilo para que el bucle de eventos nunca espere a la base de datos:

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

`Guard.respond()` y `Guard.answer()` son la respuesta completa: el código de
estado, las cabeceras (con `Retry-After` y `Location` cuando los hay) y el
cuerpo. Para una aplicación montada bajo un prefijo, pase el prefijo como
`base` a ambos, de modo que el formulario también envíe bajo ese prefijo.

## Puntos de montaje {#mount-points}

El formulario de desafío envía a `/shieldon/challenge` bajo el punto de
montaje de la aplicación (`SCRIPT_NAME`, o el `root_path` de ASGI que
establece `uvicorn --root-path`), y el middleware lo responde antes de que
se alcancen sus rutas: usted no añade ninguna ruta. Pase otra ruta en
`Guard(challenge_path=...)` si esa ya está ocupada.

Para dejar algunas rutas fuera del firewall (por ejemplo, una API cuyos
clientes no pueden resolver un CAPTCHA), envuelva solo la parte del sitio
que el firewall debe proteger y monte el resto junto a ella con el
despachador de su framework.

## Sesiones {#sessions}

`MultiSessionFilter` y `SessionLimitFilter` cuentan por sesión. Ambos
adaptadores aceptan una función `session_id` que lee el id de sesión del
visitante desde el environ de WSGI o el scope de ASGI. Para una cookie de
sesión:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

Con ASGI, lea la cabecera `cookie` de `scope["headers"]` de la misma forma.
Los filtros cuentan el id, nunca el contenido de la sesión, y lo almacenan
como un hash SHA-256.

## La dirección del cliente {#the-client-address}

Ambos adaptadores aceptan un `VisitorFactory` como tercer argumento, el que
lee la dirección del cliente. Detrás de un balanceador de carga o un CDN,
decláreselo, o todos los visitantes parecerán ser el proxy:
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`, o
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` detrás de Cloudflare
(también `AWS`, `GOOGLE`, `AZURE`); consulte
[Instalación](installation.md#behind-a-cdn-or-a-load-balancer).

Una petición sin dirección de cliente (`REMOTE_ADDR`, o el `client` del
scope de ASGI) lanza `ValueError`: el firewall no puede funcionar sin ella.
Es lo que ocurre detrás de un proxy que llega al servidor a través de un
socket Unix (nginx delante de `gunicorn --bind unix:...` o
`uvicorn --uds ...`): haga que el proxy envíe la dirección del cliente
(`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` en nginx) y
confíe en el socket: `VisitorFactory(trust_unix_socket=True)` lee la
dirección de la cabecera cuando el par no tiene ninguna. Hágalo solo cuando
nada más que su proxy pueda alcanzar el socket.

## Ajustes modificados en tiempo de ejecución {#settings-changed-at-run-time}

Ambos adaptadores aceptan una función en lugar del `Guard`, que se llama
una vez por petición, de modo que un Guard reconstruido a partir de nuevos
ajustes se aplica desde la siguiente petición; consulte
[Configuración](configuration.md#applying-changes-without-a-restart).

## Actuar usted mismo sobre el veredicto {#acting-on-the-verdict-yourself}

El middleware es una capa delgada; puede hacer lo mismo que él en una vista
o un handler propio. El mismo flujo, escrito paso a paso:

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

Y en la ruta a la que envía el formulario, que usted no inspecciona (o cada
respuesta contaría como una petición más):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Compruebe un veredicto con `verdict.is_allowed()`, no comparándolo con un
veredicto de permitir: una petición que ninguna etapa decide se permite con
un veredicto propio (`Verdict.undecided_allow()`).

## Consulte también {#see-also}

- [Instalación](installation.md): cómo construir el `Guard`.
- [Configuración](configuration.md#the-pages-visitors-see): las páginas.
- [Controladores CAPTCHA](captcha.md).
