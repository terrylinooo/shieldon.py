# Installation

[All documentation](README.md)

This guide installs Shieldon in a Python web application: the package,
its tables, the firewall, the middleware, the client's address behind a
proxy and the scheduled clean-up. It ends with what to do after updating
Shieldon. For the middleware in your framework, see
[Middleware and frameworks](middleware.md).

## Requirements

- Python 3.12 or later. Shieldon has **no runtime dependencies**: the
  standard library only (SQLite through `sqlite3`, HTTP through `urllib`,
  the image CAPTCHA and the slider puzzle through a small built-in PNG
  encoder).
- A database for the stored rules, logs and settings: SQLite, which the
  standard library ships, or MySQL, MariaDB and PostgreSQL through the
  DB-API 2.0 driver you install (PyMySQL, mysqlclient, MySQL Connector,
  MariaDB Connector, psycopg, psycopg2 or pg8000). See [Storage](storage.md).
- A counter store every worker shares: the database (`SqlCounterStore`),
  or a cache of your own such as Redis (`CacheCounterStore`).
- Any framework that speaks WSGI (PEP 3333) or ASGI 3, or none.
- Google reCAPTCHA and Cloudflare Turnstile need their keys; the three
  self-hosted CAPTCHAs need only a secret. See [CAPTCHA drivers](captcha.md).

## Install the package

```bash
pip install shieldon
# or
uv add shieldon
```

## Create the tables

`SqlSchema(db).create()` creates the tables and indexes that do not exist
yet. Every statement is idempotent, so it is safe to run on every deploy,
and running it again after an upgrade adds what a new version brings:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

The tables are named `shieldon_rules`, `shieldon_logs` and so on; the
second argument of `Database` changes the prefix. They are the PHP
package's tables, so a Python app and a PHP app can share one database.

> **Create the tables before you put the middleware in front of your
> app.** The stored rules are read on every request. Until the tables
> exist, and whenever the database is down, requests through the
> middleware fail with an error instead of going through unchecked: the
> firewall fails closed.

## Build the firewall

Build the stores, the stages and the `Firewall` once, when the process
starts, in a module of your own (`myapp/firewall.py` below):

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

The stages run in the order you list them, and the first that reaches a
verdict decides; [How it works](how-it-works.md#the-inspection-pipeline)
gives the full order and [Configuration](configuration.md#the-stages)
every stage's options. Unlike the PHP package, nothing is on by default:
a `FrequencyFilter` without limits counts nothing, so give it the limits
you want (5, 60, 1,000 and 5,000 are the PHP package's defaults).

`secrets.token_urlsafe(32)` makes a CAPTCHA secret. Keep it in your
configuration or the environment, the same on every server.

## Wrap your application

Put the middleware in front of your application, outermost, so it runs
before anything that does real work (sessions, authentication, the
database):

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[Middleware and frameworks](middleware.md) has the recipe for each
framework, and what the middleware answers a blocked or challenged
visitor.

## Behind a CDN or a load balancer

Behind a CDN or a load balancer, the connection comes from the proxy, not
the visitor. Until Shieldon is told, every visitor has the proxy's
address: they all share one set of counters, a few busy minutes
challenge everyone, and a ban falls on the proxy, and with it on every
visitor. Set this up before you put the middleware in front of your app,
with the `VisitorFactory` you give it:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **Behind an edge**, `VisitorFactory.for_edge()` reads the client's
  address from the edge's header, and only when the connection comes from
  the edge's published ranges. With a load balancer of your own between
  the edge and your app, list it too (`proxies=[...]`). See
  [The real client IP behind an edge](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **Behind a load balancer or a reverse proxy of your own**, list its
  addresses in `trusted_proxies`; Shieldon walks `X-Forwarded-For` from
  the right past them.
- **Behind nginx on a Unix socket** (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`), the server sees no client address at all and
  every request raises `ValueError`. Have nginx send the client
  (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) and use
  `VisitorFactory(trust_unix_socket=True)`, only when nothing but your
  proxy can reach the socket.

## Schedule the clean-up

Expired rules, old logs and expired counters are deleted by a scheduled
job, never on a request. Run it on one server, for example daily from
cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

See [Bans, allows and the clean-up](actions.md#the-clean-up).

## After updating Shieldon

After `pip install --upgrade shieldon`, run `SqlSchema(db).create()` once
more (or let your deploy run it) for the new tables and indexes, then
restart your workers. [CHANGELOG.md](../../CHANGELOG.md) lists the changes
per release.

## See also

- [How it works](how-it-works.md): what the middleware does with each
  request.
- [Configuration](configuration.md): every stage's options.
- [Storage](storage.md): MySQL, MariaDB and PostgreSQL.
