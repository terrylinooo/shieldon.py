# Instalación

[Toda la documentación](README.md)

Esta guía instala Shieldon en una aplicación web en Python: el paquete, sus
tablas, el firewall, el middleware, la dirección del cliente detrás de un
proxy y la limpieza programada. Termina con lo que debe hacer después de
actualizar Shieldon. Para el middleware de su framework, consulte
[Middleware y frameworks](middleware.md).

## Requisitos {#requirements}

- Python 3.12 o superior. Shieldon **no tiene dependencias en tiempo de
  ejecución**: solo la biblioteca estándar (SQLite mediante `sqlite3`, HTTP
  mediante `urllib`, el CAPTCHA de imagen y el rompecabezas deslizante
  mediante un pequeño codificador PNG integrado).
- Una base de datos para las reglas almacenadas, los registros y los
  ajustes: SQLite, que incluye la biblioteca estándar, o MySQL, MariaDB y
  PostgreSQL mediante el controlador DB-API 2.0 que usted instale (PyMySQL,
  mysqlclient, MySQL Connector, MariaDB Connector, psycopg, psycopg2 o
  pg8000). Consulte [Almacenamiento](storage.md).
- Un almacén de contadores que compartan todos los workers: la base de datos
  (`SqlCounterStore`) o una caché propia como Redis (`CacheCounterStore`).
- Cualquier framework que hable WSGI (PEP 3333) o ASGI 3, o ninguno.
- Google reCAPTCHA y Cloudflare Turnstile necesitan sus claves; los tres
  CAPTCHA autoalojados solo necesitan un secreto. Consulte
  [Controladores CAPTCHA](captcha.md).

## Instalar el paquete {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## Crear las tablas {#create-the-tables}

`SqlSchema(db).create()` crea las tablas e índices que todavía no existen.
Cada sentencia es idempotente, por lo que es seguro ejecutarla en cada
despliegue, y volver a ejecutarla tras una actualización añade lo que trae
una versión nueva:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

Las tablas se llaman `shieldon_rules`, `shieldon_logs`, etc.; el segundo
argumento de `Database` cambia el prefijo. Son las mismas tablas del paquete
PHP, de modo que una aplicación Python y una aplicación PHP pueden compartir
una misma base de datos.

> **Cree las tablas antes de poner el middleware delante de su
> aplicación.** Las reglas almacenadas se leen en cada petición. Mientras
> las tablas no existan, y siempre que la base de datos esté caída, las
> peticiones que pasan por el middleware fallan con un error en lugar de
> pasar sin comprobación: el firewall falla de forma segura (fail-closed).

## Construir el firewall {#build-the-firewall}

Construya los almacenes, las etapas y el `Firewall` una sola vez, al
iniciarse el proceso, en un módulo propio (`myapp/firewall.py` a
continuación):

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

Las etapas se ejecutan en el orden en que las enumera, y la primera que
llega a un veredicto decide; [Cómo funciona](how-it-works.md#the-inspection-pipeline)
ofrece el orden completo y [Configuración](configuration.md#the-stages) las
opciones de cada etapa. A diferencia del paquete PHP, nada está activado por
defecto: un `FrequencyFilter` sin límites no cuenta nada, así que indíquele
los límites que desee (5, 60, 1.000 y 5.000 son los valores predeterminados
del paquete PHP).

`secrets.token_urlsafe(32)` genera un secreto para el CAPTCHA. Guárdelo en su
configuración o en el entorno, el mismo en todos los servidores.

## Envolver su aplicación {#wrap-your-application}

Ponga el middleware delante de su aplicación, en la capa más externa, para
que se ejecute antes que cualquier cosa que haga trabajo real (sesiones,
autenticación, la base de datos):

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[Middleware y frameworks](middleware.md) contiene la receta para cada
framework y lo que el middleware responde a un visitante bloqueado o
desafiado.

## Detrás de un CDN o un balanceador de carga {#behind-a-cdn-or-a-load-balancer}

Detrás de un CDN o un balanceador de carga, la conexión proviene del proxy,
no del visitante. Hasta que se le indique a Shieldon, todos los visitantes
tienen la dirección del proxy: todos comparten un mismo conjunto de
contadores, unos pocos minutos de mucho tráfico desafían a todo el mundo, y
un bloqueo recae sobre el proxy y, con él, sobre todos los visitantes.
Configure esto antes de poner el middleware delante de su aplicación, con el
`VisitorFactory` que le pasa:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **Detrás de un servicio perimetral**, `VisitorFactory.for_edge()` lee la
  dirección del cliente desde la cabecera del servicio perimetral, y solo
  cuando la conexión proviene de los rangos publicados por ese servicio. Si
  tiene un balanceador de carga propio entre el servicio perimetral y su
  aplicación, inclúyalo también (`proxies=[...]`). Consulte
  [La IP real del cliente detrás de un servicio perimetral](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **Detrás de un balanceador de carga o un proxy inverso propio**, indique
  sus direcciones en `trusted_proxies`; Shieldon recorre `X-Forwarded-For`
  desde la derecha saltándolas.
- **Detrás de nginx en un socket Unix** (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`), el servidor no ve ninguna dirección de cliente y
  cada petición lanza `ValueError`. Haga que nginx envíe el cliente
  (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) y use
  `VisitorFactory(trust_unix_socket=True)`, solo cuando nada más que su
  proxy pueda acceder al socket.

## Programar la limpieza {#schedule-the-clean-up}

Las reglas caducadas, los registros antiguos y los contadores caducados se
eliminan mediante una tarea programada, nunca durante una petición.
Ejecútela en un solo servidor, por ejemplo a diario desde cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

Consulte [Bloqueos, autorizaciones y la limpieza](actions.md#the-clean-up).

## Después de actualizar Shieldon {#after-updating-shieldon}

Después de `pip install --upgrade shieldon`, ejecute `SqlSchema(db).create()`
una vez más (o deje que lo haga su despliegue) para crear las nuevas tablas e
índices, y luego reinicie sus workers. [CHANGELOG.md](../../../CHANGELOG.md)
enumera los cambios por versión.

## Consulte también {#see-also}

- [Cómo funciona](how-it-works.md): qué hace el middleware con cada
  petición.
- [Configuración](configuration.md): las opciones de cada etapa.
- [Almacenamiento](storage.md): MySQL, MariaDB y PostgreSQL.
