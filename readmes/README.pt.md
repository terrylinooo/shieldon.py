<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Status do build"></a>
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
```

## Também disponível para

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), com integração de primeira classe para Laravel ([documentação](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Autor

Criado por **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Português)](https://terryl.in/pt/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Licença

MIT. Consulte [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
