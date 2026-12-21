# Middleware e frameworks

[Toda a documentação](README.md)

O Shieldon traz dois adaptadores e nada específico de framework:
`shieldon.middleware.WsgiMiddleware` (PEP 3333) e
`shieldon.middleware.AsgiMiddleware` (ASGI 3). Todos os frameworks abaixo
rodam sobre um desses dois protocolos, então a receita é sempre a mesma:
construa o `Guard` uma única vez, na inicialização, e envolva a aplicação.
Nenhum pacote extra é necessário. Esta página aborda o que o middleware
responde, a receita para cada framework, pontos de montagem, sessões, o
endereço do cliente, configurações alteradas em tempo de execução e como
agir sobre o veredicto no seu próprio código.

- [O que o middleware responde](#what-the-middleware-answers)
- [Django](#django)
- [Flask](#flask)
- [FastAPI e Starlette](#fastapi-and-starlette)
- [Litestar](#litestar)
- [Quart](#quart)
- [Falcon](#falcon)
- [Pyramid](#pyramid)
- [Bottle](#bottle)
- [Sanic](#sanic)
- [aiohttp e outros servidores](#aiohttp-and-other-servers)
- [Pontos de montagem](#mount-points)
- [Sessões](#sessions)
- [O endereço do cliente](#the-client-address)
- [Configurações alteradas em tempo de execução](#settings-changed-at-run-time)
- [Agindo sobre o veredicto por conta própria](#acting-on-the-verdict-yourself)

As receitas importam `guard` de um módulo seu, construído como em
[Instalação](installation.md#build-the-firewall):

```python
# myproject/firewall.py
from shieldon.middleware import Guard

guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Coloque o firewall na camada mais externa, para que ele rode antes de
qualquer coisa que faça trabalho de verdade (sessões, autenticação, o banco
de dados).

## O que o middleware responde {#what-the-middleware-answers}

O middleware inspeciona toda requisição HTTP e todo handshake de WebSocket:

- Uma requisição permitida segue para a sua aplicação, intacta.
- **deny**: uma página de bloqueio 403. **queue**: uma página 503. Ambas
  trazem `Retry-After` quando o veredicto diz quando voltar (para um
  visitante que acabou de acionar um filtro, a duração do banimento
  temporário).
- **challenge**: uma página 403 com o CAPTCHA, em um formulário que envia
  para `/shieldon/challenge` (`Guard.CHALLENGE_PATH`, ou o `challenge_path`
  que você passar ao `Guard`), abaixo do ponto de montagem da aplicação, com
  a página para onde voltar no campo `return`. O próprio middleware
  responde a esse POST, sem inspecioná-lo, como faz a rota de desafio do
  pacote PHP: uma resposta nunca conta como mais uma requisição de um
  visitante banido e nunca é registrada como uma visita bloqueada.
  `ResolveChallenge` a verifica. Resolvido: o banimento temporário é
  removido, as contagens recomeçam e o visitante é redirecionado (303) para
  a página que pediu. Errado: o formulário de novo, informando o erro (422).
  Um visitante cujo endereço está banido em definitivo é enviado de volta à
  página, onde o firewall mostra a página de bloqueio: um CAPTCHA nunca
  remove um banimento permanente.
- **challenge sem CAPTCHA** (nenhum `captcha` informado): a página de
  bloqueio.
- Um handshake de WebSocket recusado é fechado antes de ser aceito (o
  servidor responde 403).

Toda página sai com `Cache-Control: no-store`. O corpo é lido apenas para o
formulário de desafio, e apenas como `application/x-www-form-urlencoded` de
no máximo 64 KiB (`Guard.MAX_FORM_BYTES`); o corpo de qualquer outra
requisição fica para a sua aplicação. O redirecionamento após um CAPTCHA
resolvido permanece no seu site: qualquer coisa que não seja um caminho
simples a partir da raiz (um esquema, `//host`, uma barra invertida, espaço
em branco) vira `/`.

O veredicto fica disponível para a sua aplicação em
`environ["shieldon.verdict"]` (WSGI) ou `scope["state"]["shieldon.verdict"]`
(ASGI, `request.state` no Starlette), sendo `Guard.VERDICT` a chave. Uma
requisição que já tem um não é inspecionada de novo, então envolver uma
aplicação duas vezes não conta suas requisições duas vezes.

O middleware ASGI executa a inspeção e a resposta em uma thread de trabalho
(`asyncio.to_thread`), para que o event loop nunca espere pelo banco de
dados, e os stores e o CAPTCHA são usados a partir de várias threads: abra
a conexão SQLite com `check_same_thread=False` (`Database` serializa as
instruções), ou dê a cada store uma conexão thread-safe própria. As páginas
são desenhadas pelo `Guard`; consulte
[Configuração](configuration.md#the-pages-visitors-see) para desenhá-las no
estilo do seu site.

## Django {#django}

Envolva o handler que o Django constrói, em `wsgi.py` ou `asgi.py`:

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

Construa o `Guard` depois que `DJANGO_SETTINGS_MODULE` estiver definido, se
ele ler as configurações do Django. O `runserver` também usa o `wsgi.py`.

## Flask {#flask}

```python
from flask import Flask
from shieldon.middleware import WsgiMiddleware

from myproject.firewall import guard

app = Flask(__name__)
app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)
```

## FastAPI e Starlette {#fastapi-and-starlette}

`add_middleware()` passa a aplicação como `app` e os demais argumentos por
nome:

```python
from fastapi import FastAPI
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = FastAPI()
app.add_middleware(AsgiMiddleware, guard=guard)
```

No Starlette é igual (`Starlette(middleware=[Middleware(AsgiMiddleware,
guard=guard)])` também funciona). O middleware adicionado por último roda
primeiro, então adicione o do Shieldon depois dos outros.

## Litestar {#litestar}

```python
from litestar import Litestar
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

app = AsgiMiddleware(Litestar(route_handlers=[...]), guard)
```

Envolva a aplicação inteira, como acima. O Litestar executa o middleware
que recebe (`middleware=[DefineMiddleware(...)]`) apenas para requisições
que correspondem a uma rota; registrado dessa forma, o Shieldon nunca vê o
`POST` do formulário de desafio, um visitante nunca consegue resolver o
CAPTCHA e um caminho sem rota (`/.env`, uma armadilha do honeypot) nunca é
inspecionado.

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

Adicione suas rotas à aplicação Falcon antes de envolvê-la, ou guarde uma
referência a ela.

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

O servidor próprio do Sanic não executa middleware ASGI. Sirva a aplicação
com um servidor ASGI (Uvicorn, Hypercorn) e envolva-a:

```python
from sanic import Sanic
from shieldon.middleware import AsgiMiddleware

from myproject.firewall import guard

sanic_app = Sanic("myapp")
app = AsgiMiddleware(sanic_app, guard)  # uvicorn myproject.main:app
```

## aiohttp e outros servidores {#aiohttp-and-other-servers}

Para um servidor que não fala nem WSGI nem ASGI, use o `Guard` diretamente:
construa o Visitor com `VisitorFactory.from_request()`, responda ao
formulário de desafio sem inspecioná-lo e execute as chamadas síncronas em
uma thread, para que o event loop nunca espere pelo banco de dados:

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

`Guard.respond()` e `Guard.answer()` são a resposta completa: o status, os
cabeçalhos (com `Retry-After` e `Location` quando houver) e o corpo. Para
uma aplicação montada abaixo de um prefixo, passe o prefixo como `base` para
ambos, para que o formulário também envie para baixo dele.

## Pontos de montagem {#mount-points}

O formulário de desafio envia para `/shieldon/challenge` abaixo do ponto de
montagem da aplicação (`SCRIPT_NAME`, ou o `root_path` ASGI que
`uvicorn --root-path` define), e o middleware o responde antes que suas
rotas sejam alcançadas: você não adiciona nenhuma rota. Passe outro caminho
em `Guard(challenge_path=...)` se esse já estiver em uso.

Para manter algumas rotas fora do firewall (uma API cujos clientes não
conseguem resolver um CAPTCHA, por exemplo), envolva apenas a parte do seu
site que o firewall deve proteger e monte o restante ao lado com o
dispatcher do seu framework.

## Sessões {#sessions}

`MultiSessionFilter` e `SessionLimitFilter` contam por sessão. Ambos os
adaptadores recebem uma função `session_id` que lê o id de sessão do
visitante a partir do environ WSGI ou do scope ASGI. Para um cookie de
sessão:

```python
from http.cookies import SimpleCookie

from shieldon.middleware import WsgiMiddleware


def session_id(environ) -> str | None:
    cookie = SimpleCookie(environ.get("HTTP_COOKIE", "")).get("sessionid")
    return cookie.value if cookie else None


app = WsgiMiddleware(app, guard, session_id=session_id)
```

Em ASGI, leia o cabeçalho `cookie` de `scope["headers"]` da mesma forma. Os
filtros contam o id, nunca o que a sessão guarda, e o armazenam como um
hash SHA-256.

## O endereço do cliente {#the-client-address}

Ambos os adaptadores recebem uma `VisitorFactory` como terceiro argumento,
a que lê o endereço do cliente. Atrás de um load balancer ou de um CDN,
liste-o, ou todo visitante parecerá ser o proxy:
`VisitorFactory(trusted_proxies=["10.0.0.0/8"])`, ou
`VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE)` atrás da Cloudflare
(também `AWS`, `GOOGLE`, `AZURE`); consulte
[Instalação](installation.md#behind-a-cdn-or-a-load-balancer).

Uma requisição sem endereço de cliente (`REMOTE_ADDR`, ou o `client` do
scope ASGI) levanta `ValueError`: o firewall não funciona sem um. É o que
acontece atrás de um proxy que alcança o servidor por um socket Unix (nginx
na frente de `gunicorn --bind unix:...` ou `uvicorn --uds ...`): faça o
proxy enviar o endereço do cliente
(`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;` no nginx)
e confie no socket: `VisitorFactory(trust_unix_socket=True)` lê o endereço
do cabeçalho quando o peer não tem um. Faça isso apenas quando nada além do
seu proxy puder alcançar o socket.

## Configurações alteradas em tempo de execução {#settings-changed-at-run-time}

Ambos os adaptadores aceitam uma função no lugar do `Guard`, chamada uma
vez por requisição, de modo que um Guard reconstruído a partir de novas
configurações vale a partir da requisição seguinte; consulte
[Configuração](configuration.md#applying-changes-without-a-restart).

## Agindo sobre o veredicto por conta própria {#acting-on-the-verdict-yourself}

O middleware é uma camada fina; você pode fazer o que ele faz em uma view
ou em um handler seu. O mesmo fluxo, por extenso:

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

E na rota para a qual o formulário envia, que você não inspeciona (ou cada
resposta conta como mais uma requisição):

```python
outcome = resolve(visitor, captcha, form)

if outcome is ChallengeOutcome.FAILED:
    ...  # the challenge page again, with FormOptions("en", retry=True) (422)
else:
    ...  # redirect (303) to form["return"], once checked to be a path on your site
```

Teste um veredicto com `verdict.is_allowed()`, não comparando-o com um
veredicto de permissão: uma requisição que nenhum estágio decide é
permitida com um veredicto próprio (`Verdict.undecided_allow()`).

## Veja também {#see-also}

- [Instalação](installation.md): construindo o `Guard`.
- [Configuração](configuration.md#the-pages-visitors-see): as páginas.
- [Drivers de CAPTCHA](captcha.md).
