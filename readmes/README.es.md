<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Estado de la compilación"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Última versión"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Versión de Python"></a>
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
  <strong>Español</strong> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Un firewall de aplicaciones web para Python, con middleware ASGI y WSGI para
cualquier framework: el port del Core de
[Shieldon](https://github.com/terrylinooo/shieldon) 3.x.

Shieldon examina cada petición antes que su aplicación. Deniega las
direcciones y los rastreadores que usted no desea, verifica los motores de
búsqueda mediante DNS, cuenta con qué rapidez y de qué forma anómala navega
cada cliente, y muestra un CAPTCHA a los que parecen scripts. Un visitante que
lo resuelve sigue navegando; un script que insiste puede quedar bloqueado de
forma permanente, y los bloqueos permanentes pueden enviarse a Cloudflare,
AWS WAF, Google Cloud Armor o Azure WAF para que el cliente se descarte antes
de llegar a su servidor.

Solo necesita la biblioteca estándar (SQLite mediante `sqlite3`, HTTP mediante
`urllib` y el CAPTCHA de imagen mediante un pequeño codificador PNG integrado),
está tipado (`py.typed`, verificado con `mypy --strict`) y se prueba con un
100 % de cobertura de líneas en Python 3.12, 3.13 y 3.14. Conserva las reglas
de detección, los valores predeterminados, las tablas almacenadas y los
formatos de datos del paquete PHP, de modo que una aplicación Python y una
aplicación PHP pueden compartir una misma base de datos.

## Cómo defiende

![Capas de Shieldon: las peticiones pasan por el firewall perimetral (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), que descarta a los clientes bloqueados, luego por un firewall de servidor opcional gestionado por fail2ban y después por el middleware ASGI o WSGI de su aplicación Python, cuyo pipeline permite, deniega, desafía con un CAPTCHA o pone en cola cada petición. Los bloqueos que caducan permanecen en la aplicación; los bloqueos permanentes y los manuales se envían al perímetro.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Cada petición atraviesa un pipeline de etapas dentro de su aplicación. Las
reglas deciden según el aspecto de la petición y los filtros según el
comportamiento del cliente. La primera etapa que llega a un veredicto decide:

| Veredicto | Lo que recibe el visitante |
|---|---|
| allow | Su aplicación. |
| deny | Una página 403. |
| challenge | Una página 403 con un CAPTCHA. Al resolverlo se levanta el bloqueo temporal y el visitante vuelve a la página que había solicitado. |
| queue | Una página 503 que indica que el sitio está ocupado. |

Un cliente sospechoso recibe un CAPTCHA y un bloqueo temporal; uno que insiste
puede quedar bloqueado de forma permanente, y los bloqueos permanentes pueden
enviarse a su firewall perimetral. En un único servidor sin capa perimetral
delante, [fail2ban](https://terrylinooo.github.io/shieldon.py/es/guide/fail2ban.html) puede descartarlos en el firewall
del propio servidor. Consulte [Cómo funciona](https://terrylinooo.github.io/shieldon.py/es/guide/how-it-works.html).

## Características

- **[Reglas](https://terrylinooo.github.io/shieldon.py/es/guide/how-it-works.html#rules)**: listas de IP permitidas y
  denegadas, bloqueos almacenados, agentes de usuario, cabeceras y DNS inverso.
- **[Rastreadores de confianza](https://terrylinooo.github.io/shieldon.py/es/guide/how-it-works.html#rules)**: Google,
  Bing y otros, verificados mediante DNS; los impostores se deniegan.
- **[Filtros de comportamiento](https://terrylinooo.github.io/shieldon.py/es/guide/how-it-works.html#filters)**: tasas de
  peticiones, una [cookie de JavaScript](https://terrylinooo.github.io/shieldon.py/es/guide/javascript-cookie.html), el
  referer, las sesiones por cliente y los visitantes en línea.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/es/guide/captcha.html)**: una imagen, una prueba de trabajo o un
  rompecabezas deslizante sin terceros, o bien reCAPTCHA y Turnstile.
- **[Honeypot](https://terrylinooo.github.io/shieldon.py/es/guide/honeypot.html)**: URL señuelo ocultas en su JavaScript
  bloquean a los escáneres que las solicitan.
- **[Sondas de escáneres](https://terrylinooo.github.io/shieldon.py/es/guide/scanner-probes.html)**: `/.env`,
  `/wp-login.php` y las demás rutas que prueban los escáneres se deniegan, y un
  escáner que insiste queda bloqueado.
- **[Componentes de reglas](https://terrylinooo.github.io/shieldon.py/es/guide/rule-components.html)**: reordene y active
  o desactive las etapas en tiempo de ejecución, con la validación de un juez
  de orden, y construya reglas a partir de datos.
- **[Firewalls perimetrales](https://terrylinooo.github.io/shieldon.py/es/guide/edge-firewalls.html)**: bloqueos
  permanentes enviados a Cloudflare, AWS WAF, Google Cloud Armor o Azure WAF,
  sin ningún SDK de nube.
- **[Alertas](https://terrylinooo.github.io/shieldon.py/es/guide/alerts.html)**: Slack, Discord y Telegram, con
  protección contra avalanchas.
- **[Ajustes y acciones en tiempo de ejecución](https://terrylinooo.github.io/shieldon.py/es/guide/actions.html)**:
  bloquear, desbloquear, permitir, depurar lo caducado y cambiar los límites sin desplegar
  de nuevo.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/es/guide/middleware.html)**: un middleware ASGI y otro WSGI,
  con recetas para Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon,
  Pyramid, Bottle, Sanic y aiohttp.
- **[Varios servidores](https://terrylinooo.github.io/shieldon.py/es/guide/several-servers.html)**: SQLite, MySQL,
  MariaDB o PostgreSQL mediante el controlador DB-API que usted instale,
  compartidos por todos los servidores y workers.

## Instalación

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 o posterior, sin dependencias en tiempo de ejecución. Consulte
[Instalación](https://terrylinooo.github.io/shieldon.py/es/guide/installation.html).

## Inicio rápido

Envuelva su aplicación en el middleware. Para una aplicación ASGI (FastAPI,
Starlette, Litestar, Quart, el manejador ASGI de Django, ...):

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

Para una aplicación WSGI (Flask, el manejador WSGI de Django, Pyramid, Bottle,
Falcon, ...), envuélvala en `WsgiMiddleware` en lugar de usar la última línea
anterior:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Detrás de un CDN o de un balanceador de carga, indíqueselo primero a Shieldon;
de lo contrario, todos los visitantes parecerán tener la dirección del proxy y
el propio proxy acabará bloqueado:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Programe la limpieza (reglas caducadas, registros antiguos, contadores
caducados) en un solo servidor, por ejemplo a diario desde cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[Instalación](https://terrylinooo.github.io/shieldon.py/es/guide/installation.html) recorre la configuración completa, y
[Middleware y frameworks](https://terrylinooo.github.io/shieldon.py/es/guide/middleware.html) ofrece una receta para cada
framework.

## Documentación

La documentación completa está en
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/es/).

- **Primeros pasos:** [Instalación](https://terrylinooo.github.io/shieldon.py/es/guide/installation.html),
  [Cómo funciona](https://terrylinooo.github.io/shieldon.py/es/guide/how-it-works.html),
  [Configuración](https://terrylinooo.github.io/shieldon.py/es/guide/configuration.html),
  [Middleware y frameworks](https://terrylinooo.github.io/shieldon.py/es/guide/middleware.html).
- **Protección:** [Componentes de reglas](https://terrylinooo.github.io/shieldon.py/es/guide/rule-components.html),
  [Honeypot](https://terrylinooo.github.io/shieldon.py/es/guide/honeypot.html),
  [Sondas de escáneres](https://terrylinooo.github.io/shieldon.py/es/guide/scanner-probes.html),
  [Bloquear peticiones hechas para otros sitios](https://terrylinooo.github.io/shieldon.py/es/guide/cross-site-bans.html),
  [La cookie de JavaScript](https://terrylinooo.github.io/shieldon.py/es/guide/javascript-cookie.html),
  [Controladores de CAPTCHA](https://terrylinooo.github.io/shieldon.py/es/guide/captcha.html).
- **Operaciones:** [Bloqueos, autorizaciones y limpieza](https://terrylinooo.github.io/shieldon.py/es/guide/actions.html),
  [Almacenamiento](https://terrylinooo.github.io/shieldon.py/es/guide/storage.html),
  [Alertas](https://terrylinooo.github.io/shieldon.py/es/guide/alerts.html),
  [Firewalls perimetrales](https://terrylinooo.github.io/shieldon.py/es/guide/edge-firewalls.html),
  [Bloqueo en el servidor con fail2ban](https://terrylinooo.github.io/shieldon.py/es/guide/fail2ban.html),
  [Ejecución en varios servidores](https://terrylinooo.github.io/shieldon.py/es/guide/several-servers.html),
  [Limitaciones conocidas](https://terrylinooo.github.io/shieldon.py/es/guide/known-limitations.html).
- **Extensión:** [Extensión](https://terrylinooo.github.io/shieldon.py/es/guide/extending.html).
- **Colaboradores:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) explica cómo este port
  sigue el código fuente PHP y cada diferencia deliberada;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) enumera los cambios de cada versión.

## Desarrollo

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
```

## También disponible para

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), con integración de primer nivel para Laravel ([documentación](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Autor

Creado por **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Español)](https://terryl.in/es/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Licencia

MIT. Consulte [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
