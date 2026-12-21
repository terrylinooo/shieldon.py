# 中间件与框架

[全部文档](README.md)

Shieldon 只提供两个适配器，不包含任何框架专用代码：
`shieldon.middleware.WsgiMiddleware`（PEP 3333）和
`shieldon.middleware.AsgiMiddleware`（ASGI 3）。下文介绍的每个框架都运行在这两种协议之一上，因此用法始终相同：在启动时构建一次 `Guard`，然后用它包装应用。无需安装额外的包。本页介绍中间件如何响应请求、各框架的接入方法、挂载点、会话、客户端地址、运行时修改的设置，以及如何在自己的代码中根据判定结果进行处理。

- [中间件如何响应](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI 与 Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp 与其他服务器](#aiohttp-and-other-servers)
- [挂载点](#mount-points)
- [会话](#sessions)
- [客户端地址](#the-client-address)
- [运行时修改的设置](#settings-changed-at-run-time)
- [自行处理判定结果](#acting-on-the-verdict-yourself)

以下示例都会从你自己的模块中导入 `guard`，其构建方式参见[安装](installation.md#build-the-firewall)：

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

请把防火墙放在最外层，让它在任何执行实际工作的组件（会话、身份验证、数据库）之前运行。

## 中间件如何响应 {#what-the-middleware-answers}

中间件会检查每一个 HTTP 请求和 WebSocket 握手：

- 被放行的请求原样交给你的应用处理。
- **deny**：返回 403 拦截页面。**queue**：返回 503 页面。当判定结果指明了何时可以重试时，两者都会带上 `Retry-After`（对于刚触发过滤器的访客，即临时封禁的时长）。
- **challenge**：返回带有验证码的 403 页面，其中的表单会提交到应用挂载点下的 `/shieldon/challenge`（即 `Guard.CHALLENGE_PATH`，或你传给 `Guard` 的 `challenge_path`），并在 `return` 字段中携带要返回的页面。中间件会自行响应该 POST 请求而不对其进行检查，这与 PHP 版扩展包的质询路由一致：提交答案永远不会被算作已封禁访客的又一次请求，也永远不会被记录为一次被拦截的访问。由 `ResolveChallenge` 负责校验答案。验证通过：解除临时封禁、计数清零，并将访客重定向（303）回其原本请求的页面。答案错误：再次显示表单并提示错误（422）。对于地址已被永久封禁的访客，则会被送回原页面，由防火墙显示拦截页面：验证码永远不会解除永久封禁。
- **没有验证码的 challenge**（未提供 `captcha`）：显示拦截页面。
- 被拒绝的 WebSocket 握手会在被接受之前关闭（服务器返回 403）。

所有页面都带有 `Cache-Control: no-store`。只有质询表单会读取请求体，且仅接受不超过 64 KiB（`Guard.MAX_FORM_BYTES`）的 `application/x-www-form-urlencoded`；其他请求的请求体都留给你的应用处理。验证码通过后的重定向始终停留在你的站点内：任何不是从根目录开始的普通路径（包含 scheme、`//host`、反斜杠或空白字符）都会变为 `/`。

判定结果会留给你的应用使用，位于 `environ["shieldon.verdict"]`（WSGI）或 `scope["state"]["shieldon.verdict"]`（ASGI，在 Starlette 中为 `request.state`），键名即 `Guard.VERDICT`。已经带有判定结果的请求不会被再次检查，因此即使把应用包装两次，其请求也不会被重复计数。

ASGI 中间件会在工作线程中（`asyncio.to_thread`）执行检查和响应，因此事件循环永远不会等待数据库；同时存储和验证码会被多个线程使用：打开 SQLite 连接时请使用 `check_same_thread=False`（`Database` 会将语句串行化执行），或为每个存储提供各自的线程安全连接。页面由 `Guard` 绘制；如需让页面符合你的站点风格，请参阅[配置](configuration.md#the-pages-visitors-see)。

## Django {#django}

在 `wsgi.py` 或 `asgi.py` 中包装 Django 构建的处理程序：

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

如果 `Guard` 需要读取 Django 的设置，请在设置好 `DJANGO_SETTINGS_MODULE` 之后再构建它。`runserver` 同样会使用 `wsgi.py`。

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI 与 Starlette {#fastapi-and-starlette}

`add_middleware()` 会把应用作为 `app` 传入，其他参数则按名称传入：

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Starlette 的用法相同（也可以写成 `Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])`）。最后添加的中间件最先运行，因此请在其他中间件之后添加 Shieldon。

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

请像上面这样包装整个应用。Litestar 只会对匹配到路由的请求运行传给它的中间件（`middleware=[DefineMiddleware(...)]`），因此若以这种方式注册，Shieldon 永远看不到质询表单的 `POST`，访客也就永远无法完成验证码，而且没有对应路由的路径（`/.env`、蜜罐陷阱）也永远不会被检查。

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

请在包装之前向 Falcon 应用添加路由，或者保留对它的引用。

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

Sanic 自带的服务器不会运行 ASGI 中间件。请使用 ASGI 服务器（Uvicorn、Hypercorn）运行应用，并对其进行包装：

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp 与其他服务器 {#aiohttp-and-other-servers}

对于既不支持 WSGI 也不支持 ASGI 的服务器，请直接使用 `Guard`：用 `VisitorFactory.from_request()` 构建 Visitor，在不检查的情况下响应质询表单，并在线程中执行同步调用，使事件循环永远不必等待数据库：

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

`Guard.respond()` 和 `Guard.answer()` 返回的就是完整的响应：状态码、响应头（如有则包含 `Retry-After` 和 `Location`）以及响应体。如果应用挂载在某个前缀之下，请把该前缀作为 `base` 传给这两个方法，让表单也提交到该前缀之下。

## 挂载点 {#mount-points}

质询表单会提交到应用挂载点（`SCRIPT_NAME`，或由 `uvicorn --root-path` 设置的 ASGI `root_path`）下的 `/shieldon/challenge`，中间件会在请求到达你的路由之前响应它：你无需添加任何路由。如果该路径已被占用，可以通过 `Guard(challenge_path=...)` 指定其他路径。

如果要让某些路由不经过防火墙（例如客户端无法完成验证码的 API），请只包装需要防火墙保护的那部分站点，再通过框架的调度器把其余部分挂载在旁边。

## 会话 {#sessions}

`MultiSessionFilter` 和 `SessionLimitFilter` 按会话计数。两个适配器都接受一个 `session_id` 函数，用于从 WSGI environ 或 ASGI scope 中读取访客的会话 ID。以会话 Cookie 为例：

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

对于 ASGI，请用同样的方式从 `scope["headers"]` 中读取 `cookie` 请求头。这些过滤器只统计会话 ID，从不读取会话中保存的内容，并以 SHA-256 哈希的形式存储 ID。

## 客户端地址 {#the-client-address}

两个适配器的第三个参数都是 `VisitorFactory`，它负责读取客户端地址。如果应用位于负载均衡器或 CDN 之后，请把它们列为可信代理，否则所有访客看起来都会是代理本身：
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`；位于 Cloudflare 之后时则使用
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)`（也支持 `AWS`、`GOOGLE`、`AZURE`）；详见[安装](installation.md#behind-a-cdn-or-a-load-balancer)。

没有客户端地址（`REMOTE_ADDR`，或 ASGI scope 中的 `client`）的请求会抛出 `ValueError`：防火墙离不开客户端地址。当代理通过 Unix 套接字连接服务器时（nginx 位于 `gunicorn --bind unix:...` 或 `uvicorn --uds ...` 之前），就会出现这种情况：请让代理发送客户端地址（在 nginx 中设置 `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`），并信任该套接字：`VisitorFactory(trust_unix_socket=True)` 会在对端没有地址时从该请求头中读取地址。只有当除了你的代理之外没有任何程序能访问该套接字时，才应这样做。

## 运行时修改的设置 {#settings-changed-at-run-time}

两个适配器都可以接受一个函数来代替 `Guard`，该函数在每次请求时调用一次，因此根据新设置重新构建的 Guard 会从下一次请求开始生效；详见[配置](configuration.md#applying-changes-without-a-restart)。

## 自行处理判定结果 {#acting-on-the-verdict-yourself}

中间件只是很薄的一层；你可以在自己的视图或处理程序中完成它所做的事情。下面完整写出同样的流程：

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

在表单提交到的路由上则这样处理，且不要对该路由进行检查（否则每次提交答案都会被算作一次新的请求）：

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

请用 `verdict.is_allowed()` 判断判定结果，而不要将其与某个放行判定进行比较：没有任何阶段作出决定的请求，会以它自己的判定结果（`Verdict.undecided_allow()`）放行。

## 延伸阅读 {#see-also}

- [安装](installation.md)：构建 `Guard`。
- [配置](configuration.md#the-pages-visitors-see)：页面。
- [验证码驱动](captcha.md)。
