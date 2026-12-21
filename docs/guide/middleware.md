# Middleware and frameworks

[All documentation](README.md)

Shieldon ships two adapters and nothing framework-specific:
`shieldon.middleware.WsgiMiddleware` (PEP 3333) and
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Every framework below runs
on one of the two protocols, so the recipe is always the same: build the
`Guard` once, at start-up, and wrap the application. No extra package is
needed. This page covers what the middleware answers, the recipe for each
framework, mount points, sessions, the client's address, settings changed
at run time, and acting on the verdict in your own code.

- [What the middleware answers](#what-the-middleware-answers)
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
- [Sessions](#sessions)
- [The client address](#the-client-address)
- [Settings changed at run time](#settings-changed-at-run-time)
- [Acting on the verdict yourself](#acting-on-the-verdict-yourself)

The recipes import `guard` from a module of your own, built as in
[Installation](installation.md#build-the-firewall):

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Put the firewall outermost, so it runs before anything that does real
work (sessions, authentication, the database).

## What the middleware answers

The middleware inspects every HTTP request and WebSocket handshake:

- An allowed request goes on to your application, untouched.
- **deny**: a 403 block page. **queue**: a 503 page. Both carry
  `Retry-After` when the verdict says when to come back (for a visitor
  who just tripped a filter, the length of the temporary ban).
- **challenge**: a 403 page with the CAPTCHA, in a form that posts to
  `/shieldon/challenge` (`Guard.CHALLENGE_PATH`, or the `challenge_path`
  you give `Guard`), below the app's mount point, with the page to go
  back to in the field `return`. The middleware answers that POST itself,
  without inspecting it, as the PHP package's challenge route does: an
  answer never counts as one more request from a banned visitor, and is
  never logged as a blocked visit. `ResolveChallenge` checks it. Solved:
  the temporary ban is lifted, the counts start over, and the visitor is
  redirected (303) to the page they asked for. Wrong: the form again,
  saying so (422). A visitor whose address is banned for good is sent
  back to the page, where the firewall shows the block page: a CAPTCHA
  never lifts a permanent ban.
- **challenge without a CAPTCHA** (no `captcha` given): the block page.
- A refused WebSocket handshake is closed before it is accepted (the
  server answers 403).

Every page goes out with `Cache-Control: no-store`. The body is read only
for the challenge form, and only as `application/x-www-form-urlencoded`
of at most 64 KiB (`Guard.MAX_FORM_BYTES`); the request body of any other
request is left to your application. The redirect after a solved CAPTCHA
stays on your site: anything that is not a plain path from the root (a
scheme, `//host`, a backslash, white space) becomes `/`.

The verdict is left for your application in `environ["shieldon.verdict"]`
(WSGI) or `scope["state"]["shieldon.verdict"]` (ASGI, `request.state` in
Starlette), `Guard.VERDICT` being the key. A request that already holds
one is not inspected again, so wrapping an app twice does not count its
requests twice.

The ASGI middleware runs the inspection and the answer in a worker
thread (`asyncio.to_thread`), so the event loop never waits on the
database, and the stores and the CAPTCHA are used from several threads:
open the SQLite connection with `check_same_thread=False` (`Database`
serializes the statements), or give each store a thread-safe connection
of its own. The pages are drawn by `Guard`; see
[Configuration](configuration.md#the-pages-visitors-see) to draw them in
your site's style.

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
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Wrap the whole application, as above. Litestar runs the middleware it is
given (`middleware=[DefineMiddleware(...)]`) only for requests that match
a route, so registered that way Shieldon never sees the challenge form's
`POST`, a visitor can never solve the CAPTCHA, and a path with no route
(`/.env`, a honeypot trap) is never inspected.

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
# bottle.run(app=app)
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
point (`SCRIPT_NAME`, or the ASGI `root_path` that `uvicorn --root-path`
sets), and the middleware answers it before your routes are reached:
you add no route. Give `Guard(challenge_path=...)` another path if that
one is taken.

To keep some routes out of the firewall (an API whose clients cannot
solve a CAPTCHA, for example), wrap only the part of your site the
firewall should guard, and mount the rest beside it with your
framework's dispatcher.

## Sessions

`MultiSessionFilter` and `SessionLimitFilter` count by session. Both
adapters take a `session_id` function that reads the visitor's session id
from the WSGI environ or the ASGI scope. For a session cookie:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

For ASGI, read the `cookie` header from `scope["headers"]` the same way.
The filters count the id, never what the session holds, and store it as
a SHA-256 hash.

## The client address

Both adapters take a `VisitorFactory` as their third argument, the one
that reads the client's address. Behind a load balancer or a CDN, list
it, or every visitor looks like the proxy:
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`, or
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` behind Cloudflare (also
`AWS`, `GOOGLE`, `AZURE`); see
[Installation](installation.md#behind-a-cdn-or-a-load-balancer).

A request without a client address (`REMOTE_ADDR`, or the ASGI scope's
`client`) raises `ValueError`: the firewall cannot work without one. That
is what happens behind a proxy that reaches the server over a Unix socket
(nginx in front of `gunicorn --bind unix:...` or `uvicorn --uds ...`):
have the proxy send the client's address
(`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` in
nginx) and trust the socket: `VisitorFactory(trust_unix_socket=True)`
reads the address from the header when the peer has none. Do so only
when nothing but your proxy can reach the socket.

## Settings changed at run time

Both adapters take a function in place of the `Guard`, called once per
request, so a Guard rebuilt from new settings applies from the next
request on; see
[Configuration](configuration.md#applying-changes-without-a-restart).

## Acting on the verdict yourself

The middleware is a thin layer; you can do what it does in a view or a
handler of your own. The same flow, written out:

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

And on the route the form posts to, which you do not inspect (or each
answer counts as one more request):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Test a verdict with `verdict.is_allowed()`, not by comparing it with an
allow verdict: a request no stage decides is allowed with a verdict of
its own (`Verdict.undecided_allow()`).

## See also

- [Installation](installation.md): building the `Guard`.
- [Configuration](configuration.md#the-pages-visitors-see): the pages.
- [CAPTCHA drivers](captcha.md).
