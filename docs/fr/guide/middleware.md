# Middleware et frameworks

[Toute la documentation](README.md)

Shieldon fournit deux adaptateurs et rien de propre à un framework :
`shieldon.middleware.WsgiMiddleware` (PEP 3333) et
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Chacun des frameworks
ci-dessous repose sur l'un de ces deux protocoles, si bien que la recette
est toujours la même : construire le `Guard` une seule fois, au démarrage,
puis envelopper l'application. Aucun paquet supplémentaire n'est
nécessaire. Cette page explique ce que répond le middleware, la recette
pour chaque framework, les points de montage, les sessions, l'adresse du
client, les paramètres modifiés à l'exécution et la manière d'agir
vous-même sur le verdict dans votre code.

- [Ce que répond le middleware](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI et Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp et autres serveurs](#aiohttp-and-other-servers)
- [Points de montage](#mount-points)
- [Sessions](#sessions)
- [L'adresse du client](#the-client-address)
- [Paramètres modifiés à l'exécution](#settings-changed-at-run-time)
- [Agir vous-même sur le verdict](#acting-on-the-verdict-yourself)

Les recettes importent `guard` depuis un module à vous, construit comme
dans [Installation](installation.md#build-the-firewall) :

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Placez le pare-feu le plus à l'extérieur possible, afin qu'il s'exécute
avant tout ce qui effectue un vrai travail (sessions, authentification,
base de données).

## Ce que répond le middleware {#what-the-middleware-answers}

Le middleware inspecte chaque requête HTTP et chaque négociation
(*handshake*) WebSocket :

- Une requête autorisée poursuit vers votre application, sans modification.
- **deny** : une page de blocage 403. **queue** : une page 503. Les deux
  portent `Retry-After` lorsque le verdict indique quand revenir (pour un
  visiteur qui vient de déclencher un filtre, la durée du bannissement
  temporaire).
- **challenge** : une page 403 contenant le CAPTCHA, dans un formulaire
  qui envoie vers `/shieldon/challenge` (`Guard.CHALLENGE_PATH`, ou le
  `challenge_path` que vous passez à `Guard`), sous le point de montage de
  l'application, avec la page à laquelle revenir dans le champ `return`.
  Le middleware répond lui-même à ce POST, sans l'inspecter, comme le fait
  la route de défi du paquet PHP : une réponse ne compte jamais comme une
  requête de plus d'un visiteur banni, et n'est jamais journalisée comme
  une visite bloquée. `ResolveChallenge` la vérifie. Résolu : le
  bannissement temporaire est levé, les compteurs repartent de zéro et le
  visiteur est redirigé (303) vers la page qu'il avait demandée. Erroné :
  le formulaire à nouveau, avec un message le signalant (422). Un visiteur
  dont l'adresse est bannie définitivement est renvoyé vers la page, où le
  pare-feu affiche la page de blocage : un CAPTCHA ne lève jamais un
  bannissement permanent.
- **challenge sans CAPTCHA** (aucun `captcha` fourni) : la page de blocage.
- Une négociation WebSocket refusée est fermée avant d'être acceptée (le
  serveur répond 403).

Chaque page est envoyée avec `Cache-Control: no-store`. Le corps n'est lu
que pour le formulaire de défi, et uniquement au format
`application/x-www-form-urlencoded` d'au plus 64 Kio
(`Guard.MAX_FORM_BYTES`) ; le corps de toute autre requête est laissé à
votre application. La redirection après un CAPTCHA résolu reste sur votre
site : tout ce qui n'est pas un simple chemin depuis la racine (un schéma,
`//host`, une barre oblique inverse, un espace blanc) devient `/`.

Le verdict est laissé à votre application dans
`environ["shieldon.verdict"]` (WSGI) ou `scope["state"]["shieldon.verdict"]`
(ASGI, `request.state` dans Starlette), `Guard.VERDICT` étant la clé. Une
requête qui en porte déjà un n'est pas inspectée de nouveau : envelopper
une application deux fois ne compte donc pas ses requêtes deux fois.

Le middleware ASGI exécute l'inspection et la réponse dans un thread de
travail (`asyncio.to_thread`), de sorte que la boucle d'événements
n'attend jamais la base de données ; les stockages et le CAPTCHA sont donc
utilisés depuis plusieurs threads : ouvrez la connexion SQLite avec
`check_same_thread=False` (`Database` sérialise les instructions), ou
donnez à chaque stockage sa propre connexion thread-safe. Les pages sont
dessinées par `Guard` ; consultez
[Configuration](configuration.md#the-pages-visitors-see) pour les dessiner
dans le style de votre site.

## Django {#django}

Enveloppez le gestionnaire que construit Django, dans `wsgi.py` ou
`asgi.py` :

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

Construisez le `Guard` après que `DJANGO_SETTINGS_MODULE` est défini s'il
lit les paramètres de Django. `runserver` utilise aussi `wsgi.py`.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI et Starlette {#fastapi-and-starlette}

`add_middleware()` passe l'application en tant que `app`, et les autres
arguments par nom :

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

Il en va de même pour Starlette (`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` fonctionne aussi). Le middleware ajouté en dernier
s'exécute en premier : ajoutez donc celui de Shieldon après les autres.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Enveloppez l'application entière, comme ci-dessus. Litestar n'exécute le
middleware qu'on lui donne (`middleware=[DefineMiddleware(...)]`) que pour
les requêtes qui correspondent à une route ; enregistré de cette façon,
Shieldon ne voit donc jamais le `POST` du formulaire de défi, un visiteur
ne peut jamais résoudre le CAPTCHA, et un chemin sans route (`/.env`, un
piège du pot de miel) n'est jamais inspecté.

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

Ajoutez vos routes à l'application Falcon avant de l'envelopper, ou
conservez une référence vers elle.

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

Le serveur propre à Sanic n'exécute pas de middleware ASGI. Servez
l'application avec un serveur ASGI (Uvicorn, Hypercorn) et enveloppez-la :

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp et autres serveurs {#aiohttp-and-other-servers}

Pour un serveur qui ne parle ni WSGI ni ASGI, utilisez `Guard`
directement : construisez le Visitor avec `VisitorFactory.from_request()`,
répondez au formulaire de défi sans l'inspecter, et exécutez les appels
synchrones dans un thread afin que la boucle d'événements n'attende jamais
la base de données :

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

`Guard.respond()` et `Guard.answer()` constituent la réponse complète : le
statut, les en-têtes (avec `Retry-After` et `Location` lorsqu'il y en a)
et le corps. Pour une application montée sous un préfixe, passez ce
préfixe en tant que `base` aux deux, afin que le formulaire envoie
lui aussi sous ce préfixe.

## Points de montage {#mount-points}

Le formulaire de défi envoie vers `/shieldon/challenge` sous le point de
montage de l'application (`SCRIPT_NAME`, ou le `root_path` ASGI que définit
`uvicorn --root-path`), et le middleware y répond avant que vos routes ne
soient atteintes : vous n'ajoutez aucune route. Passez un autre chemin à
`Guard(challenge_path=...)` si celui-ci est déjà pris.

Pour soustraire certaines routes au pare-feu (une API dont les clients ne
peuvent pas résoudre de CAPTCHA, par exemple), n'enveloppez que la partie
de votre site que le pare-feu doit protéger, et montez le reste à côté
avec le répartiteur (*dispatcher*) de votre framework.

## Sessions {#sessions}

`MultiSessionFilter` et `SessionLimitFilter` comptent par session. Les deux
adaptateurs acceptent une fonction `session_id` qui lit l'identifiant de
session du visiteur depuis l'environ WSGI ou le scope ASGI. Pour un cookie
de session :

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

En ASGI, lisez de la même façon l'en-tête `cookie` depuis
`scope["headers"]`. Les filtres comptent l'identifiant, jamais le contenu
de la session, et le stockent sous forme de hachage SHA-256.

## L'adresse du client {#the-client-address}

Les deux adaptateurs acceptent une `VisitorFactory` comme troisième
argument, celle qui lit l'adresse du client. Derrière un répartiteur de
charge ou un CDN, déclarez-le, sinon chaque visiteur ressemble au proxy :
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`, ou
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` derrière Cloudflare
(également `AWS`, `GOOGLE`, `AZURE`) ; consultez
[Installation](installation.md#behind-a-cdn-or-a-load-balancer).

Une requête sans adresse client (`REMOTE_ADDR`, ou le `client` du scope
ASGI) lève `ValueError` : le pare-feu ne peut pas fonctionner sans. C'est
ce qui se produit derrière un proxy qui joint le serveur par un socket Unix
(nginx devant `gunicorn --bind unix:...` ou `uvicorn --uds ...`) : faites
envoyer l'adresse du client par le proxy
(`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` dans
nginx) et faites confiance au socket : `VisitorFactory(trust_unix_socket=True)`
lit l'adresse depuis l'en-tête lorsque le pair n'en a pas. Ne le faites que
si rien d'autre que votre proxy ne peut atteindre le socket.

## Paramètres modifiés à l'exécution {#settings-changed-at-run-time}

Les deux adaptateurs acceptent une fonction à la place du `Guard`, appelée
une fois par requête, de sorte qu'un Guard reconstruit à partir de
nouveaux paramètres s'applique dès la requête suivante ; consultez
[Configuration](configuration.md#applying-changes-without-a-restart).

## Agir vous-même sur le verdict {#acting-on-the-verdict-yourself}

Le middleware n'est qu'une fine couche ; vous pouvez faire ce qu'il fait
dans une vue ou un gestionnaire à vous. Le même déroulement, écrit en
entier :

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

Et sur la route vers laquelle le formulaire envoie, que vous n'inspectez
pas (sinon chaque réponse compte comme une requête de plus) :

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Testez un verdict avec `verdict.is_allowed()`, et non en le comparant à un
verdict d'autorisation : une requête qu'aucune étape ne tranche est
autorisée avec un verdict qui lui est propre (`Verdict.undecided_allow()`).

## Voir aussi {#see-also}

- [Installation](installation.md) : la construction du `Guard`.
- [Configuration](configuration.md#the-pages-visitors-see) : les pages.
- [Pilotes CAPTCHA](captcha.md).
