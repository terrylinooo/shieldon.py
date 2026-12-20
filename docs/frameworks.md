# Framework recipes

[All documentation](README.md)

Shieldon ships two adapters and nothing framework-specific:
`shieldon.middleware.WsgiMiddleware` (PEP 3333) and
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Every framework below runs
on one of the two protocols, so the recipe is always the same: build the
`Guard` once, at start-up, and wrap the application. No extra package is
needed.

The examples import `guard` from a module of your own, built as in the
[quick start](../README.md#quick-start) or in
[Without a framework](without-a-framework.md):

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Put the firewall outermost, so it runs before anything that does real
work (sessions, authentication, the database).

- [Django](#django)
- [Flask](#flask)
- [FastAPI and Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp and other servers](#aiohttp-and-other-servers)
- [Mount points](#mount-points)
- [Sessions and proxies](#sessions-and-proxies)
- [Settings changed at run time](#settings-changed-at-run-time)

## Django

Wrap the handler Django builds, in `wsgi.py` or `asgi.py`:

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

Build the `Guard` after `DJANGO_SETTINGS_MODULE` is set if it reads
Django's settings. `runserver` uses `wsgi.py` too.

## Flask

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI and Starlette

`add_middleware()` passes the application as `app`, and the other
arguments by name:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Starlette is the same (`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` works too). Middleware added last runs first, so add
Shieldon's after the others.

## Litestar

```python
from litestar import Litestar
from litestar.middleware import DefineMiddleware
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = Litestar(route_handlers=[...], middleware=[DefineMiddleware(AsgiMiddleware, guard=guard)])
```

## Quart

```python
from quart import Quart
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = Quart(__name__)
app.asgi_app = AsgiMiddleware(app.asgi_app, guard)
```

## Falcon

```python
import falcon
import falcon.asgi
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

from myproject.firewall import guard

app = WsgiMiddleware(falcon.App(), guard)  # WSGI
# app = AsgiMiddleware(falcon.asgi.App(), guard)   # ASGI
```

Add your routes to the Falcon app before you wrap it, or keep a reference
to it.

## Pyramid

```python
from pyramid.config import Configurator
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

with Configurator() as config:
    config.scan()
    app = WsgiMiddleware(config.make_wsgi_app(), guard)
```

## Bottle

```python
import bottle
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = WsgiMiddleware(bottle.default_app(), guard)
bottle.run(app=app)
```

## Sanic

Sanic's own server does not run ASGI middleware. Serve the app with an
ASGI server (Uvicorn, Hypercorn) and wrap it:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp and other servers

For a server that speaks neither WSGI nor ASGI, use `Guard` directly:
build the Visitor with `VisitorFactory.from_request()`, answer the
challenge form without inspecting it, and run the synchronous calls in a
thread so the event loop never waits on the database:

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

`Guard.respond()` and `Guard.answer()` are the whole answer: the status,
the headers (with `Retry-After` and `Location` when there are any) and
the body. For an app mounted below a prefix, pass the prefix as `base`
to both, so the form posts below it too.

## Mount points

The challenge form posts to `/shieldon/challenge` below the app's mount
point (SCRIPT_NAME, or the ASGI `root_path` that `uvicorn --root-path`
sets), and the middleware answers it before your routes are reached:
you add no route. Give `Guard(challenge_path=...)` another path if that
one is taken.

## Sessions and proxies

Both adapters take two more arguments:

- `visitors`: the `VisitorFactory` that reads the client's address.
  Behind a load balancer or a CDN, list it, or every visitor looks like
  the proxy:
  `VisitorFactory(trusted_proxies=["10.0.0.0/8"])`, or
  `VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` behind Cloudflare
  (also `AWS`, `GOOGLE`, `AZURE`).
- Behind nginx on a Unix socket (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`), the server sees no client address at all, and
  every request raises `ValueError`. Have nginx send
  `X-Forwarded-For` and use `VisitorFactory(trust_unix_socket=True)`.
- `session_id`: a function that reads the visitor's session id from the
  WSGI environ or the ASGI scope, for `MultiSessionFilter` and
  `SessionLimitFilter`. For a session cookie:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

For ASGI, read the `cookie` header from `scope["headers"]` the same way.

## Settings changed at run time

Both adapters take a function in place of the `Guard`, called once per
request, so a Guard rebuilt from new settings applies from the next
request on; see
[Settings and actions](settings-and-actions.md#applying-changes-without-a-restart).
