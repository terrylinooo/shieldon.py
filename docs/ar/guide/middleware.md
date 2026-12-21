# البرمجية الوسيطة وأطر العمل

[كل التوثيق](README.md)

يأتي Shieldon بمحوّلَين ولا شيء خاص بأي إطار عمل:
`shieldon.middleware.WsgiMiddleware` (PEP 3333) و
`shieldon.middleware.AsgiMiddleware` (ASGI 3). وكل إطار عمل أدناه يعمل
على أحد هذين البروتوكولين، لذا فالوصفة واحدة دائمًا: ابنِ
`Guard` مرة واحدة عند بدء التشغيل، ثم غلّف به التطبيق. ولا حاجة إلى أي حزمة
إضافية. تغطي هذه الصفحة ما تجيب به البرمجية الوسيطة، والوصفة الخاصة بكل
إطار عمل، ونقاط التركيب، والجلسات، وعنوان العميل، والإعدادات التي تتغير
في وقت التشغيل، والتصرف بناءً على الحكم في كودك الخاص.

- [ما تجيب به البرمجية الوسيطة](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI وStarlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp والخوادم الأخرى](#aiohttp-and-other-servers)
- [نقاط التركيب](#mount-points)
- [الجلسات](#sessions)
- [عنوان العميل](#the-client-address)
- [الإعدادات التي تتغير في وقت التشغيل](#settings-changed-at-run-time)
- [التصرف بناءً على الحكم بنفسك](#acting-on-the-verdict-yourself)

تستورد الوصفات `guard` من وحدة خاصة بك، مبنية كما في
[التثبيت](installation.md#build-the-firewall):

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

ضع جدار الحماية في الطبقة الخارجية، لكي يعمل قبل أي شيء يؤدي عملًا
حقيقيًا (الجلسات، المصادقة، قاعدة البيانات).

## ما تجيب به البرمجية الوسيطة {#what-the-middleware-answers}

تفحص البرمجية الوسيطة كل طلب HTTP وكل مصافحة WebSocket:

- الطلب المسموح به يمضي إلى تطبيقك دون أن يُمس.
- **deny**: صفحة حجب بالرمز 403. **queue**: صفحة بالرمز 503. وكلتاهما تحمل
  `Retry-After` عندما يحدد الحكم موعد العودة (وهو، للزائر الذي
  أطلق مرشحًا للتو، مدة الحظر المؤقت).
- **challenge**: صفحة بالرمز 403 تحتوي على CAPTCHA، في نموذج يُرسَل إلى
  `/shieldon/challenge` (`Guard.CHALLENGE_PATH`، أو `challenge_path`
  الذي تمرّره إلى `Guard`)، أسفل نقطة تركيب التطبيق، مع الصفحة التي يُعاد
  إليها في الحقل `return`. تجيب البرمجية الوسيطة على طلب POST هذا بنفسها،
  دون فحصه، كما يفعل مسار التحدي في حزمة PHP: فالإجابة لا تُحتسب أبدًا
  طلبًا إضافيًا من زائر محظور، ولا تُسجَّل أبدًا كزيارة محجوبة. ويتحقق منها
  `ResolveChallenge`. فإن حُلّت: يُرفع الحظر المؤقت، وتبدأ العدادات من جديد،
  ويُعاد توجيه الزائر (303) إلى الصفحة التي طلبها. وإن كانت خاطئة: يظهر النموذج
  مجددًا مع ذكر ذلك (422). أما الزائر المحظور عنوانه حظرًا دائمًا فيُعاد
  إلى الصفحة، حيث يعرض جدار الحماية صفحة الحجب: فـ CAPTCHA لا ترفع
  الحظر الدائم أبدًا.
- **challenge دون CAPTCHA** (لم يُمرَّر `captcha`): صفحة الحجب.
- مصافحة WebSocket المرفوضة تُغلق قبل قبولها (ويجيب
  الخادم بـ 403).

تخرج كل صفحة مع `Cache-Control: no-store`. ولا يُقرأ جسم الطلب إلا
لنموذج التحدي، وفقط بصيغة `application/x-www-form-urlencoded`
وبحد أقصى 64 KiB (`Guard.MAX_FORM_BYTES`)؛ أما جسم أي طلب آخر
فيُترك لتطبيقك. ويبقى إعادة التوجيه بعد حل CAPTCHA داخل موقعك:
فكل ما ليس مسارًا بسيطًا من الجذر (مخطط URL، أو `//host`، أو شرطة مائلة
عكسية، أو مسافة بيضاء) يصبح `/`.

يُترك الحكم لتطبيقك في `environ["shieldon.verdict"]`
(WSGI) أو `scope["state"]["shieldon.verdict"]` (ASGI، و`request.state` في
Starlette)، والمفتاح هو `Guard.VERDICT`. والطلب الذي يحمل حكمًا أصلًا
لا يُفحص مجددًا، لذا فتغليف التطبيق مرتين لا يحتسب
طلباته مرتين.

تُجري البرمجية الوسيطة لـ ASGI الفحص والإجابة في خيط عامل
(`asyncio.to_thread`)، فلا تنتظر حلقة الأحداث قاعدة البيانات أبدًا،
وتُستخدم المخازن وCAPTCHA من عدة خيوط: لذا افتح
اتصال SQLite مع `check_same_thread=False` (إذ يُسلسِل `Database`
التعليمات)، أو امنح كل مخزن اتصالًا خاصًا به آمنًا للخيوط. يرسم `Guard`
الصفحات؛ راجع [الإعدادات](configuration.md#the-pages-visitors-see) لرسمها
بأسلوب موقعك.

## Django {#django}

غلّف المعالج الذي يبنيه Django، في `wsgi.py` أو `asgi.py`:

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

ابنِ `Guard` بعد ضبط `DJANGO_SETTINGS_MODULE` إذا كان يقرأ
إعدادات Django. ويستخدم `runserver` الملف `wsgi.py` أيضًا.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI وStarlette {#fastapi-and-starlette}

تمرّر `add_middleware()` التطبيق باسم `app`، والوسائط الأخرى
بأسمائها:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

الأمر نفسه في Starlette (ويعمل أيضًا `Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])`). البرمجية الوسيطة المضافة أخيرًا تعمل أولًا، لذا أضف
برمجية Shieldon بعد البقية.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

غلّف التطبيق بأكمله، كما في المثال أعلاه. فـ Litestar لا يشغّل البرمجية الوسيطة
التي تُمرَّر إليه (`middleware=[DefineMiddleware(...)]`) إلا للطلبات التي تطابق
مسارًا، لذا إن سُجّل Shieldon بتلك الطريقة فلن يرى أبدًا طلب `POST` الخاص
بنموذج التحدي، ولن يتمكن أي زائر من حل CAPTCHA، ولن يُفحص أبدًا أي مسار لا
يقابله route (`/.env`، أو فخ من فخاخ مصيدة المخترقين).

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

أضف مساراتك إلى تطبيق Falcon قبل تغليفه، أو احتفظ بمرجع
إليه.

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

لا يشغّل خادم Sanic الخاص البرمجيات الوسيطة لـ ASGI. قدّم التطبيق عبر
خادم ASGI (Uvicorn، Hypercorn) وغلّفه:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp والخوادم الأخرى {#aiohttp-and-other-servers}

للخادم الذي لا يتحدث WSGI ولا ASGI، استخدم `Guard` مباشرة:
ابنِ الزائر (Visitor) عبر `VisitorFactory.from_request()`، وأجب على
نموذج التحدي دون فحصه، وشغّل الاستدعاءات المتزامنة في
خيط حتى لا تنتظر حلقة الأحداث قاعدة البيانات أبدًا:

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

يمثّل `Guard.respond()` و`Guard.answer()` الإجابة كاملة: رمز الحالة،
والترويسات (مع `Retry-After` و`Location` عند وجودهما) والجسم.
وللتطبيق المركّب أسفل بادئة، مرّر البادئة بوصفها `base`
إلى كليهما، لكي يُرسَل النموذج أسفلها أيضًا.

## نقاط التركيب {#mount-points}

يُرسَل نموذج التحدي إلى `/shieldon/challenge` أسفل نقطة تركيب التطبيق
(`SCRIPT_NAME`، أو `root_path` في ASGI الذي يضبطه `uvicorn --root-path`)،
وتجيب عليه البرمجية الوسيطة قبل الوصول إلى مساراتك:
فلا تضيف أي route. امنح `Guard(challenge_path=...)` مسارًا آخر إذا كان
ذلك المسار مستخدمًا.

لإبقاء بعض المسارات خارج جدار الحماية (مثل API لا يستطيع عملاؤه
حل CAPTCHA)، غلّف فقط الجزء من موقعك الذي ينبغي لجدار الحماية
حراسته، وركّب الباقي بجانبه باستخدام موزّع الطلبات في
إطار عملك.

## الجلسات {#sessions}

يحتسب `MultiSessionFilter` و`SessionLimitFilter` حسب الجلسة. ويقبل كلا
المحوّلين دالة `session_id` تقرأ معرّف جلسة الزائر
من WSGI environ أو من ASGI scope. ولملف تعريف ارتباط الجلسة:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

وفي ASGI، اقرأ الترويسة `cookie` من `scope["headers"]` بالطريقة نفسها.
تحتسب المرشحات المعرّف فقط، لا ما تحتويه الجلسة أبدًا، وتخزّنه
على هيئة تجزئة SHA-256.

## عنوان العميل {#the-client-address}

يقبل كلا المحوّلين `VisitorFactory` وسيطًا ثالثًا، وهو الذي
يقرأ عنوان العميل. خلف موازن أحمال أو CDN، أدرجه في القائمة،
وإلا بدا كل زائر كأنه الوكيل:
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`، أو
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` خلف Cloudflare (وكذلك
`AWS` و`GOOGLE` و`AZURE`)؛ راجع
[التثبيت](installation.md#behind-a-cdn-or-a-load-balancer).

الطلب الذي لا يحمل عنوان عميل (`REMOTE_ADDR`، أو `client` في
ASGI scope) يطلق `ValueError`: إذ لا يستطيع جدار الحماية العمل من دونه. وهذا
ما يحدث خلف وكيل يصل إلى الخادم عبر مقبس Unix
(nginx أمام `gunicorn --bind unix:...` أو `uvicorn --uds ...`):
اجعل الوكيل يرسل عنوان العميل
(`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` في
nginx) وثِق بالمقبس: إذ يقرأ `VisitorFactory(trust_unix_socket=True)`
العنوان من الترويسة عندما لا يكون للطرف المقابل عنوان. ولا تفعل ذلك إلا
عندما لا يستطيع الوصول إلى المقبس شيء غير وكيلك.

## الإعدادات التي تتغير في وقت التشغيل {#settings-changed-at-run-time}

يقبل كلا المحوّلين دالة بدلًا من `Guard`، تُستدعى مرة واحدة لكل
طلب، بحيث يسري `Guard` المعاد بناؤه من إعدادات جديدة اعتبارًا من الطلب
التالي؛ راجع
[الإعدادات](configuration.md#applying-changes-without-a-restart).

## التصرف بناءً على الحكم بنفسك {#acting-on-the-verdict-yourself}

البرمجية الوسيطة طبقة رقيقة؛ ويمكنك فعل ما تفعله داخل view أو
معالج خاص بك. هذا هو المسار نفسه مكتوبًا بالتفصيل:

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

وعلى المسار الذي يُرسَل إليه النموذج، والذي لا تفحصه (وإلا احتُسبت كل
إجابة طلبًا إضافيًا):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

اختبر الحكم عبر `verdict.is_allowed()`، لا بمقارنته بحكم
سماح: فالطلب الذي لا تحسمه أي مرحلة يُسمح به بحكم خاص
به (`Verdict.undecided_allow()`).

## انظر أيضًا {#see-also}

- [التثبيت](installation.md): بناء `Guard`.
- [الإعدادات](configuration.md#the-pages-visitors-see): الصفحات.
- [برامج تشغيل CAPTCHA](captcha.md).
