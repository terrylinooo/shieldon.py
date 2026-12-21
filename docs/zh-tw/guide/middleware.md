# 中介軟體與框架

[所有文件](README.md)

Shieldon 只提供兩個轉接器，沒有任何專屬於特定框架的程式碼：
`shieldon.middleware.WsgiMiddleware`（PEP 3333）與
`shieldon.middleware.AsgiMiddleware`（ASGI 3）。下列每個框架都執行在這兩種協定之一上，因此做法永遠相同：在啟動時建立一次 `Guard`，然後包住應用程式。不需要安裝額外的套件。本頁說明中介軟體會回應什麼、各框架的設定方式、掛載點、工作階段、用戶端位址、執行期間變更的設定，以及如何在您自己的程式碼中依據判定結果處理請求。

- [中介軟體會回應什麼](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI 與 Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp 與其他伺服器](#aiohttp-and-other-servers)
- [掛載點](#mount-points)
- [工作階段](#sessions)
- [用戶端位址](#the-client-address)
- [執行期間變更的設定](#settings-changed-at-run-time)
- [自行依據判定結果處理](#acting-on-the-verdict-yourself)

以下範例都從您自己的模組匯入 `guard`，該模組的建立方式請參閱[安裝指南](installation.md#build-the-firewall)：

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

請將防火牆放在最外層，讓它在任何實際處理工作（工作階段、身分驗證、資料庫）之前執行。

## 中介軟體會回應什麼 {#what-the-middleware-answers}

中介軟體會檢查每一筆 HTTP 請求與 WebSocket 握手：

- 被允許的請求會原封不動地交給您的應用程式。
- **deny**：回傳 403 封鎖頁面。**queue**：回傳 503 頁面。當判定結果指出何時可以再來時，兩者都會帶上 `Retry-After`（對於剛觸發過濾器的訪客，即為暫時封鎖的時間長度）。
- **challenge**：回傳含有驗證碼的 403 頁面，其表單會 POST 到應用程式掛載點下的 `/shieldon/challenge`（`Guard.CHALLENGE_PATH`，或您傳給 `Guard` 的 `challenge_path`），並將要返回的頁面放在 `return` 欄位中。中介軟體會自行回應這個 POST，且不會檢查它，與 PHP 套件的驗證挑戰路由相同：一次作答絕不會被算成遭封鎖訪客的又一筆請求，也絕不會被記錄為一次遭攔截的造訪。`ResolveChallenge` 負責檢查答案。答對：解除暫時封鎖、計數歸零，並將訪客重新導向（303）至原本要求的頁面。答錯：再次顯示表單並告知答錯（422）。位址遭永久封鎖的訪客會被送回該頁面，由防火牆顯示封鎖頁面：驗證碼絕不會解除永久封鎖。
- **challenge 但沒有驗證碼**（未提供 `captcha`）：顯示封鎖頁面。
- 被拒絕的 WebSocket 握手會在接受之前關閉（伺服器回應 403）。

每個頁面都會附帶 `Cache-Control: no-store`。只有驗證挑戰表單會讀取請求內容，且僅接受最多 64 KiB（`Guard.MAX_FORM_BYTES`）的 `application/x-www-form-urlencoded`；其他任何請求的內容都交由您的應用程式處理。驗證碼通過後的重新導向會留在您的網站內：凡不是從根目錄開始的單純路徑（含有 scheme、`//host`、反斜線或空白字元）都會變成 `/`。

判定結果會留給您的應用程式，放在 `environ["shieldon.verdict"]`（WSGI）或 `scope["state"]["shieldon.verdict"]`（ASGI；在 Starlette 中為 `request.state`），鍵名即為 `Guard.VERDICT`。已經帶有判定結果的請求不會再被檢查一次，因此將應用程式包兩層也不會讓請求被重複計數。

ASGI 中介軟體會在工作執行緒（`asyncio.to_thread`）中執行檢查與回應，讓事件迴圈永遠不必等待資料庫；也因此儲存區與驗證碼會在多個執行緒中使用：請以 `check_same_thread=False` 開啟 SQLite 連線（`Database` 會將陳述式序列化執行），或為每個儲存區提供各自的執行緒安全連線。頁面由 `Guard` 繪製；若要讓頁面符合您網站的風格，請參閱[組態設定](configuration.md#the-pages-visitors-see)。

## Django {#django}

在 `wsgi.py` 或 `asgi.py` 中包住 Django 建立的處理器：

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

如果 `Guard` 會讀取 Django 的設定，請在設定好 `DJANGO_SETTINGS_MODULE` 之後再建立它。`runserver` 同樣會使用 `wsgi.py`。

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI 與 Starlette {#fastapi-and-starlette}

`add_middleware()` 會以 `app` 傳入應用程式，其他參數則以名稱傳入：

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Starlette 的做法相同（`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` 也可以）。最後加入的中介軟體會最先執行，因此請在其他中介軟體之後再加入 Shieldon。

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

請如上所示包住整個應用程式。Litestar 只會對符合某條路由的請求執行傳給它的中介軟體（`middleware=[DefineMiddleware(...)]`），因此若以這種方式註冊，Shieldon 永遠看不到驗證挑戰表單的 `POST`，訪客永遠無法通過驗證碼，而且沒有對應路由的路徑（`/.env`、蜜罐陷阱）也永遠不會被檢查。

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

請在包住 Falcon 應用程式之前先加入路由，或保留一個指向它的參照。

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

Sanic 內建的伺服器不會執行 ASGI 中介軟體。請改用 ASGI 伺服器（Uvicorn、Hypercorn）提供應用程式，並將它包起來：

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp 與其他伺服器 {#aiohttp-and-other-servers}

對於既不支援 WSGI 也不支援 ASGI 的伺服器，請直接使用 `Guard`：以 `VisitorFactory.from_request()` 建立 Visitor，回應驗證挑戰表單時不檢查它，並在執行緒中執行同步呼叫，讓事件迴圈永遠不必等待資料庫：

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

`Guard.respond()` 與 `Guard.answer()` 會提供完整的回應：狀態碼、標頭（有 `Retry-After` 與 `Location` 時會一併帶上）以及內容。對於掛載在某個前綴之下的應用程式，請將該前綴以 `base` 傳給兩者，讓表單也 POST 到該前綴之下。

## 掛載點 {#mount-points}

驗證挑戰表單會 POST 到應用程式掛載點（`SCRIPT_NAME`，或由 `uvicorn --root-path` 設定的 ASGI `root_path`）下的 `/shieldon/challenge`，而中介軟體會在請求抵達您的路由之前就回應它：您不需要新增任何路由。如果這個路徑已被占用，請透過 `Guard(challenge_path=...)` 指定其他路徑。

若要讓某些路由不經過防火牆（例如用戶端無法通過驗證碼的 API），請只包住網站中需要防火牆保護的部分，並以您框架的分派器將其餘部分掛載在旁邊。

## 工作階段 {#sessions}

`MultiSessionFilter` 與 `SessionLimitFilter` 以工作階段為單位計數。兩個轉接器都接受一個 `session_id` 函式，用來從 WSGI environ 或 ASGI scope 讀取訪客的工作階段 ID。以工作階段 Cookie 為例：

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

若使用 ASGI，請以同樣的方式從 `scope["headers"]` 讀取 `cookie` 標頭。過濾器只會計算 ID，絕不會讀取工作階段中儲存的內容，並以 SHA-256 雜湊值儲存 ID。

## 用戶端位址 {#the-client-address}

兩個轉接器的第三個參數都是 `VisitorFactory`，負責讀取用戶端的位址。若您的網站位於負載平衡器或 CDN 後方，請將其列出，否則所有訪客看起來都會像是代理伺服器：
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`；位於 Cloudflare 後方時則使用 `VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)`（另有 `AWS`、`GOOGLE`、`AZURE`）；請參閱[安裝指南](installation.md#behind-a-cdn-or-a-load-balancer)。

沒有用戶端位址（`REMOTE_ADDR`，或 ASGI scope 的 `client`）的請求會引發 `ValueError`：防火牆沒有位址就無法運作。代理伺服器透過 Unix socket 連到伺服器時（nginx 位於 `gunicorn --bind unix:...` 或 `uvicorn --uds ...` 前方）就會發生這種情況：請讓代理伺服器送出用戶端位址（在 nginx 中設定 `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`），並信任該 socket：`VisitorFactory(trust_unix_socket=True)` 會在連線對象沒有位址時，從標頭讀取位址。請僅在除了您的代理伺服器之外沒有任何程式能連到該 socket 時才這麼做。

## 執行期間變更的設定 {#settings-changed-at-run-time}

兩個轉接器都能以一個函式取代 `Guard`，該函式會在每筆請求時呼叫一次，因此依新設定重新建立的 Guard 會從下一筆請求開始生效；請參閱[組態設定](configuration.md#applying-changes-without-a-restart)。

## 自行依據判定結果處理 {#acting-on-the-verdict-yourself}

中介軟體只是一層薄薄的包裝；您可以在自己的 view 或處理器中做到它所做的事。以下是寫成程式碼的相同流程：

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

而在表單所 POST 的路由上，請不要檢查請求（否則每次作答都會被算成多一筆請求）：

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

請使用 `verdict.is_allowed()` 判斷判定結果，而不是將它與允許的判定結果比較：沒有任何階段做出決定的請求，會以專屬的判定結果（`Verdict.undecided_allow()`）被允許。

## 延伸閱讀 {#see-also}

- [安裝指南](installation.md)：建立 `Guard`。
- [組態設定](configuration.md#the-pages-visitors-see)：頁面。
- [驗證碼驅動程式](captcha.md)。
