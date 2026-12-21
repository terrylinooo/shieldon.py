# Middleware и фреймворки

[Вся документация](README.md)

Shieldon поставляется с двумя адаптерами и без какого-либо кода под
конкретные фреймворки: `shieldon.middleware.WsgiMiddleware` (PEP 3333) и
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Каждый из перечисленных ниже
фреймворков работает по одному из этих двух протоколов, поэтому рецепт всегда
один и тот же: один раз, при запуске, создайте `Guard` и оберните им
приложение. Дополнительные пакеты не нужны. На этой странице описано, что
отвечает middleware, приведены рецепты для каждого фреймворка, а также
рассказано о точках монтирования, сессиях, адресе клиента, настройках,
изменяемых во время работы, и о том, как действовать по вердикту в
собственном коде.

- [Что отвечает middleware](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI и Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp и другие серверы](#aiohttp-and-other-servers)
- [Точки монтирования](#mount-points)
- [Сессии](#sessions)
- [Адрес клиента](#the-client-address)
- [Настройки, изменяемые во время работы](#settings-changed-at-run-time)
- [Собственная обработка вердикта](#acting-on-the-verdict-yourself)

Рецепты импортируют `guard` из вашего собственного модуля, созданного так, как
описано в разделе [Установка](installation.md#build-the-firewall):

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Размещайте файрвол самым внешним слоем, чтобы он выполнялся раньше всего, что
делает реальную работу (сессии, аутентификация, база данных).

## Что отвечает middleware {#what-the-middleware-answers}

Middleware проверяет каждый HTTP-запрос и каждое рукопожатие WebSocket:

- Разрешённый запрос передаётся вашему приложению без изменений.
- **deny**: страница блокировки с кодом 403. **queue**: страница с кодом 503.
  Обе содержат `Retry-After`, если вердикт указывает, когда можно вернуться
  (для посетителя, который только что сработал на фильтре, — длительность
  временной блокировки).
- **challenge**: страница 403 с CAPTCHA в форме, которая отправляется
  POST-запросом на `/shieldon/challenge` (`Guard.CHALLENGE_PATH` или
  `challenge_path`, переданный в `Guard`) относительно точки монтирования
  приложения, а страница, на которую нужно вернуться, передаётся в поле
  `return`. Middleware сам отвечает на этот POST, не проверяя его, — так же,
  как маршрут проверки в пакете для PHP: ответ никогда не засчитывается как
  ещё один запрос заблокированного посетителя и никогда не записывается в
  журнал как заблокированное посещение. Ответ проверяет `ResolveChallenge`.
  Если CAPTCHA решена, временная блокировка снимается, счётчики начинаются
  заново, а посетитель перенаправляется (303) на запрошенную страницу. Если
  ответ неверный, снова показывается форма с сообщением об этом (422).
  Посетителя, чей адрес заблокирован навсегда, отправляют обратно на
  страницу, где файрвол показывает страницу блокировки: CAPTCHA никогда не
  снимает постоянную блокировку.
- **challenge без CAPTCHA** (`captcha` не передан): страница блокировки.
- Отклонённое рукопожатие WebSocket закрывается до того, как оно принято
  (сервер отвечает 403).

Каждая страница отправляется с `Cache-Control: no-store`. Тело запроса
читается только для формы проверки и только в формате
`application/x-www-form-urlencoded` размером не более 64 КиБ
(`Guard.MAX_FORM_BYTES`); тело любого другого запроса остаётся вашему
приложению. Перенаправление после решённой CAPTCHA не покидает ваш сайт:
всё, что не является простым путём от корня (схема, `//host`, обратная косая
черта, пробельные символы), заменяется на `/`.

Вердикт остаётся для вашего приложения в `environ["shieldon.verdict"]`
(WSGI) или `scope["state"]["shieldon.verdict"]` (ASGI, `request.state` в
Starlette); ключом служит `Guard.VERDICT`. Запрос, у которого вердикт уже
есть, повторно не проверяется, поэтому если приложение обёрнуто дважды, его
запросы не учитываются дважды.

ASGI-middleware выполняет проверку и формирует ответ в рабочем потоке
(`asyncio.to_thread`), поэтому цикл событий никогда не ждёт базу данных, а
хранилища и CAPTCHA используются из нескольких потоков: открывайте
соединение SQLite с `check_same_thread=False` (`Database` выполняет
выражения последовательно) или дайте каждому хранилищу собственное
потокобезопасное соединение. Страницы отрисовывает `Guard`; как оформить их в
стиле вашего сайта, см. в разделе
[Конфигурация](configuration.md#the-pages-visitors-see).

## Django {#django}

Оберните обработчик, который создаёт Django, в `wsgi.py` или `asgi.py`:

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

Если `Guard` читает настройки Django, создавайте его после того, как задан
`DJANGO_SETTINGS_MODULE`. `runserver` тоже использует `wsgi.py`.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI и Starlette {#fastapi-and-starlette}

`add_middleware()` передаёт приложение как `app`, а остальные аргументы — по
имени:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

В Starlette всё так же (вариант `Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` тоже работает). Middleware, добавленный последним,
выполняется первым, поэтому добавляйте middleware Shieldon после остальных.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Оборачивайте всё приложение, как показано выше. Litestar выполняет
переданный ему middleware (`middleware=[DefineMiddleware(...)]`) только для
запросов, совпавших с каким-либо маршрутом, поэтому при такой регистрации
Shieldon никогда не увидит `POST` формы проверки, посетитель никогда не
сможет решить CAPTCHA, а путь без маршрута (`/.env`, ловушка honeypot)
никогда не будет проверен.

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

Добавьте маршруты в приложение Falcon до того, как обернёте его, или
сохраните ссылку на него.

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

Собственный сервер Sanic не выполняет ASGI-middleware. Запускайте
приложение на ASGI-сервере (Uvicorn, Hypercorn) и оберните его:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp и другие серверы {#aiohttp-and-other-servers}

Для сервера, который не поддерживает ни WSGI, ни ASGI, используйте `Guard`
напрямую: создайте Visitor через `VisitorFactory.from_request()`, отвечайте на
форму проверки, не проверяя её, и выполняйте синхронные вызовы в отдельном
потоке, чтобы цикл событий никогда не ждал базу данных:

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

`Guard.respond()` и `Guard.answer()` возвращают ответ целиком: статус,
заголовки (с `Retry-After` и `Location`, если они есть) и тело. Для
приложения, смонтированного под префиксом, передайте этот префикс как `base`
в оба метода, чтобы форма тоже отправлялась под ним.

## Точки монтирования {#mount-points}

Форма проверки отправляется на `/shieldon/challenge` относительно точки
монтирования приложения (`SCRIPT_NAME` или ASGI-параметр `root_path`, который
задаёт `uvicorn --root-path`), и middleware отвечает на неё раньше, чем
запрос доходит до ваших маршрутов: добавлять маршрут не нужно. Если этот путь
занят, передайте другой в `Guard(challenge_path=...)`.

Чтобы вывести часть маршрутов из-под файрвола (например, API, клиенты
которого не могут решить CAPTCHA), оберните только ту часть сайта, которую
должен охранять файрвол, а остальное смонтируйте рядом с помощью диспетчера
вашего фреймворка.

## Сессии {#sessions}

`MultiSessionFilter` и `SessionLimitFilter` ведут подсчёт по сессиям. Оба
адаптера принимают функцию `session_id`, которая считывает идентификатор
сессии посетителя из WSGI environ или из ASGI scope. Для сессионной cookie:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

Для ASGI таким же образом прочитайте заголовок `cookie` из `scope["headers"]`.
Фильтры учитывают идентификатор, но никогда не содержимое сессии, и хранят
его в виде хэша SHA-256.

## Адрес клиента {#the-client-address}

Оба адаптера принимают третьим аргументом `VisitorFactory` — объект, который
считывает адрес клиента. За балансировщиком нагрузки или CDN укажите его в
списке, иначе каждый посетитель будет выглядеть как прокси:
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])` или
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` за Cloudflare (а также
`AWS`, `GOOGLE`, `AZURE`); см. раздел
[Установка](installation.md#behind-a-cdn-or-a-load-balancer).

Запрос без адреса клиента (`REMOTE_ADDR` или `client` в ASGI scope)
вызывает `ValueError`: без адреса файрвол работать не может. Так происходит
за прокси, который обращается к серверу через Unix-сокет (nginx перед
`gunicorn --bind unix:...` или `uvicorn --uds ...`): настройте прокси так,
чтобы он передавал адрес клиента
(`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` в nginx), и
доверьтесь сокету: `VisitorFactory(trust_unix_socket=True)` берёт адрес из
заголовка, когда у собеседника на другом конце соединения адреса нет.
Делайте так, только если к сокету не может подключиться никто, кроме вашего
прокси.

## Настройки, изменяемые во время работы {#settings-changed-at-run-time}

Оба адаптера вместо `Guard` принимают функцию, которая вызывается один раз
на каждый запрос, поэтому Guard, пересобранный с новыми настройками,
начинает действовать со следующего запроса; см. раздел
[Конфигурация](configuration.md#applying-changes-without-a-restart).

## Собственная обработка вердикта {#acting-on-the-verdict-yourself}

Middleware — это тонкий слой; то же самое, что делает он, можно сделать в
собственном представлении или обработчике. Тот же процесс, записанный
полностью:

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

А на маршруте, куда отправляется форма и который вы не проверяете (иначе
каждый ответ засчитывается как ещё один запрос):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Проверяйте вердикт с помощью `verdict.is_allowed()`, а не сравнением с
разрешающим вердиктом: запрос, по которому ни один этап не принял решения,
разрешается с собственным вердиктом (`Verdict.undecided_allow()`).

## См. также {#see-also}

- [Установка](installation.md): создание `Guard`.
- [Конфигурация](configuration.md#the-pages-visitors-see): страницы.
- [Драйверы CAPTCHA](captcha.md).
