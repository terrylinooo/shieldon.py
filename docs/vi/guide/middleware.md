# Middleware và framework

[Tất cả tài liệu](README.md)

Shieldon cung cấp hai adapter và không có gì gắn riêng với framework nào:
`shieldon.middleware.WsgiMiddleware` (PEP 3333) và
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Mọi framework dưới đây đều
chạy trên một trong hai giao thức này, nên công thức luôn giống nhau: khởi
tạo `Guard` một lần, lúc khởi động, rồi bọc ứng dụng lại. Không cần cài thêm
gói nào. Trang này trình bày những gì middleware trả lời, công thức cho từng
framework, điểm mount, phiên (session), địa chỉ của client, các cài đặt thay
đổi lúc chạy, và cách tự xử lý phán quyết trong mã của bạn.

- [Middleware trả lời những gì](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI và Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp và các máy chủ khác](#aiohttp-and-other-servers)
- [Điểm mount](#mount-points)
- [Phiên](#sessions)
- [Địa chỉ của client](#the-client-address)
- [Cài đặt thay đổi lúc chạy](#settings-changed-at-run-time)
- [Tự xử lý phán quyết](#acting-on-the-verdict-yourself)

Các công thức import `guard` từ một module của riêng bạn, được khởi tạo như
trong [Cài đặt](installation.md#build-the-firewall):

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Đặt tường lửa ở lớp ngoài cùng, để nó chạy trước mọi thứ làm việc thật sự
(phiên, xác thực, cơ sở dữ liệu).

## Middleware trả lời những gì {#what-the-middleware-answers}

Middleware kiểm tra mọi yêu cầu HTTP và mọi lần bắt tay WebSocket:

- Yêu cầu được cho phép sẽ đi tiếp vào ứng dụng của bạn, không bị đụng chạm gì.
- **deny**: trang chặn 403. **queue**: trang 503. Cả hai đều kèm
  `Retry-After` khi phán quyết cho biết lúc nào được quay lại (với khách
  truy cập vừa vi phạm một bộ lọc, đó là thời hạn của lệnh cấm tạm thời).
- **challenge**: trang 403 chứa CAPTCHA, trong một biểu mẫu gửi tới
  `/shieldon/challenge` (`Guard.CHALLENGE_PATH`, hoặc `challenge_path` mà
  bạn truyền cho `Guard`), nằm dưới điểm mount của ứng dụng, với trang cần
  quay lại nằm trong trường `return`. Middleware tự trả lời yêu cầu POST đó
  mà không kiểm tra nó, giống như route thử thách của gói PHP: một câu trả
  lời không bao giờ bị tính thêm là một yêu cầu nữa từ khách truy cập đang
  bị cấm, và không bao giờ được ghi nhật ký như một lượt truy cập bị chặn.
  `ResolveChallenge` kiểm tra câu trả lời. Giải đúng: lệnh cấm tạm thời được
  gỡ, bộ đếm bắt đầu lại từ đầu, và khách truy cập được chuyển hướng (303)
  về trang họ đã yêu cầu. Sai: biểu mẫu hiện lại, kèm thông báo sai (422).
  Khách truy cập có địa chỉ bị cấm vĩnh viễn sẽ được đưa về trang đó, nơi
  tường lửa hiển thị trang chặn: CAPTCHA không bao giờ gỡ được lệnh cấm vĩnh
  viễn.
- **challenge khi không có CAPTCHA** (không truyền `captcha`): trang chặn.
- Lần bắt tay WebSocket bị từ chối sẽ được đóng trước khi được chấp nhận
  (máy chủ trả lời 403).

Mọi trang đều được gửi đi với `Cache-Control: no-store`. Phần thân chỉ được
đọc đối với biểu mẫu thử thách, và chỉ ở dạng
`application/x-www-form-urlencoded` tối đa 64 KiB (`Guard.MAX_FORM_BYTES`);
phần thân của mọi yêu cầu khác được để nguyên cho ứng dụng của bạn. Lần
chuyển hướng sau khi giải đúng CAPTCHA luôn ở lại trên trang web của bạn:
bất cứ thứ gì không phải là một đường dẫn thuần tính từ thư mục gốc (có
scheme, `//host`, dấu gạch chéo ngược, khoảng trắng) đều trở thành `/`.

Phán quyết được để lại cho ứng dụng của bạn trong
`environ["shieldon.verdict"]` (WSGI) hoặc `scope["state"]["shieldon.verdict"]`
(ASGI, `request.state` trong Starlette), với khóa là `Guard.VERDICT`. Yêu
cầu đã mang sẵn một phán quyết sẽ không bị kiểm tra lại, nên bọc một ứng
dụng hai lần cũng không đếm các yêu cầu của nó hai lần.

Middleware ASGI chạy việc kiểm tra và câu trả lời trong một luồng worker
(`asyncio.to_thread`), nên event loop không bao giờ phải chờ cơ sở dữ liệu,
và các kho lưu trữ cùng CAPTCHA được dùng từ nhiều luồng: hãy mở kết nối
SQLite với `check_same_thread=False` (`Database` tuần tự hóa các câu lệnh),
hoặc cấp cho mỗi kho lưu trữ một kết nối an toàn luồng riêng. Các trang do
`Guard` vẽ ra; xem
[Cấu hình](configuration.md#the-pages-visitors-see) để vẽ chúng theo phong
cách trang web của bạn.

## Django {#django}

Bọc handler mà Django tạo ra, trong `wsgi.py` hoặc `asgi.py`:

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

Hãy khởi tạo `Guard` sau khi `DJANGO_SETTINGS_MODULE` đã được đặt nếu nó đọc
cài đặt của Django. `runserver` cũng dùng `wsgi.py`.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI và Starlette {#fastapi-and-starlette}

`add_middleware()` truyền ứng dụng vào dưới tên `app`, và các đối số còn lại
theo tên:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Starlette cũng vậy (`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` cũng dùng được). Middleware được thêm sau cùng sẽ chạy đầu
tiên, nên hãy thêm middleware của Shieldon sau các middleware khác.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Hãy bọc toàn bộ ứng dụng như trên. Litestar chỉ chạy middleware được truyền
cho nó (`middleware=[DefineMiddleware(...)]`) với các yêu cầu khớp một
route, nên nếu đăng ký theo cách đó, Shieldon sẽ không bao giờ thấy yêu cầu
`POST` của biểu mẫu thử thách, khách truy cập không bao giờ giải được
CAPTCHA, và đường dẫn không có route (`/.env`, một bẫy honeypot) sẽ không
bao giờ được kiểm tra.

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

Hãy thêm các route vào ứng dụng Falcon trước khi bọc nó, hoặc giữ lại một
tham chiếu tới nó.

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

Máy chủ riêng của Sanic không chạy middleware ASGI. Hãy phục vụ ứng dụng
bằng một máy chủ ASGI (Uvicorn, Hypercorn) và bọc nó lại:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp và các máy chủ khác {#aiohttp-and-other-servers}

Với máy chủ không dùng WSGI lẫn ASGI, hãy dùng trực tiếp `Guard`: tạo
Visitor bằng `VisitorFactory.from_request()`, trả lời biểu mẫu thử thách mà
không kiểm tra nó, và chạy các lời gọi đồng bộ trong một luồng để event
loop không bao giờ phải chờ cơ sở dữ liệu:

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

`Guard.respond()` và `Guard.answer()` là toàn bộ câu trả lời: mã trạng thái,
các header (kèm `Retry-After` và `Location` nếu có) và phần thân. Với ứng
dụng được mount dưới một tiền tố, hãy truyền tiền tố đó dưới dạng `base`
cho cả hai, để biểu mẫu cũng gửi tới đường dẫn bên dưới tiền tố đó.

## Điểm mount {#mount-points}

Biểu mẫu thử thách gửi tới `/shieldon/challenge` bên dưới điểm mount của
ứng dụng (`SCRIPT_NAME`, hoặc `root_path` của ASGI do
`uvicorn --root-path` đặt), và middleware trả lời nó trước khi yêu cầu tới
được các route của bạn: bạn không cần thêm route nào. Hãy truyền một đường
dẫn khác cho `Guard(challenge_path=...)` nếu đường dẫn đó đã được dùng.

Để giữ một số route nằm ngoài tường lửa (ví dụ một API mà client của nó
không thể giải CAPTCHA), hãy chỉ bọc phần trang web mà tường lửa cần bảo
vệ, và mount phần còn lại bên cạnh bằng bộ điều phối (dispatcher) của
framework.

## Phiên {#sessions}

`MultiSessionFilter` và `SessionLimitFilter` đếm theo phiên. Cả hai adapter
đều nhận một hàm `session_id` đọc mã phiên của khách truy cập từ WSGI
environ hoặc ASGI scope. Với một cookie phiên:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

Với ASGI, hãy đọc header `cookie` từ `scope["headers"]` theo cách tương tự.
Các bộ lọc chỉ đếm mã phiên, không bao giờ đọc nội dung của phiên, và lưu
mã đó dưới dạng mã băm SHA-256.

## Địa chỉ của client {#the-client-address}

Cả hai adapter đều nhận một `VisitorFactory` làm đối số thứ ba, là thành
phần đọc địa chỉ của client. Đằng sau một bộ cân bằng tải hoặc một CDN, hãy
khai báo nó, nếu không mọi khách truy cập đều trông như proxy:
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`, hoặc
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` khi đứng sau Cloudflare
(cũng có `AWS`, `GOOGLE`, `AZURE`); xem
[Cài đặt](installation.md#behind-a-cdn-or-a-load-balancer).

Yêu cầu không có địa chỉ client (`REMOTE_ADDR`, hoặc `client` trong ASGI
scope) sẽ phát sinh `ValueError`: tường lửa không thể hoạt động nếu thiếu
nó. Đó là điều xảy ra khi đứng sau một proxy kết nối tới máy chủ qua Unix
socket (nginx đặt trước `gunicorn --bind unix:...` hoặc `uvicorn --uds ...`):
hãy để proxy gửi địa chỉ của client
(`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` trong
nginx) và tin cậy socket: `VisitorFactory(trust_unix_socket=True)` đọc địa
chỉ từ header khi phía kết nối không có địa chỉ. Chỉ làm vậy khi ngoài proxy
của bạn ra, không có gì khác truy cập được socket.

## Cài đặt thay đổi lúc chạy {#settings-changed-at-run-time}

Cả hai adapter đều nhận một hàm thay cho `Guard`, được gọi một lần cho mỗi
yêu cầu, nên một Guard được khởi tạo lại từ cài đặt mới sẽ có hiệu lực từ
yêu cầu tiếp theo; xem
[Cấu hình](configuration.md#applying-changes-without-a-restart).

## Tự xử lý phán quyết {#acting-on-the-verdict-yourself}

Middleware chỉ là một lớp mỏng; bạn có thể tự làm những gì nó làm trong một
view hoặc một handler của riêng bạn. Cùng luồng xử lý đó, viết ra đầy đủ:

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

Và trên route mà biểu mẫu gửi tới, route mà bạn không kiểm tra (nếu không
mỗi câu trả lời sẽ bị tính thêm là một yêu cầu nữa):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Hãy kiểm tra phán quyết bằng `verdict.is_allowed()`, đừng so sánh nó với
một phán quyết cho phép: yêu cầu không được bước kiểm tra nào quyết định sẽ
được cho phép với một phán quyết riêng (`Verdict.undecided_allow()`).

## Xem thêm {#see-also}

- [Cài đặt](installation.md): khởi tạo `Guard`.
- [Cấu hình](configuration.md#the-pages-visitors-see): các trang.
- [Trình điều khiển CAPTCHA](captcha.md).
