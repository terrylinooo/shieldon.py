<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Estado de la compilación"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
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

Este pipeline queda fijado en el código. Para que el panel de administración
pueda reordenar las etapas, activarlas o desactivarlas y añadir componentes en
tiempo de ejecución, construya el firewall a partir de una configuración (más
abajo, en «Elegir el almacenamiento»).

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

## Elegir el almacenamiento

En lugar de crear cada almacén en el código, puede indicar en una
configuración dónde se guarda todo, como hace el `config/shieldon.php` del
paquete PHP, y dejar que `shieldon.config.build()` cree a partir de ella los
almacenes, las piezas del firewall y las opciones del panel de
administración. Crear cada almacén usted mismo (como en el inicio rápido)
sigue funcionando para todo lo que la configuración no cubre.

| Clave | Valores | Qué es |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Dónde están las reglas, los registros, los ajustes, el estado perimetral y las cuentas del panel, su política de autenticación en dos factores, sus límites de frecuencia y (por defecto) sus sesiones. `memory` lo guarda todo en el proceso: solo para pruebas y demos, nada sobrevive a un reinicio. Sin controlador: `sqlite` si `path` está definido, `memory` en caso contrario. |
| `database.path` | un archivo | El archivo SQLite, abierto con el módulo `sqlite3` de la biblioteca estándar; si no existe se crea, legible solo por su propietario. |
| `database.connection` | su conexión | Una conexión DB-API 2.0, o una función sin argumentos que abra una; obligatoria para `mysql` y `pgsql`. `build()` llama a la función una sola vez y conserva esa conexión durante toda la vida del `Setup`: nunca se reconecta (por ejemplo, tras un `wait_timeout` de MySQL), así que la reconexión y el pooling corren por cuenta de su aplicación. La conexión sigue siendo suya: Shieldon nunca la cierra, y la que abrió una función es `setup.database.connection`. |
| `database.prefix` | `shieldon_` | El prefijo de las tablas. |
| `counters.driver` | `database`, `cache`, `memory` | Dónde están los contadores de los filtros y de los CAPTCHA; `database` por defecto (`memory` con la base de datos `memory`). `database` significa allí donde `database.driver` guarda los datos, es decir, en el proceso con `memory`. |
| `counters.cache` | su caché | Un `Cache` (`shieldon.contracts.cache`) para el controlador `cache`, como un adaptador de Redis. |
| `panel.sessions.driver`, `panel.sessions.cache` | como `counters` | Dónde están las sesiones del panel de administración. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | Las opciones del panel (`PanelOptions`, consulte [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Sin clave secreta el panel no se sirve, y el comando `shieldon` sigue funcionando. |

`ShieldonConfig.from_mapping()`, `from_json()`, `from_file()` y
`from_env()` la leen, y las variables de entorno `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY` y `SHIELDON_PANEL_SESSION_MINUTES` completan lo
que omite: una clave que fija la configuración prevalece sobre el entorno, y
el entorno sobre los valores predeterminados. Eso sí, el entorno nunca
describe la mitad de otra base de datos: cuando la configuración da
`database.path`, no se usa `SHIELDON_DB_DRIVER`, y cuando da
`database.connection` o un controlador distinto de `sqlite`, no se usa
`SHIELDON_DB_PATH`. `from_mapping()` y `from_file()` leen por defecto el
entorno del proceso; el código que construye toda su configuración (las
pruebas, entre otros) pasa `env={}` para que no se cuele ninguna variable
`SHIELDON_*` perdida. Un error es un `ConfigError` que nombra la clave, y la
variable de la que vino un valor, como `database.connection is required for
driver mysql ... (database.driver from SHIELDON_DB_DRIVER)`. Nada es global:
`build()` devuelve un `Setup` que lo contiene todo, para que su aplicación lo
monte.

El controlador adecuado depende de cuántos procesos y servidores comparten el
firewall:

| Dónde | Base de datos | Contadores | Sesiones del panel |
| --- | --- | --- | --- |
| Un solo proceso (pruebas, demos) | `memory` | `memory` | `memory` |
| Varios procesos en un servidor (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Varios servidores | `mysql`, `pgsql` | `database`, o `cache` sobre un Redis compartido | `database`, o `cache` sobre un Redis compartido |

`memory` es propio de cada proceso: con `gunicorn -w 4`, cada worker tiene sus
propios bloqueos, contadores y sesiones del panel, y un visitante bloqueado
por uno entra por el siguiente. `sqlite` es un archivo en un solo host: sus
procesos lo comparten, los demás servidores no pueden. Los contadores
`database` son atómicos (una sentencia SQL por cada conteo). Los contadores
`cache` leen y escriben en dos pasos, como los del paquete PHP, así que dos
peticiones simultáneas pueden perder un conteo: el filtro salta entonces un
poco más tarde. Elíjalos por la carga que le quitan a la base de datos, no
por su exactitud.

Un archivo SQLite:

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

`shieldon.guard()` es el `Guard` del middleware sobre `shieldon.firewall()`,
con lo que guarda la página Ajustes del panel, leído en cada petición: cuánto
tiempo sigue bloqueado un visitante al que se le planteó un desafío
(`bans.temporary_seconds`), el CAPTCHA (`captcha.driver`, entre los que usted
pasa a `build(captchas={"image": ImageCaptcha(...), "pow": ...})`), y si la
página de bloqueo muestra el motivo y un enlace de contacto (`pages.*`).
Detrás de Cloudflare, CloudFront, el balanceador de carga de Google o Azure
Front Door, pase `build(trusted_edge=TrustedEdge.CLOUDFLARE)`:
`shieldon.visitors()` lee entonces la dirección del cliente de la cabecera del
perímetro, y confía en los rangos del perímetro tal como los guarda la página
Firewalls perimetrales del panel (en la base de datos, así que un cambio se
aplica en todos los servidores en menos de un minuto). Programe las tareas
que leen el resto:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(o `shieldon.prune()` y `shieldon.sync_edge()` desde una tarea propia). Un
bloqueo permanente que hace el firewall también inicia una sincronización
perimetral en segundo plano cuando `edge.sync_on_change` está activado, y
`shieldon.ban_alerts(channels)` envía alertas de los eventos que nombra
`notifications.events` (registre sus `listeners()` en el `EventDispatcher`
que pasa a `build(events=...)`).

`shieldon.firewall()` ejecuta las etapas predeterminadas del paquete PHP (la
regla de IP, las reglas almacenadas, los rastreadores de confianza, el
honeypot, las sondas de escáneres, las reglas de agente de usuario y de
cabeceras, el filtro de frecuencia), cada una construida con los ajustes
vigentes, en el orden y con la activación que guarda la página Componentes de
reglas del panel, incluidos los componentes creados allí. Un cambio guardado
en el panel rige desde la siguiente petición, en todos los procesos y
servidores que comparten la base de datos, sin reiniciar nada: el firewall
lee los ajustes almacenados en cada petición (una consulta, sin caché; una
más, solo para esas filas, mientras haya algún componente activado) y
reconstruye sus etapas solo cuando han cambiado.

Elija las etapas, en su orden predeterminado, con `stages`: el id de una de
las etapas propias de Shieldon, que Shieldon construye a partir de los
ajustes (`"ip"`, `"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`,
`"user_agent"`, `"header"`, `"rdns"`, `"frequency"`, `"cookie"`,
`"referer"`, `"multi_session"`, `"session_limit"`), una clase de etapa
propia, o una etapa ya construida. Las etapas de Shieldon que deje fuera
siguen apareciendo en el panel, desactivadas. `factories` construye una etapa
a partir de su id, solo cuando está activada, desde un `StageContext` (los
ajustes vigentes, la disposición, los almacenes), y puede sustituir la forma
en que se construye una de las etapas propias de Shieldon:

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

Un `InspectionPipeline` construido a mano sigue funcionando
(`shieldon.firewall(pipeline)`, o `Firewall(pipeline)` como en el inicio
rápido), para usos avanzados: ejecuta sus etapas tal como se le dan, así que
el orden y la activación guardados en el panel no se le aplican. El panel
solo puede detectarlo en un caso: cuando la última llamada a
`shieldon.firewall(pipeline)` se hizo en el proceso que sirve el panel, su
página Sistema muestra una advertencia (una llamada posterior a
`shieldon.firewall()` la borra). Un `Firewall(...)` que usted construye, o una
llamada a `shieldon.firewall(pipeline)` en otro proceso o worker, no se puede
ver: la página Sistema dice entonces solo que las etapas almacenadas se
construyen y que `shieldon.firewall()` las ejecuta, y no muestra ninguna
advertencia. `shieldon.resolve_challenge()` reinicia los conteos del pipeline
que ejecuta la última llamada a `shieldon.firewall()`; pásele el suyo
(`resolve_challenge(pipeline)`) cuando construya usted el `Firewall`.

Lo mismo desde un archivo JSON, o solo desde el entorno:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (o PostgreSQL con `"pgsql"`) sobre la conexión de su aplicación; el
controlador lo elige usted (PyMySQL, mysqlclient, MySQL Connector, psycopg,
psycopg2...), ya que Shieldon no tiene dependencias. JSON no puede contener
una conexión, así que pásela como objeto:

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

Los contadores y las sesiones del panel en Redis, el resto en la base de
datos: un `Cache` son cuatro métodos, así que un adaptador sobre redis-py
ocupa unas pocas líneas:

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

El comando `shieldon` lee la misma configuración (`--config FILE`, o las
variables de entorno): `shieldon migrate --config /etc/myapp/shieldon.json`
crea las tablas, y `shieldon admin create ada --config
/etc/myapp/shieldon.json`, el primer Owner. No puede abrir su conexión de
MySQL o PostgreSQL, así que en esos casos ejecútelo desde un script propio,
con la configuración que construye su aplicación:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Panel de administración (vista previa)

El panel de administración de Shieldon (el frontend React del paquete PHP,
compilado e incluido en el wheel, así que no hace falta Node) se ejecuta como
una aplicación ASGI o WSGI independiente bajo `/shieldon`. Esta vista previa
inicia sesión (una contraseña y luego un código TOTP o un código de
recuperación cuando la autenticación en dos factores está activada), guarda
la sesión en el servidor tras una cookie opaca con un token CSRF, vuelve a
pedir la contraseña antes de los cambios sensibles (modo sudo), limita los
intentos de adivinar contraseñas y códigos, y sirve la página Cuenta: la
contraseña, la autenticación en dos factores y los códigos de recuperación.
También sirve las demás páginas: el panel de control, las reglas, el registro
del firewall, el registro de auditoría (guardado en su propia tabla
`panel_audit`), los usuarios, los ajustes y la página Sistema con sus
comprobaciones de estado, además de las páginas Firewalls perimetrales (la
prueba y la lista de bloqueo de cada proveedor, los rangos de las redes
perimetrales) y la página Componentes de reglas (el pipeline, las
observaciones sobre su orden, un probador de peticiones y el probador de
sondas). El firewall que construye `shieldon.firewall()` ejecuta las etapas
tal como las guarda la página Componentes de reglas, de modo que lo que
muestran el panel de control y esa página es lo que ejecuta el firewall; un
panel al que no se le da ningún pipeline (`PanelOptions(pipeline=...)`, que
`build()` establece) no puede saberlo, y su página Sistema lo indica. Cada
cambio que hacen las páginas (las reglas, los ajustes, el logotipo, los
usuarios y la política de dos factores, la lista de bloqueo, los rangos y la
sincronización perimetrales, el pipeline y los componentes) pasa por las
mismas acciones del Core sobre los almacenes del firewall, así que rige desde
la siguiente petición, en todos los procesos que comparten el almacén. La API
REST y el servidor MCP aún no están en este port. Sus páginas hablan de este
paquete (sus ajustes, `ShieldonConfig`, sus clases y comandos), no del paquete
PHP del que se copió. Consulte
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) para
ver las etapas.

Cree el primer Owner desde la línea de comandos (el panel no tiene página de
registro), en el archivo SQLite que guarda las cuentas:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Después monte el panel junto a su aplicación; `shieldon.asgi_panel()`, a
partir de la configuración (más arriba, en «Elegir el almacenamiento»),
también le da las reglas, el registro y los ajustes del firewall para
mostrarlos, y guarda el registro de auditoría en la base de datos:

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

`WsgiPanel` es lo mismo para WSGI. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
enumera todas las opciones, explica cómo se copia el frontend desde el
repositorio PHP y cómo se compila, y qué es diferente.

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
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## También disponible para

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), con integración de primer nivel para Laravel ([documentación](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Autor

Creado por **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Español)](https://terryl.in/es/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Licencia

MIT. Consulte [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
