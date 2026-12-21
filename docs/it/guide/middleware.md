# Middleware e framework

[Tutta la documentazione](README.md)

Shieldon include due adapter e niente di specifico per un framework:
`shieldon.middleware.WsgiMiddleware` (PEP 3333) e
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Ogni framework descritto qui
sotto si basa su uno dei due protocolli, quindi la ricetta è sempre la
stessa: costruisci il `Guard` una sola volta, all'avvio, e avvolgi
l'applicazione. Non serve alcun pacchetto aggiuntivo. Questa pagina spiega
cosa risponde il middleware, la ricetta per ciascun framework, i punti di
mount, le sessioni, l'indirizzo del client, le impostazioni modificate a
runtime e come agire tu stesso sul verdetto nel tuo codice.

- [Cosa risponde il middleware](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI e Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp e altri server](#aiohttp-and-other-servers)
- [Punti di mount](#mount-points)
- [Sessioni](#sessions)
- [L'indirizzo del client](#the-client-address)
- [Impostazioni modificate a runtime](#settings-changed-at-run-time)
- [Agire tu stesso sul verdetto](#acting-on-the-verdict-yourself)

Le ricette importano `guard` da un tuo modulo, costruito come descritto in
[Installazione](installation.md#build-the-firewall):

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Metti il firewall nella posizione più esterna, in modo che venga eseguito
prima di qualsiasi componente che svolge lavoro reale (sessioni,
autenticazione, database).

## Cosa risponde il middleware {#what-the-middleware-answers}

Il middleware ispeziona ogni richiesta HTTP e ogni handshake WebSocket:

- Una richiesta consentita prosegue verso la tua applicazione, intatta.
- **deny**: una pagina di blocco 403. **queue**: una pagina 503. Entrambe
  includono `Retry-After` quando il verdetto indica quando tornare (per un
  visitatore che ha appena fatto scattare un filtro, la durata del ban
  temporaneo).
- **challenge**: una pagina 403 con il CAPTCHA, in un modulo che invia a
  `/shieldon/challenge` (`Guard.CHALLENGE_PATH`, oppure il `challenge_path`
  che passi a `Guard`), sotto il punto di mount dell'app, con la pagina a
  cui tornare nel campo `return`. Il middleware risponde direttamente a quel
  POST, senza ispezionarlo, come fa la rotta di sfida del pacchetto PHP: una
  risposta non conta mai come un'ulteriore richiesta di un visitatore
  bannato e non viene mai registrata nei log come visita bloccata.
  `ResolveChallenge` la verifica. Se è risolto: il ban temporaneo viene
  revocato, i conteggi ripartono da zero e il visitatore viene
  reindirizzato (303) alla pagina richiesta. Se è sbagliato: di nuovo il
  modulo, che lo segnala (422). Un visitatore il cui indirizzo è bannato
  per sempre viene rimandato alla pagina, dove il firewall mostra la pagina
  di blocco: un CAPTCHA non revoca mai un ban permanente.
- **challenge senza CAPTCHA** (nessun `captcha` fornito): la pagina di
  blocco.
- Un handshake WebSocket rifiutato viene chiuso prima di essere accettato
  (il server risponde 403).

Ogni pagina viene inviata con `Cache-Control: no-store`. Il body viene letto
solo per il modulo di sfida, e solo come `application/x-www-form-urlencoded`
di al massimo 64 KiB (`Guard.MAX_FORM_BYTES`); il body di qualsiasi altra
richiesta resta alla tua applicazione. Il reindirizzamento dopo un CAPTCHA
risolto resta sul tuo sito: tutto ciò che non è un semplice percorso dalla
radice (uno schema, `//host`, un backslash, spazi bianchi) diventa `/`.

Il verdetto viene lasciato alla tua applicazione in
`environ["shieldon.verdict"]` (WSGI) o `scope["state"]["shieldon.verdict"]`
(ASGI, `request.state` in Starlette), dove `Guard.VERDICT` è la chiave. Una
richiesta che ne contiene già uno non viene ispezionata di nuovo, quindi
avvolgere un'app due volte non ne conta due volte le richieste.

Il middleware ASGI esegue l'ispezione e la risposta in un thread worker
(`asyncio.to_thread`), così l'event loop non attende mai il database, e gli
store e il CAPTCHA vengono usati da più thread: apri la connessione SQLite
con `check_same_thread=False` (`Database` serializza le istruzioni), oppure
dai a ciascuno store una propria connessione thread-safe. Le pagine sono
generate da `Guard`; consulta
[Configurazione](configuration.md#the-pages-visitors-see) per disegnarle
nello stile del tuo sito.

## Django {#django}

Avvolgi l'handler costruito da Django, in `wsgi.py` o `asgi.py`:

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

Costruisci il `Guard` dopo che `DJANGO_SETTINGS_MODULE` è stato impostato, se
legge le impostazioni di Django. Anche `runserver` usa `wsgi.py`.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI e Starlette {#fastapi-and-starlette}

`add_middleware()` passa l'applicazione come `app` e gli altri argomenti per
nome:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Con Starlette è lo stesso (funziona anche
`Starlette(middleware=[Middleware(AsgiMiddleware, guard=guard)])`). Il
middleware aggiunto per ultimo viene eseguito per primo, quindi aggiungi
quello di Shieldon dopo gli altri.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Avvolgi l'intera applicazione, come sopra. Litestar esegue il middleware che
gli viene passato (`middleware=[DefineMiddleware(...)]`) solo per le
richieste che corrispondono a una rotta, quindi, registrato in quel modo,
Shieldon non vede mai il `POST` del modulo di sfida, un visitatore non può
mai risolvere il CAPTCHA e un percorso senza rotta (`/.env`, una trappola
dell'honeypot) non viene mai ispezionato.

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

Aggiungi le tue rotte all'app Falcon prima di avvolgerla, oppure conserva un
riferimento a essa.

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

Il server integrato di Sanic non esegue il middleware ASGI. Servi l'app con
un server ASGI (Uvicorn, Hypercorn) e avvolgila:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp e altri server {#aiohttp-and-other-servers}

Per un server che non parla né WSGI né ASGI, usa direttamente `Guard`:
costruisci il Visitor con `VisitorFactory.from_request()`, rispondi al
modulo di sfida senza ispezionarlo ed esegui le chiamate sincrone in un
thread, così l'event loop non attende mai il database:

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

`Guard.respond()` e `Guard.answer()` costituiscono l'intera risposta: lo
stato, gli header (con `Retry-After` e `Location` quando presenti) e il
body. Per un'app montata sotto un prefisso, passa il prefisso come `base` a
entrambi, in modo che anche il modulo invii sotto di esso.

## Punti di mount {#mount-points}

Il modulo di sfida invia a `/shieldon/challenge` sotto il punto di mount
dell'app (`SCRIPT_NAME`, oppure il `root_path` ASGI impostato da
`uvicorn --root-path`), e il middleware gli risponde prima che vengano
raggiunte le tue rotte: non devi aggiungere alcuna rotta. Passa a
`Guard(challenge_path=...)` un altro percorso se quello è già occupato.

Per tenere alcune rotte fuori dal firewall (per esempio un'API i cui client
non possono risolvere un CAPTCHA), avvolgi solo la parte del sito che il
firewall deve proteggere e monta il resto accanto con il dispatcher del tuo
framework.

## Sessioni {#sessions}

`MultiSessionFilter` e `SessionLimitFilter` contano per sessione. Entrambi
gli adapter accettano una funzione `session_id` che legge l'id di sessione
del visitatore dall'environ WSGI o dallo scope ASGI. Per un cookie di
sessione:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

Per ASGI, leggi allo stesso modo l'header `cookie` da `scope["headers"]`. I
filtri contano l'id, mai il contenuto della sessione, e lo memorizzano come
hash SHA-256.

## L'indirizzo del client {#the-client-address}

Entrambi gli adapter accettano come terzo argomento una `VisitorFactory`,
quella che legge l'indirizzo del client. Dietro un load balancer o una CDN,
indicalo come attendibile, altrimenti ogni visitatore sembra il proxy:
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`, oppure
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` dietro Cloudflare (anche
`AWS`, `GOOGLE`, `AZURE`); consulta
[Installazione](installation.md#behind-a-cdn-or-a-load-balancer).

Una richiesta senza indirizzo del client (`REMOTE_ADDR`, oppure `client`
dello scope ASGI) solleva `ValueError`: il firewall non può funzionare
senza. È ciò che accade dietro un proxy che raggiunge il server tramite un
socket Unix (nginx davanti a `gunicorn --bind unix:...` o
`uvicorn --uds ...`): fai in modo che il proxy invii l'indirizzo del client
(`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` in nginx) e
considera attendibile il socket: `VisitorFactory(trust_unix_socket=True)`
legge l'indirizzo dall'header quando il peer non ne ha uno. Fallo solo se
nient'altro che il tuo proxy può raggiungere il socket.

## Impostazioni modificate a runtime {#settings-changed-at-run-time}

Entrambi gli adapter accettano una funzione al posto del `Guard`, chiamata
una volta per richiesta, così un Guard ricostruito con nuove impostazioni
si applica a partire dalla richiesta successiva; consulta
[Configurazione](configuration.md#applying-changes-without-a-restart).

## Agire tu stesso sul verdetto {#acting-on-the-verdict-yourself}

Il middleware è uno strato sottile; puoi fare ciò che fa in una tua view o
in un tuo handler. Lo stesso flusso, scritto per esteso:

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

E sulla rotta a cui il modulo invia, che non devi ispezionare (altrimenti
ogni risposta conta come un'ulteriore richiesta):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Verifica un verdetto con `verdict.is_allowed()`, non confrontandolo con un
verdetto di consenso: una richiesta su cui nessuna fase decide viene
consentita con un verdetto proprio (`Verdict.undecided_allow()`).

## Vedi anche {#see-also}

- [Installazione](installation.md): costruire il `Guard`.
- [Configurazione](configuration.md#the-pages-visitors-see): le pagine.
- [Driver CAPTCHA](captcha.md).
