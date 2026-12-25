<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Status do build"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Versão mais recente"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Versão do Python"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <strong>Português</strong> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Um firewall de aplicação web para Python, com middleware ASGI e WSGI para
qualquer framework: o port do Core do
[Shieldon](https://github.com/terrylinooo/shieldon) 3.x.

O Shieldon analisa cada requisição antes que ela chegue à sua aplicação. Ele
nega endereços e crawlers indesejados, verifica mecanismos de busca via DNS,
mede a velocidade e os padrões anômalos de navegação de cada cliente e exibe um
CAPTCHA para aqueles que se comportam como scripts. Um visitante que resolve o
desafio continua navegando; um script que continua sobrecarregando o servidor
pode ser banido de forma permanente, e os banimentos permanentes podem ser
enviados para Cloudflare, AWS WAF, Google Cloud Armor ou Azure WAF, para que o
cliente seja descartado antes mesmo de alcançar o seu servidor.

Ele precisa apenas da biblioteca padrão (SQLite via `sqlite3`, HTTP via
`urllib`, o CAPTCHA de imagem via um pequeno codificador PNG integrado), é
tipado (`py.typed`, verificado com `mypy --strict`) e é testado com 100% de
cobertura de linhas no Python 3.12, 3.13 e 3.14. Ele mantém as regras de
detecção, os padrões, as tabelas armazenadas e os formatos de dados do pacote
PHP, para que uma aplicação Python e uma aplicação PHP possam compartilhar um
único banco de dados.

## Como ele protege

![Camadas do Shieldon: as requisições passam pelo firewall de borda (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), que descarta clientes banidos, depois por um firewall opcional no servidor executado pelo fail2ban e, em seguida, pelo middleware ASGI ou WSGI da sua aplicação Python, cujo pipeline permite, nega, desafia com um CAPTCHA ou coloca em fila cada requisição. Os banimentos que expiram permanecem na aplicação; os banimentos permanentes e manuais são enviados para a borda.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Cada requisição percorre um pipeline de estágios dentro da sua aplicação. As
regras decidem com base na aparência da requisição, e os filtros com base no
comportamento do cliente. O primeiro estágio que chega a um veredito decide:

| Veredito | O que o visitante recebe |
|---|---|
| allow | A sua aplicação. |
| deny | Uma página 403. |
| challenge | Uma página 403 com um CAPTCHA. Resolvê-lo remove o banimento temporário e leva o visitante de volta à página que ele pediu. |
| queue | Uma página 503 informando que o site está ocupado. |

Um cliente suspeito recebe um CAPTCHA e um banimento temporário; quem insiste
pode ser banido permanentemente, e os banimentos permanentes podem ser enviados
para o seu firewall de borda. Em um único servidor sem camada de borda à
frente, o [fail2ban](https://terrylinooo.github.io/shieldon.py/pt/guide/fail2ban.html) pode bloqueá-los diretamente
no firewall do próprio servidor. Consulte
[Como funciona](https://terrylinooo.github.io/shieldon.py/pt/guide/how-it-works.html).

## Recursos

- **[Regras](https://terrylinooo.github.io/shieldon.py/pt/guide/how-it-works.html#rules)**: listas de permissão e
  bloqueio de IPs, banimentos armazenados, user agents, cabeçalhos e DNS reverso.
- **[Crawlers confiáveis](https://terrylinooo.github.io/shieldon.py/pt/guide/how-it-works.html#rules)**: Google, Bing
  e outros verificados por DNS; impostores são negados.
- **[Filtros de comportamento](https://terrylinooo.github.io/shieldon.py/pt/guide/how-it-works.html#filters)**: taxas
  de requisição, um
  [cookie JavaScript](https://terrylinooo.github.io/shieldon.py/pt/guide/javascript-cookie.html), o referer, sessões
  por cliente e visitantes online.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/pt/guide/captcha.html)**: imagem, prova de trabalho ou
  quebra-cabeça deslizante sem serviços de terceiros, ou reCAPTCHA e Turnstile.
- **[Honeypot](https://terrylinooo.github.io/shieldon.py/pt/guide/honeypot.html)**: URLs chamariz ocultas no seu
  JavaScript banem os scanners que as requisitarem.
- **[Sondas de scanners](https://terrylinooo.github.io/shieldon.py/pt/guide/scanner-probes.html)**: `/.env`,
  `/wp-login.php` e outros caminhos tentados por scanners são negados, e um
  scanner que continua tentando é banido.
- **[Componentes de regras](https://terrylinooo.github.io/shieldon.py/pt/guide/rule-components.html)**: reordene e
  alterne os estágios em tempo de execução, com verificação por um juiz de
  ordem, e crie regras a partir de dados.
- **[Firewalls de borda](https://terrylinooo.github.io/shieldon.py/pt/guide/edge-firewalls.html)**: banimentos
  permanentes enviados para Cloudflare, AWS WAF, Google Cloud Armor ou Azure
  WAF, sem SDK de nuvem.
- **[Alertas](https://terrylinooo.github.io/shieldon.py/pt/guide/alerts.html)**: Slack, Discord e Telegram, com
  proteção contra inundação de mensagens.
- **[Configurações e ações em tempo de execução](https://terrylinooo.github.io/shieldon.py/pt/guide/actions.html)**:
  banir, desbanir, permitir, limpar e alterar os limites sem um novo deploy.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/pt/guide/middleware.html)**: um middleware ASGI e um
  WSGI, com receitas para Django, Flask, FastAPI, Starlette, Litestar, Quart,
  Falcon, Pyramid, Bottle, Sanic e aiohttp.
- **[Vários servidores](https://terrylinooo.github.io/shieldon.py/pt/guide/several-servers.html)**: SQLite, MySQL,
  MariaDB ou PostgreSQL por meio do driver DB-API que você instalar,
  compartilhado por todos os servidores e workers.

## Instalação

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 ou posterior, sem dependências em tempo de execução. Consulte
[Instalação](https://terrylinooo.github.io/shieldon.py/pt/guide/installation.html).

## Início rápido

Envolva a sua aplicação no middleware. Para uma aplicação ASGI (FastAPI,
Starlette, Litestar, Quart, o handler ASGI do Django, ...):

```python
import sqlite3

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

from myapp import app, settings  # your ASGI application and its settings

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()  # creates what is missing; safe to run on every start

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=["127.0.0.1"]),
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

guard = Guard(
    firewall,
    # A random secret of at least 16 bytes, kept out of your code.
    captcha=ImageCaptcha(settings.CAPTCHA_SECRET, counters, clock),
    resolve=ResolveChallenge(rules, pipeline),
)

app = AsgiMiddleware(app, guard)
```

Esse pipeline fica fixo no código. Para que o painel de administração possa
reordenar os estágios, ativá-los ou desativá-los e adicionar componentes em
tempo de execução, construa o firewall a partir de uma configuração (veja
"Escolhendo o armazenamento" mais abaixo).

Para uma aplicação WSGI (Flask, o handler WSGI do Django, Pyramid, Bottle,
Falcon, ...), envolva-a em `WsgiMiddleware` no lugar da última linha acima:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Atrás de uma CDN ou de um balanceador de carga, informe isso ao Shieldon
primeiro; caso contrário, todo visitante parece ter o endereço do proxy e o
próprio proxy acaba banido:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Agende a limpeza (regras expiradas, logs antigos, contadores expirados) em um
único servidor, por exemplo diariamente pelo cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[Instalação](https://terrylinooo.github.io/shieldon.py/pt/guide/installation.html) percorre toda a configuração, e
[Middleware e frameworks](https://terrylinooo.github.io/shieldon.py/pt/guide/middleware.html) traz uma receita para
cada framework.

## Escolhendo o armazenamento

Em vez de criar cada armazenamento no código, você pode escolher em uma
configuração onde tudo fica guardado, como faz o `config/shieldon.php` do
pacote PHP, e deixar que `shieldon.config.build()` crie a partir dela os
armazenamentos, as peças do firewall e as opções do painel de administração.
Criar cada armazenamento por conta própria (como no início rápido) continua
funcionando, para tudo o que a configuração não cobre.

| Chave | Valores | O que é |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Onde ficam as regras, os logs, as configurações, o estado da borda e as contas do painel, a política de autenticação em dois fatores, os limites de taxa e (por padrão) as sessões. `memory` mantém tudo no processo: apenas para testes e demos, nada sobrevive a um reinício. Sem driver: `sqlite` quando `path` está definido, `memory` caso contrário. |
| `database.path` | um arquivo | O arquivo SQLite, aberto com o `sqlite3` da biblioteca padrão; criado quando não existe, legível apenas pelo dono. |
| `database.connection` | sua conexão | Uma conexão DB-API 2.0, ou uma função sem argumentos que abre uma; obrigatória para `mysql` e `pgsql`. `build()` chama a função uma única vez e mantém essa conexão durante toda a vida do `Setup`: ele nunca reconecta (depois de um `wait_timeout` do MySQL, por exemplo), então reconexão e pooling ficam por conta da sua aplicação. A conexão continua sendo sua: o Shieldon nunca a fecha, e a que uma função abriu é `setup.database.connection`. |
| `database.prefix` | `shieldon_` | O prefixo das tabelas. |
| `counters.driver` | `database`, `cache`, `memory` | Onde ficam os contadores dos filtros e dos CAPTCHAs; `database` por padrão (`memory` com o banco `memory`). `database` significa onde quer que `database.driver` guarde os dados, ou seja, no processo com `memory`. |
| `counters.cache` | seu cache | Um `Cache` (`shieldon.contracts.cache`) para o driver `cache`, como um adaptador Redis. |
| `panel.sessions.driver`, `panel.sessions.cache` | como `counters` | Onde ficam as sessões do painel de administração. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | As opções do painel (`PanelOptions`, veja [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Sem uma chave secreta o painel não é servido, e o comando `shieldon` continua funcionando. |

`ShieldonConfig.from_mapping()`, `from_json()`, `from_file()` e
`from_env()` a leem, e as variáveis de ambiente `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY` e `SHIELDON_PANEL_SESSION_MINUTES` preenchem o
que ela deixa de fora: uma chave definida na configuração prevalece sobre o
ambiente, e o ambiente sobre os padrões. Mas o ambiente nunca descreve metade
de outro banco de dados: quando a configuração informa `database.path`,
`SHIELDON_DB_DRIVER` não é usada, e quando informa `database.connection` ou um
driver diferente de `sqlite`, `SHIELDON_DB_PATH` também não. `from_mapping()`
e `from_file()` leem o ambiente do processo por padrão; o código que monta a
configuração inteira (os testes, entre outros) passa `env={}` para que
nenhuma variável `SHIELDON_*` perdida se infiltre. Um erro é um `ConfigError`
que nomeia a chave, e a variável de onde veio o valor, como
`database.connection is required for driver mysql ... (database.driver from
SHIELDON_DB_DRIVER)`. Nada é global: `build()` retorna um `Setup` com tudo,
para a sua aplicação montar.

O driver adequado depende de quantos processos e servidores compartilham o
firewall:

| Onde | Banco de dados | Contadores | Sessões do painel |
| --- | --- | --- | --- |
| Um processo (testes, demos) | `memory` | `memory` | `memory` |
| Vários processos em um servidor (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Vários servidores | `mysql`, `pgsql` | `database`, ou `cache` em um Redis compartilhado | `database`, ou `cache` em um Redis compartilhado |

`memory` é por processo: com `gunicorn -w 4`, cada worker tem seus próprios
banimentos, contadores e sessões do painel, e um visitante banido por um deles
é deixado entrar pelo próximo. `sqlite` é um arquivo em um único host: os
processos dele o compartilham, outros servidores não conseguem. Os contadores
`database` são atômicos (uma instrução SQL por contagem). Os contadores
`cache` leem e gravam em dois passos, como os do pacote PHP, então duas
requisições no mesmo instante podem perder uma contagem: o filtro então
dispara um pouco mais tarde. Escolha-os pela carga que tiram do banco de
dados, não pela exatidão.

Um arquivo SQLite:

```python
from shieldon.config import ShieldonConfig, build
from shieldon.middleware import AsgiMiddleware

from myapp import app, settings  # your ASGI application and its settings

shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": "/var/lib/myapp/shieldon.sqlite"},
            "panel": {"secret_key": settings.SHIELDON_PANEL_KEY},
        }
    )
)
shieldon.migrate()  # creates the tables that are missing; safe on every start

app = AsgiMiddleware(app, shieldon.guard(), visitors=shieldon.visitors())
panel = shieldon.asgi_panel()  # Starlette / FastAPI: app.mount("/shieldon", panel)
```

`shieldon.guard()` é o `Guard` do middleware sobre `shieldon.firewall()`,
com o que a página Configurações do painel armazena, lido a cada requisição:
por quanto tempo um visitante desafiado fica banido
(`bans.temporary_seconds`), o CAPTCHA (`captcha.driver`, entre os que você
passa para `build(captchas={"image": ImageCaptcha(...), "pow": ...})`) e se a
página de bloqueio mostra o motivo e um link de contato (`pages.*`). Atrás de
Cloudflare, CloudFront, do balanceador de carga do Google ou do Azure Front
Door, passe `build(trusted_edge=TrustedEdge.CLOUDFLARE)`: `shieldon.visitors()`
passa a ler o endereço do cliente no cabeçalho da borda, confiando nas faixas
da borda como a página Firewalls de borda do painel as mantém (no banco de
dados, então uma alteração vale para todos os servidores em até um minuto).
Agende os jobs que leem o resto:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(ou `shieldon.prune()` e `shieldon.sync_edge()` a partir de um job seu). Um
banimento permanente feito pelo firewall também inicia uma sincronização da
borda em segundo plano quando `edge.sync_on_change` está ativado, e
`shieldon.ban_alerts(channels)` envia alertas dos eventos que
`notifications.events` nomeia (registre os `listeners()` dele no
`EventDispatcher` que você passa para `build(events=...)`).

`shieldon.firewall()` executa os estágios padrão do pacote PHP (a regra de
IP, as regras armazenadas, os crawlers confiáveis, o honeypot, as sondas de
scanners, as regras de user agent e de cabeçalhos, o filtro de frequência),
cada um construído a partir das configurações em vigor, na ordem e com a
ativação que a página Componentes de regras do painel armazena, incluindo os
componentes criados ali. Uma alteração salva no painel vale a partir da
próxima requisição, em todos os processos e servidores que compartilham o
banco de dados, sem reinício: o firewall lê as configurações armazenadas a
cada requisição (uma consulta, sem cache; mais uma, só para essas linhas,
enquanto algum componente estiver ativado) e reconstrói seus estágios apenas
quando eles mudaram.

Escolha os estágios, na ordem padrão, com `stages`: o id de um dos estágios
do próprio Shieldon, que o Shieldon constrói a partir das configurações
(`"ip"`, `"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`,
`"user_agent"`, `"header"`, `"rdns"`, `"frequency"`, `"cookie"`,
`"referer"`, `"multi_session"`, `"session_limit"`), uma classe de estágio
sua, ou um estágio já construído. Os estágios do Shieldon que você deixar de
fora continuam listados no painel, desativados. `factories` constrói um
estágio pelo id, apenas quando ele está ativado, a partir de um
`StageContext` (as configurações em vigor, o layout, os armazenamentos), e
pode substituir a forma como um dos estágios do próprio Shieldon é
construído:

```python
from shieldon.config import build
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.pipeline.stage_context import StageContext

from myapp.firewall import CountryRule  # a stage of your own (describe() gives "country")


def country(context: StageContext) -> CountryRule:
    return CountryRule(context.settings.strings("rules.ip.deny"))


shieldon = build(
    config,
    stages=["ip", "rule_list", "trusted_bots", "user_agent", CountryRule, "frequency"],
    factories={"country": country},
)
app = AsgiMiddleware(app, Guard(shieldon.firewall()))
```

Um `InspectionPipeline` montado à mão continua funcionando
(`shieldon.firewall(pipeline)`, ou `Firewall(pipeline)` como no início
rápido), para uso avançado: ele executa os estágios exatamente como foram
passados, então a ordem e a ativação armazenadas no painel não se aplicam a
ele. O painel só consegue perceber isso em um caso: quando a última chamada a
`shieldon.firewall(pipeline)` foi feita no processo que serve o painel, a
página Sistema mostra um aviso (uma chamada posterior a `shieldon.firewall()`
o remove). Um `Firewall(...)` que você mesmo constrói, ou uma chamada a
`shieldon.firewall(pipeline)` em outro processo ou worker, não pode ser
visto: a página Sistema então diz apenas que os estágios armazenados são
construídos e que `shieldon.firewall()` os executa, sem mostrar aviso.
`shieldon.resolve_challenge()` zera as contagens do pipeline que a última
chamada a `shieldon.firewall()` executa; passe o seu
(`resolve_challenge(pipeline)`) quando você mesmo construir o `Firewall`.

O mesmo a partir de um arquivo JSON, ou apenas do ambiente:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (ou PostgreSQL com `"pgsql"`) na conexão da sua aplicação; o driver é
escolha sua (PyMySQL, mysqlclient, MySQL Connector, psycopg, psycopg2...), já
que o Shieldon não tem dependências. JSON não consegue guardar uma conexão,
então passe-a como objeto:

```python
import pymysql

from shieldon.config import ShieldonConfig, build


def connect() -> pymysql.Connection:
    return pymysql.connect(
        host="db.internal",
        user="myapp",
        password=settings.DB_PASSWORD,
        database="myapp",
        charset="utf8mb4",
    )


config = ShieldonConfig.from_file(
    "/etc/myapp/shieldon.json",  # {"database": {"driver": "mysql"}, "panel": {...}}
    objects={"database.connection": connect},
)
shieldon = build(config)
```

Os contadores e as sessões do painel no Redis, o resto no banco de dados: um
`Cache` tem quatro métodos, então um adaptador sobre o redis-py cabe em
poucas linhas:

```python
import json

import redis

from shieldon.config import ShieldonConfig, build


class RedisCache:
    def __init__(self, client: redis.Redis) -> None:
        self._client = client

    def get(self, key: str, default: object = None) -> object:
        value = self._client.get(key)
        return default if value is None else json.loads(value)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        return bool(self._client.set(key, json.dumps(value), ex=ttl))

    def delete(self, key: str) -> bool:
        self._client.delete(key)
        return True

    def has(self, key: str) -> bool:
        return bool(self._client.exists(key))


cache = RedisCache(redis.Redis(host="cache.internal"))
shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "mysql", "connection": connect},
            "counters": {"driver": "cache", "cache": cache},
            "panel": {
                "secret_key": settings.SHIELDON_PANEL_KEY,
                "sessions": {"driver": "cache", "cache": cache},
            },
        }
    )
)
```

O comando `shieldon` lê a mesma configuração (`--config FILE`, ou as
variáveis de ambiente): `shieldon migrate --config /etc/myapp/shieldon.json`
cria as tabelas, e `shieldon admin create ada --config
/etc/myapp/shieldon.json`, o primeiro Owner. Ele não consegue abrir a sua
conexão MySQL ou PostgreSQL; nesses casos, execute-o a partir de um script
seu, com a configuração que a sua aplicação monta:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Painel de administração (prévia)

O painel de administração do Shieldon (o frontend React do pacote PHP,
compilado e incluído no wheel, então não é preciso Node) roda como uma
aplicação ASGI ou WSGI própria em `/shieldon`. Esta prévia faz o login (uma
senha e, em seguida, um código TOTP ou um código de recuperação quando a
autenticação em dois fatores está ativada), mantém a sessão no servidor por
trás de um cookie opaco com um token CSRF, pede a senha de novo antes de
alterações sensíveis (modo sudo), limita as tentativas de adivinhar senhas e
códigos, e serve a página Conta: a senha, a autenticação em dois fatores e os
códigos de recuperação. Ela também serve as outras páginas: o dashboard, as
regras, o log do firewall, o log de auditoria (mantido na sua própria tabela
`panel_audit`), os usuários, as configurações e a página Sistema com suas
verificações de saúde, além das páginas Firewalls de borda (o teste e a lista
de bloqueio de cada provedor, as faixas das redes de borda) e da página
Componentes de regras (o pipeline, as constatações sobre a sua ordem, um
testador de requisições e o testador de sondas). O firewall que
`shieldon.firewall()` constrói executa os estágios como a página Componentes
de regras os armazena, então o que o dashboard e essa página mostram é o que
o firewall executa; um painel sem pipeline (`PanelOptions(pipeline=...)`, que
`build()` define) não tem como saber, e a página Sistema avisa isso. Toda
alteração feita pelas páginas (as regras, as configurações, o logo, os
usuários e a política de dois fatores, a lista de bloqueio, as faixas e a
sincronização da borda, o pipeline e os componentes) passa pelas mesmas ações
do Core sobre os armazenamentos do firewall, então vale a partir da próxima
requisição, em todos os processos que compartilham o armazenamento. A API
REST e o servidor MCP ainda não fazem parte deste port. As páginas falam deste
pacote (suas configurações, `ShieldonConfig`, suas classes e comandos), não
do pacote PHP de onde ele foi copiado. Veja
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) para
os estágios.

Crie o primeiro Owner pela linha de comando (o painel não tem página de
cadastro), no arquivo SQLite que guarda as contas:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Depois monte o painel ao lado da sua aplicação; `shieldon.asgi_panel()`, a
partir da configuração (veja "Escolhendo o armazenamento" acima), também
entrega a ele as regras, o log e as configurações do firewall para exibir, e
mantém o log de auditoria no banco de dados:

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions
from shieldon.panel.stores import (
    PanelSchema,
    SqlAccountStore,
    SqlAuditLog,
    SqlLimitStore,
    SqlSessionStore,
    SqlTwoFactorPolicyStore,
)
from shieldon.storage.sql.database import Database

from myapp import settings  # your settings

panel_db = Database(sqlite3.connect("/var/lib/myapp/panel.sqlite", check_same_thread=False))
PanelSchema(panel_db).create()

panel = AsgiPanel(
    PanelOptions(
        secret_key=settings.SHIELDON_PANEL_KEY,  # 32 characters or more, kept secret
        accounts=SqlAccountStore(panel_db),
        sessions=SqlSessionStore(panel_db),
        limits=SqlLimitStore(panel_db),
        two_factor_policy=SqlTwoFactorPolicyStore(panel_db),
        audit=SqlAuditLog(panel_db),
        # The firewall's stores, the pages show: rules=, logs=, settings=, edge_state=,
        # and its pipeline (pipeline=setup.pipeline) so they show the stages it runs
    )
)
# Starlette / FastAPI: app.mount("/shieldon", panel)
```

`WsgiPanel` é o equivalente para WSGI. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
lista todas as opções, como o frontend é copiado do repositório PHP e
compilado, e o que é diferente.

## Documentação

A documentação completa está em
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/pt/).

- **Primeiros passos:** [Instalação](https://terrylinooo.github.io/shieldon.py/pt/guide/installation.html),
  [Como funciona](https://terrylinooo.github.io/shieldon.py/pt/guide/how-it-works.html),
  [Configuração](https://terrylinooo.github.io/shieldon.py/pt/guide/configuration.html),
  [Middleware e frameworks](https://terrylinooo.github.io/shieldon.py/pt/guide/middleware.html).
- **Proteção:** [Componentes de regras](https://terrylinooo.github.io/shieldon.py/pt/guide/rule-components.html),
  [Honeypot](https://terrylinooo.github.io/shieldon.py/pt/guide/honeypot.html),
  [Sondas de scanners](https://terrylinooo.github.io/shieldon.py/pt/guide/scanner-probes.html),
  [Banir requisições feitas para outros sites](https://terrylinooo.github.io/shieldon.py/pt/guide/cross-site-bans.html),
  [O cookie JavaScript](https://terrylinooo.github.io/shieldon.py/pt/guide/javascript-cookie.html),
  [Drivers de CAPTCHA](https://terrylinooo.github.io/shieldon.py/pt/guide/captcha.html).
- **Operações:** [Banimentos, permissões e limpeza](https://terrylinooo.github.io/shieldon.py/pt/guide/actions.html),
  [Armazenamento](https://terrylinooo.github.io/shieldon.py/pt/guide/storage.html),
  [Alertas](https://terrylinooo.github.io/shieldon.py/pt/guide/alerts.html),
  [Firewalls de borda](https://terrylinooo.github.io/shieldon.py/pt/guide/edge-firewalls.html),
  [Bloqueio no servidor com fail2ban](https://terrylinooo.github.io/shieldon.py/pt/guide/fail2ban.html),
  [Execução em vários servidores](https://terrylinooo.github.io/shieldon.py/pt/guide/several-servers.html),
  [Limitações conhecidas](https://terrylinooo.github.io/shieldon.py/pt/guide/known-limitations.html).
- **Extensão:** [Extensão](https://terrylinooo.github.io/shieldon.py/pt/guide/extending.html).
- **Contribuidores:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) explica como este
  port segue o código-fonte PHP e cada diferença intencional;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) lista as mudanças de cada versão.

## Desenvolvimento

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## Também disponível para

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), com integração de primeira classe para Laravel ([documentação](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Autor

Criado por **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Português)](https://terryl.in/pt/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Licença

MIT. Consulte [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
