# Instalação

[Toda a documentação](README.md)

Este guia instala o Shieldon em uma aplicação web Python: o pacote, suas
tabelas, o firewall, o middleware, o endereço do cliente atrás de um proxy e a
limpeza agendada. Ele termina com o que fazer depois de atualizar o Shieldon.
Para o middleware no seu framework, consulte
[Middleware e frameworks](middleware.md).

## Requisitos {#requirements}

- Python 3.12 ou posterior. O Shieldon **não tem dependências em tempo de
  execução**: apenas a biblioteca padrão (SQLite via `sqlite3`, HTTP via
  `urllib`, o CAPTCHA de imagem e o quebra-cabeça deslizante via um pequeno
  codificador PNG embutido).
- Um banco de dados para as regras armazenadas, os logs e as configurações:
  SQLite, que vem com a biblioteca padrão, ou MySQL, MariaDB e PostgreSQL por
  meio do driver DB-API 2.0 que você instalar (PyMySQL, mysqlclient, MySQL
  Connector, MariaDB Connector, psycopg, psycopg2 ou pg8000). Consulte
  [Armazenamento](storage.md).
- Um armazenamento de contadores compartilhado por todos os workers: o banco de
  dados (`SqlCounterStore`) ou um cache próprio, como o Redis
  (`CacheCounterStore`).
- Qualquer framework que fale WSGI (PEP 3333) ou ASGI 3, ou nenhum.
- O Google reCAPTCHA e o Cloudflare Turnstile precisam de suas chaves; os três
  CAPTCHAs auto-hospedados precisam apenas de um segredo. Consulte
  [Drivers de CAPTCHA](captcha.md).

## Instale o pacote {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## Crie as tabelas {#create-the-tables}

`SqlSchema(db).create()` cria as tabelas e os índices que ainda não existem.
Cada instrução é idempotente, então é seguro executá-la a cada deploy, e
executá-la de novo após uma atualização adiciona o que a nova versão trouxer:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

As tabelas se chamam `shieldon_rules`, `shieldon_logs` e assim por diante; o
segundo argumento de `Database` altera o prefixo. São as mesmas tabelas do
pacote PHP, de modo que uma aplicação Python e uma aplicação PHP podem
compartilhar um único banco de dados.

> **Crie as tabelas antes de colocar o middleware à frente da sua
> aplicação.** As regras armazenadas são lidas em toda requisição. Enquanto as
> tabelas não existirem, e sempre que o banco de dados estiver fora do ar, as
> requisições que passam pelo middleware falham com um erro em vez de seguirem
> sem verificação: o firewall falha fechado.

## Monte o firewall {#build-the-firewall}

Monte os armazenamentos, os estágios e o `Firewall` uma única vez, quando o
processo iniciar, em um módulo seu (`myapp/firewall.py` abaixo):

```python
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository

from myapp import config  # your own settings, outside the web root

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),  # e.g. ["127.0.0.1", "203.0.113.7"]
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

# A random secret of at least 16 bytes, kept out of your code.
captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)
resolve = ResolveChallenge(rules, pipeline)
guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

Os estágios são executados na ordem em que você os lista, e o primeiro que
chegar a um veredicto decide; [Como funciona](how-it-works.md#the-inspection-pipeline)
mostra a ordem completa e [Configuração](configuration.md#the-stages) as opções
de cada estágio. Ao contrário do pacote PHP, nada vem ativado por padrão: um
`FrequencyFilter` sem limites não contabiliza nada, então defina os limites que
você quiser (5, 60, 1.000 e 5.000 são os padrões do pacote PHP).

`secrets.token_urlsafe(32)` gera um segredo para o CAPTCHA. Guarde-o na sua
configuração ou no ambiente, igual em todos os servidores.

## Envolva sua aplicação {#wrap-your-application}

Coloque o middleware à frente da sua aplicação, na camada mais externa, para
que ele seja executado antes de qualquer coisa que faça trabalho de verdade
(sessões, autenticação, o banco de dados):

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[Middleware e frameworks](middleware.md) traz a receita para cada framework e o
que o middleware responde a um visitante bloqueado ou desafiado.

## Atrás de um CDN ou de um balanceador de carga {#behind-a-cdn-or-a-load-balancer}

Atrás de um CDN ou de um balanceador de carga, a conexão vem do proxy, não do
visitante. Enquanto o Shieldon não for informado disso, todo visitante tem o
endereço do proxy: todos compartilham um único conjunto de contadores, alguns
minutos de movimento intenso desafiam todo mundo, e um banimento recai sobre o
proxy e, com ele, sobre todos os visitantes. Configure isso antes de colocar o
middleware à frente da sua aplicação, com a `VisitorFactory` que você passar a
ele:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **Atrás de uma borda**, `VisitorFactory.for_edge()` lê o endereço do cliente
  no cabeçalho da borda, e somente quando a conexão vem das faixas publicadas
  pela borda. Com um balanceador de carga seu entre a borda e a aplicação,
  liste-o também (`proxies=[...]`). Consulte
  [O IP real do cliente atrás de uma borda](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **Atrás de um balanceador de carga ou de um proxy reverso seu**, liste os
  endereços dele em `trusted_proxies`; o Shieldon percorre o
  `X-Forwarded-For` da direita para a esquerda, pulando esses endereços.
- **Atrás do nginx em um socket Unix** (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`), o servidor não vê endereço de cliente algum e toda
  requisição lança `ValueError`. Faça o nginx enviar o cliente
  (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) e use
  `VisitorFactory(trust_unix_socket=True)`, somente quando nada além do seu
  proxy puder alcançar o socket.

## Agende a limpeza {#schedule-the-clean-up}

Regras expiradas, logs antigos e contadores expirados são excluídos por uma
tarefa agendada, nunca durante uma requisição. Execute-a em um único servidor,
por exemplo diariamente pelo cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

Consulte [Banimentos, permissões e a limpeza](actions.md#the-clean-up).

## Depois de atualizar o Shieldon {#after-updating-shieldon}

Depois de `pip install --upgrade shieldon`, execute `SqlSchema(db).create()`
mais uma vez (ou deixe que o seu deploy o execute) para criar as novas tabelas
e índices e, em seguida, reinicie os workers. [CHANGELOG.md](../../../CHANGELOG.md)
lista as alterações por versão.

## Veja também {#see-also}

- [Como funciona](how-it-works.md): o que o middleware faz com cada
  requisição.
- [Configuração](configuration.md): as opções de cada estágio.
- [Armazenamento](storage.md): MySQL, MariaDB e PostgreSQL.
