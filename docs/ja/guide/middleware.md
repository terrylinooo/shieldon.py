# ミドルウェアとフレームワーク

[すべてのドキュメント](README.md)

Shieldon が提供するのは 2 つのアダプターだけで、フレームワーク固有のものはありません：
`shieldon.middleware.WsgiMiddleware`（PEP 3333）と
`shieldon.middleware.AsgiMiddleware`（ASGI 3）です。以下のフレームワークはいずれもこの 2 つのプロトコルのどちらかで動作するため、手順は常に同じです：起動時に `Guard` を 1 度だけ構築し、アプリケーションをラップします。追加のパッケージは不要です。このページでは、ミドルウェアが返す応答、各フレームワークでの手順、マウントポイント、セッション、クライアントのアドレス、実行時に変更された設定、そして判定結果を自分のコードで扱う方法について説明します。

- [ミドルウェアが返す応答](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI と Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp とその他のサーバー](#aiohttp-and-other-servers)
- [マウントポイント](#mount-points)
- [セッション](#sessions)
- [クライアントのアドレス](#the-client-address)
- [実行時に変更された設定](#settings-changed-at-run-time)
- [判定結果を自分で扱う](#acting-on-the-verdict-yourself)

各手順では、[インストール](installation.md#build-the-firewall)のとおりに構築した独自モジュールから `guard` をインポートします：

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

ファイアウォールは最も外側に配置し、実際の処理を行うもの（セッション、認証、データベース）よりも先に実行されるようにしてください。

## ミドルウェアが返す応答 {#what-the-middleware-answers}

ミドルウェアはすべての HTTP リクエストと WebSocket ハンドシェイクを検査します：

- 許可されたリクエストは、何も変更されずにアプリケーションへ渡されます。
- **deny** の場合は 403 のブロックページ、**queue** の場合は 503 のページを返します。判定結果に再訪のタイミングが含まれる場合は、どちらも `Retry-After` を付けます（フィルターに引っかかったばかりの訪問者であれば、一時的な BAN の期間です）。
- **challenge** の場合は CAPTCHA を含む 403 ページを返します。フォームはアプリのマウントポイント配下の `/shieldon/challenge`（`Guard.CHALLENGE_PATH`、または `Guard` に渡した `challenge_path`）へ POST し、戻り先のページはフィールド `return` に入ります。この POST には、PHP 版パッケージのチャレンジルートと同様に、ミドルウェア自身が検査せずに応答します：回答が BAN された訪問者からのリクエストとして 1 回分カウントされることはなく、ブロックされたアクセスとしてログに記録されることもありません。回答は `ResolveChallenge` が確認します。正解の場合は一時的な BAN が解除され、カウントがリセットされ、訪問者は要求したページへリダイレクト（303）されます。不正解の場合は、その旨を示したフォームが再度表示されます（422）。アドレスが永久 BAN されている訪問者はページへ戻され、そこでファイアウォールがブロックページを表示します：CAPTCHA で永久 BAN が解除されることはありません。
- **CAPTCHA なしの challenge**（`captcha` を渡していない場合）：ブロックページを返します。
- 拒否された WebSocket ハンドシェイクは、受け入れる前に閉じられます（サーバーは 403 を返します）。

すべてのページは `Cache-Control: no-store` 付きで送信されます。ボディを読み取るのはチャレンジフォームの場合だけで、それも最大 64 KiB（`Guard.MAX_FORM_BYTES`）の `application/x-www-form-urlencoded` に限られます。それ以外のリクエストのボディはアプリケーションに任されます。CAPTCHA 正解後のリダイレクト先はあなたのサイト内に限られます：ルートからの単純なパスでないもの（スキーム、`//host`、バックスラッシュ、空白文字）は `/` になります。

判定結果は、アプリケーション向けに `environ["shieldon.verdict"]`（WSGI）または `scope["state"]["shieldon.verdict"]`（ASGI。Starlette では `request.state`）に格納されます。キーは `Guard.VERDICT` です。すでに判定結果を持つリクエストは再検査されないため、アプリを 2 重にラップしてもリクエストが 2 回カウントされることはありません。

ASGI ミドルウェアは検査と応答をワーカースレッド（`asyncio.to_thread`）で実行するため、イベントループがデータベースを待つことはありません。その代わり、ストアと CAPTCHA は複数のスレッドから使われます：SQLite の接続は `check_same_thread=False` で開くか（`Database` がステートメントを直列化します）、各ストアにスレッドセーフな専用の接続を渡してください。ページは `Guard` が描画します。サイトのスタイルに合わせて描画するには[設定](configuration.md#the-pages-visitors-see)を参照してください。

## Django {#django}

Django が構築するハンドラーを、`wsgi.py` または `asgi.py` でラップします：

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

`Guard` が Django の設定を読み込む場合は、`DJANGO_SETTINGS_MODULE` が設定された後に構築してください。`runserver` も `wsgi.py` を使用します。

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI と Starlette {#fastapi-and-starlette}

`add_middleware()` はアプリケーションを `app` として渡し、その他の引数はキーワードで渡します：

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Starlette でも同じです（`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` でも動作します）。最後に追加したミドルウェアが最初に実行されるため、Shieldon のミドルウェアは他のものの後に追加してください。

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

上記のように、アプリケーション全体をラップしてください。Litestar は渡されたミドルウェア（`middleware=[DefineMiddleware(...)]`）をルートに一致したリクエストに対してのみ実行します。そのため、この方法で登録すると Shieldon がチャレンジフォームの `POST` を受け取れず、訪問者は CAPTCHA を解くことができません。また、ルートのないパス（`/.env` やハニーポットのトラップ）は一切検査されません。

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

ラップする前に Falcon アプリへルートを追加するか、Falcon アプリへの参照を保持しておいてください。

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

Sanic 独自のサーバーは ASGI ミドルウェアを実行しません。ASGI サーバー（Uvicorn、Hypercorn）でアプリを配信し、ラップしてください：

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp とその他のサーバー {#aiohttp-and-other-servers}

WSGI にも ASGI にも対応していないサーバーでは、`Guard` を直接使用します：`VisitorFactory.from_request()` で Visitor を構築し、チャレンジフォームには検査せずに応答し、イベントループがデータベースを待たないよう同期呼び出しをスレッドで実行します：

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

`Guard.respond()` と `Guard.answer()` が応答のすべてです：ステータス、ヘッダー（必要に応じて `Retry-After` と `Location` を含む）、そしてボディです。プレフィックス配下にマウントされたアプリでは、フォームの POST 先もその配下になるよう、両方にプレフィックスを `base` として渡してください。

## マウントポイント {#mount-points}

チャレンジフォームはアプリのマウントポイント（`SCRIPT_NAME`、または `uvicorn --root-path` が設定する ASGI の `root_path`）配下の `/shieldon/challenge` へ POST し、ミドルウェアがルートに到達する前に応答します：ルートを追加する必要はありません。このパスがすでに使われている場合は、`Guard(challenge_path=...)` で別のパスを指定してください。

一部のルートをファイアウォールの対象外にしたい場合（たとえば、クライアントが CAPTCHA を解けない API）は、ファイアウォールで保護すべきサイトの部分だけをラップし、残りはフレームワークのディスパッチャーでその横にマウントしてください。

## セッション {#sessions}

`MultiSessionFilter` と `SessionLimitFilter` はセッション単位でカウントします。どちらのアダプターも、WSGI の environ または ASGI の scope から訪問者のセッション ID を読み取る `session_id` 関数を受け取ります。セッション Cookie の場合：

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

ASGI の場合は、同じ方法で `scope["headers"]` から `cookie` ヘッダーを読み取ってください。フィルターがカウントするのは ID だけでセッションの中身は扱わず、ID は SHA-256 ハッシュとして保存されます。

## クライアントのアドレス {#the-client-address}

どちらのアダプターも、3 番目の引数としてクライアントのアドレスを読み取る `VisitorFactory` を受け取ります。ロードバランサーや CDN の背後では、それらを登録してください。そうしないと、すべての訪問者がプロキシに見えてしまいます：
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`、Cloudflare の背後であれば
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)`（`AWS`、`GOOGLE`、`AZURE` も利用可能）です。[インストール](installation.md#behind-a-cdn-or-a-load-balancer)を参照してください。

クライアントのアドレス（`REMOTE_ADDR`、または ASGI scope の `client`）を持たないリクエストは `ValueError` を送出します：ファイアウォールはアドレスなしでは動作できません。これは Unix ソケット経由でサーバーに接続するプロキシの背後（`gunicorn --bind unix:...` や `uvicorn --uds ...` の前段の nginx）で起こります：プロキシにクライアントのアドレスを送らせ（nginx では `proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`）、ソケットを信頼してください：`VisitorFactory(trust_unix_socket=True)` は、接続相手がアドレスを持たない場合にヘッダーからアドレスを読み取ります。これは、プロキシ以外の何物もソケットに到達できない場合にのみ行ってください。

## 実行時に変更された設定 {#settings-changed-at-run-time}

どちらのアダプターも、`Guard` の代わりにリクエストごとに 1 回呼び出される関数を受け取ることができます。これにより、新しい設定から再構築した Guard が次のリクエストから適用されます。[設定](configuration.md#applying-changes-without-a-restart)を参照してください。

## 判定結果を自分で扱う {#acting-on-the-verdict-yourself}

ミドルウェアは薄いレイヤーにすぎず、それが行う処理はビューや独自のハンドラーでも実行できます。同じ流れを書き出すと次のとおりです：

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

フォームの POST 先のルートでは検査を行わないでください（行うと、回答のたびにリクエストが 1 回分カウントされます）：

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

判定結果は、許可の判定結果と比較するのではなく、`verdict.is_allowed()` で判定してください：どのステージも判定を下さなかったリクエストは、専用の判定結果（`Verdict.undecided_allow()`）で許可されます。

## 関連項目 {#see-also}

- [インストール](installation.md)：`Guard` の構築。
- [設定](configuration.md#the-pages-visitors-see)：ページ。
- [CAPTCHA ドライバー](captcha.md)。
