# 미들웨어와 프레임워크

[전체 문서](README.md)

Shieldon은 어댑터 두 개만 제공하며 특정 프레임워크 전용 코드는 없습니다.
`shieldon.middleware.WsgiMiddleware`(PEP 3333)와
`shieldon.middleware.AsgiMiddleware`(ASGI 3)입니다. 아래의 모든 프레임워크는
이 두 프로토콜 중 하나로 동작하므로 방법은 언제나 같습니다. 시작 시점에
`Guard`를 한 번 만들고 애플리케이션을 감싸면 됩니다. 추가 패키지는 필요하지
않습니다. 이 페이지에서는 미들웨어가 어떻게 응답하는지, 프레임워크별 적용 방법,
마운트 지점, 세션, 클라이언트 주소, 실행 중 변경된 설정, 그리고 판정 결과를
직접 코드에서 처리하는 방법을 다룹니다.

- [미들웨어의 응답](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI와 Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp와 그 밖의 서버](#aiohttp-and-other-servers)
- [마운트 지점](#mount-points)
- [세션](#sessions)
- [클라이언트 주소](#the-client-address)
- [실행 중 변경된 설정](#settings-changed-at-run-time)
- [판정 결과를 직접 처리하기](#acting-on-the-verdict-yourself)

아래 예제들은 [설치](installation.md#build-the-firewall)에서 설명한 대로 만든
직접 작성한 모듈에서 `guard`를 가져옵니다.

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

방화벽은 가장 바깥쪽에 두어 실제 작업을 하는 모든 것(세션, 인증, 데이터베이스)보다
먼저 실행되도록 하세요.

## 미들웨어의 응답 {#what-the-middleware-answers}

미들웨어는 모든 HTTP 요청과 WebSocket 핸드셰이크를 검사합니다.

- 허용된 요청은 아무것도 바뀌지 않은 채 애플리케이션으로 전달됩니다.
- **deny**: 403 차단 페이지. **queue**: 503 페이지. 판정 결과에 언제 다시
  오면 되는지가 담겨 있으면 두 경우 모두 `Retry-After`를 함께 보냅니다(필터에
  방금 걸린 방문자라면 임시 차단 기간입니다).
- **challenge**: CAPTCHA가 담긴 403 페이지입니다. 폼은 앱의 마운트 지점 아래
  `/shieldon/challenge`(`Guard.CHALLENGE_PATH`, 또는 `Guard`에 지정한
  `challenge_path`)로 POST하며, 돌아갈 페이지는 `return` 필드에 담깁니다.
  미들웨어는 PHP 패키지의 챌린지 라우트와 마찬가지로 이 POST를 검사하지 않고 직접
  응답합니다. 따라서 답변 제출이 차단된 방문자의 요청 한 건으로 집계되거나
  차단된 방문으로 기록되는 일은 없습니다. 답변은 `ResolveChallenge`가 확인합니다.
  풀었다면 임시 차단이 해제되고 집계가 처음부터 다시 시작되며, 방문자는 요청했던
  페이지로 리디렉션(303)됩니다. 틀렸다면 그 사실을 알리는 폼이 다시 표시됩니다(422).
  주소가 영구 차단된 방문자는 원래 페이지로 돌려보내지고, 그곳에서 방화벽이 차단
  페이지를 보여 줍니다. CAPTCHA로 영구 차단이 해제되는 일은 없습니다.
- **CAPTCHA 없는 challenge**(`captcha`를 지정하지 않은 경우): 차단 페이지.
- 거부된 WebSocket 핸드셰이크는 수락되기 전에 닫힙니다(서버는 403으로 응답합니다).

모든 페이지는 `Cache-Control: no-store`와 함께 전송됩니다. 본문은 챌린지 폼에
대해서만, 그리고 최대 64 KiB(`Guard.MAX_FORM_BYTES`)의
`application/x-www-form-urlencoded`일 때만 읽습니다. 그 밖의 요청 본문은
애플리케이션에 맡깁니다. CAPTCHA를 푼 뒤의 리디렉션은 사이트 안에서만 이루어집니다.
루트에서 시작하는 일반 경로가 아닌 것(스킴, `//host`, 백슬래시, 공백 문자)은
모두 `/`로 바뀝니다.

판정 결과는 애플리케이션이 쓸 수 있도록 `environ["shieldon.verdict"]`(WSGI)
또는 `scope["state"]["shieldon.verdict"]`(ASGI, Starlette에서는 `request.state`)에
남겨 두며, 키는 `Guard.VERDICT`입니다. 이미 판정 결과를 가진 요청은 다시 검사하지
않으므로, 앱을 두 번 감싸도 요청이 두 번 집계되지 않습니다.

ASGI 미들웨어는 검사와 응답을 워커 스레드(`asyncio.to_thread`)에서 실행하므로
이벤트 루프가 데이터베이스를 기다리는 일이 없습니다. 대신 저장소와 CAPTCHA를 여러
스레드에서 사용하게 됩니다. SQLite 연결은 `check_same_thread=False`로 여세요
(`Database`가 구문을 직렬화합니다). 또는 각 저장소에 스레드 안전한 전용 연결을
따로 주세요. 페이지는 `Guard`가 그립니다. 사이트 스타일에 맞게 그리려면
[설정](configuration.md#the-pages-visitors-see)을 참고하세요.

## Django {#django}

Django가 만드는 핸들러를 `wsgi.py` 또는 `asgi.py`에서 감쌉니다.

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

`Guard`가 Django 설정을 읽는다면 `DJANGO_SETTINGS_MODULE`이 설정된 뒤에
만드세요. `runserver`도 `wsgi.py`를 사용합니다.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI와 Starlette {#fastapi-and-starlette}

`add_middleware()`는 애플리케이션을 `app`으로 넘기고, 나머지 인수는 이름으로
넘깁니다.

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Starlette도 같습니다(`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])`도 동작합니다). 마지막에 추가한 미들웨어가 가장 먼저 실행되므로
Shieldon은 다른 미들웨어보다 뒤에 추가하세요.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

위와 같이 애플리케이션 전체를 감싸세요. Litestar는 전달받은 미들웨어
(`middleware=[DefineMiddleware(...)]`)를 라우트와 일치하는 요청에 대해서만
실행합니다. 그렇게 등록하면 Shieldon은 챌린지 폼의 `POST`를 받지 못해 방문자가
CAPTCHA를 풀 수 없고, 라우트가 없는 경로(`/.env`, 허니팟 트랩)는 전혀 검사되지
않습니다.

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

Falcon 앱을 감싸기 전에 라우트를 추가하거나, 앱에 대한 참조를 따로 보관해 두세요.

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

Sanic 자체 서버는 ASGI 미들웨어를 실행하지 않습니다. ASGI 서버(Uvicorn,
Hypercorn)로 앱을 서비스하고 앱을 감싸세요.

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp와 그 밖의 서버 {#aiohttp-and-other-servers}

WSGI도 ASGI도 지원하지 않는 서버에서는 `Guard`를 직접 사용합니다.
`VisitorFactory.from_request()`로 Visitor를 만들고, 챌린지 폼은 검사하지 않고
응답하며, 이벤트 루프가 데이터베이스를 기다리지 않도록 동기 호출은 스레드에서
실행합니다.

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

`Guard.respond()`와 `Guard.answer()`가 응답의 전부입니다. 상태 코드, 헤더
(있다면 `Retry-After`와 `Location` 포함), 본문이 모두 들어 있습니다. 접두사 아래에
마운트된 앱이라면 두 메서드 모두에 접두사를 `base`로 넘겨 폼도 그 아래로
POST하도록 하세요.

## 마운트 지점 {#mount-points}

챌린지 폼은 앱의 마운트 지점(`SCRIPT_NAME`, 또는 `uvicorn --root-path`가
설정하는 ASGI `root_path`) 아래의 `/shieldon/challenge`로 POST하며, 미들웨어는
요청이 라우트에 도달하기 전에 직접 응답합니다. 따라서 라우트를 추가할 필요가
없습니다. 이 경로가 이미 사용 중이라면 `Guard(challenge_path=...)`에 다른 경로를
지정하세요.

일부 라우트를 방화벽에서 제외하려면(예: 클라이언트가 CAPTCHA를 풀 수 없는 API),
방화벽이 보호해야 하는 부분만 감싸고 나머지는 프레임워크의 디스패처로 그 옆에
마운트하세요.

## 세션 {#sessions}

`MultiSessionFilter`와 `SessionLimitFilter`는 세션 단위로 집계합니다. 두 어댑터
모두 WSGI environ 또는 ASGI scope에서 방문자의 세션 ID를 읽는 `session_id` 함수를
받습니다. 세션 쿠키라면 다음과 같습니다.

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

ASGI에서는 같은 방식으로 `scope["headers"]`에서 `cookie` 헤더를 읽으세요.
필터는 세션에 담긴 내용이 아니라 ID만 집계하며, ID는 SHA-256 해시로 저장합니다.

## 클라이언트 주소 {#the-client-address}

두 어댑터 모두 세 번째 인수로 클라이언트 주소를 읽는 `VisitorFactory`를 받습니다.
로드 밸런서나 CDN 뒤에 있다면 이를 등록하세요. 그렇지 않으면 모든 방문자가 프록시로
보입니다. `VisitorFactory(trusted_proxies=["10.0.0.0/8"])`처럼 지정하거나,
Cloudflare 뒤라면 `VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)`를 사용하세요
(`AWS`, `GOOGLE`, `AZURE`도 있습니다).
[설치](installation.md#behind-a-cdn-or-a-load-balancer)를 참고하세요.

클라이언트 주소(`REMOTE_ADDR`, 또는 ASGI scope의 `client`)가 없는 요청은
`ValueError`를 발생시킵니다. 방화벽은 주소 없이는 동작할 수 없기 때문입니다.
프록시가 Unix 소켓으로 서버에 연결하는 경우(nginx 뒤의
`gunicorn --bind unix:...` 또는 `uvicorn --uds ...`)에 이런 일이 생깁니다.
프록시가 클라이언트 주소를 보내도록 하고(nginx에서는
`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) 소켓을 신뢰하세요.
`VisitorFactory(trust_unix_socket=True)`는 피어에 주소가 없을 때 헤더에서 주소를
읽습니다. 프록시 외에는 아무것도 그 소켓에 접근할 수 없을 때만 이렇게 하세요.

## 실행 중 변경된 설정 {#settings-changed-at-run-time}

두 어댑터 모두 `Guard` 대신 요청마다 한 번씩 호출되는 함수를 받을 수 있습니다.
따라서 새 설정으로 다시 만든 Guard가 다음 요청부터 적용됩니다.
[설정](configuration.md#applying-changes-without-a-restart)을 참고하세요.

## 판정 결과를 직접 처리하기 {#acting-on-the-verdict-yourself}

미들웨어는 얇은 계층일 뿐이므로, 미들웨어가 하는 일을 직접 작성한 뷰나 핸들러에서
할 수도 있습니다. 같은 흐름을 풀어 쓰면 다음과 같습니다.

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

그리고 폼이 POST하는 라우트에서는 다음과 같이 처리합니다. 이 라우트는 검사하지
않습니다(검사하면 답변 하나하나가 요청 한 건으로 집계됩니다).

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

판정 결과는 허용 판정과 비교하지 말고 `verdict.is_allowed()`로 확인하세요. 어느
단계에서도 결정되지 않은 요청은 별도의 판정 결과(`Verdict.undecided_allow()`)로
허용됩니다.

## 참고 {#see-also}

- [설치](installation.md): `Guard` 만들기.
- [설정](configuration.md#the-pages-visitors-see): 페이지.
- [CAPTCHA 드라이버](captcha.md).
