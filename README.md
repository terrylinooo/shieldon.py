<h1><img src="https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Build Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Latest Version"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Python Version"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <strong>English</strong> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.zh-tw.md">繁體中文</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.zh-cn.md">简体中文</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.ja.md">日本語</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.ko.md">한국어</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.fr.md">Français</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.de.md">Deutsch</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.es.md">Español</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.pt.md">Português</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.it.md">Italiano</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.ru.md">Русский</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.tr.md">Türkçe</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.vi.md">Tiếng Việt</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.id.md">Bahasa Indonesia</a> ·
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/readmes/README.ar.md">العربية</a>
</p>

A web application firewall for Python, with ASGI and WSGI middleware for
any framework: the port of [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core.

Shieldon looks at every request before your application does. It denies
addresses and crawlers you do not want, verifies search engines by DNS,
counts how fast and how strangely each client browses, and shows a CAPTCHA
to the ones that look like scripts. A visitor who solves it goes on
browsing; a script that keeps hammering can be banned for good, and
permanent bans can be pushed to Cloudflare, AWS WAF, Google Cloud Armor or
Azure WAF so the client is dropped before it reaches your server.

It needs only the standard library (SQLite through `sqlite3`, HTTP through
`urllib`, the image CAPTCHA through a small built-in PNG encoder), is
typed (`py.typed`, checked with `mypy --strict`) and is tested at 100%
line coverage on Python 3.12, 3.13 and 3.14. It keeps the PHP package's
detection rules, defaults, stored tables and data formats, so a Python app
and a PHP app can share one database.

## How it defends

![Shieldon's layers: requests pass the edge firewall (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), which drops banned clients, then an optional server firewall run by fail2ban, then the ASGI or WSGI middleware in your Python app, whose pipeline allows, denies, challenges with a CAPTCHA or queues each request. Bans that expire stay in the app; permanent and manual bans are pushed out to the edge.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Every request runs through a pipeline of stages in your app. Rules decide
from what the request looks like, filters from how the client behaves. The
first stage that reaches a verdict decides:

| Verdict | What the visitor gets |
|---|---|
| allow | Your application. |
| deny | A 403 page. |
| challenge | A 403 page with a CAPTCHA. Solving it lifts the temporary ban and sends the visitor back to the page they asked for. |
| queue | A 503 page saying the site is busy. |

A suspicious client gets a CAPTCHA and a temporary ban; one that keeps
going can be banned for good, and permanent bans can be pushed out to your
edge firewall. On a single server with no edge in front,
[fail2ban](https://terrylinooo.github.io/shieldon.py/guide/fail2ban.html) can drop them at the server's own firewall
instead. See [How it works](https://terrylinooo.github.io/shieldon.py/guide/how-it-works.html).

## Features

- **[Rules](https://terrylinooo.github.io/shieldon.py/guide/how-it-works.html#rules)**: IP allow and deny lists, stored
  bans, user agents, headers and reverse DNS.
- **[Trusted crawlers](https://terrylinooo.github.io/shieldon.py/guide/how-it-works.html#rules)**: Google, Bing and
  others verified by DNS; impostors are denied.
- **[Behaviour filters](https://terrylinooo.github.io/shieldon.py/guide/how-it-works.html#filters)**: request rates, a
  [JavaScript cookie](https://terrylinooo.github.io/shieldon.py/guide/javascript-cookie.html), the referer, sessions per
  client and visitors online.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/guide/captcha.html)**: an image, a proof of work or a slider
  puzzle with no third party, or reCAPTCHA and Turnstile.
- **[Honeypot](https://terrylinooo.github.io/shieldon.py/guide/honeypot.html)**: decoy URLs hidden in your JavaScript
  ban the scanners that request them.
- **[Scanner probes](https://terrylinooo.github.io/shieldon.py/guide/scanner-probes.html)**: `/.env`, `/wp-login.php`
  and the other paths scanners try are denied, and a scanner that keeps
  trying is banned.
- **[Rule components](https://terrylinooo.github.io/shieldon.py/guide/rule-components.html)**: reorder and switch the
  stages at run time, checked by an order judge, and build rules from
  data.
- **[Edge firewalls](https://terrylinooo.github.io/shieldon.py/guide/edge-firewalls.html)**: permanent bans pushed to
  Cloudflare, AWS WAF, Google Cloud Armor or Azure WAF, with no cloud SDK.
- **[Alerts](https://terrylinooo.github.io/shieldon.py/guide/alerts.html)**: Slack, Discord and Telegram, with flood
  protection.
- **[Run-time settings and actions](https://terrylinooo.github.io/shieldon.py/guide/actions.html)**: ban, unban, allow,
  prune, and change the limits without a deploy.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/guide/middleware.html)**: one ASGI and one WSGI middleware,
  with recipes for Django, Flask, FastAPI, Starlette, Litestar, Quart,
  Falcon, Pyramid, Bottle, Sanic and aiohttp.
- **[Several servers](https://terrylinooo.github.io/shieldon.py/guide/several-servers.html)**: SQLite, MySQL, MariaDB
  or PostgreSQL through the DB-API driver you install, shared by every
  server and worker.

## Install

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 or later, with no runtime dependencies. See
[Installation](https://terrylinooo.github.io/shieldon.py/guide/installation.html).

## Quick start

Wrap your application in the middleware. For an ASGI app (FastAPI,
Starlette, Litestar, Quart, Django's ASGI handler, ...):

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

This pipeline is fixed in code. To let the admin panel reorder the
stages, switch them and add components at run time, build the firewall
from a configuration instead ("Choosing the storage" below).

For a WSGI app (Flask, Django's WSGI handler, Pyramid, Bottle, Falcon,
...), wrap it in `WsgiMiddleware` instead of the last line above:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Behind a CDN or a load balancer, tell Shieldon first, or every visitor
looks like the proxy's address and the proxy itself gets banned:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Schedule the clean-up (expired rules, old logs, expired counters) on one
server, for example daily from cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[Installation](https://terrylinooo.github.io/shieldon.py/guide/installation.html) walks through the whole setup, and
[Middleware and frameworks](https://terrylinooo.github.io/shieldon.py/guide/middleware.html) has a recipe for each
framework.

## Choosing the storage

Instead of making each store in code, you can pick where everything is
kept in a configuration, as the PHP package's `config/shieldon.php` does,
and let `shieldon.config.build()` make the stores, the firewall's pieces
and the admin panel's options from it. Making each store yourself (as in
the quick start) still works, for anything the configuration does not
cover.

| Key | Values | What it is |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Where the rules, logs, settings, edge state and the panel's accounts, two-factor policy, rate limits and (by default) sessions are. `memory` keeps everything in the process: for tests and demos only, nothing survives a restart. Without a driver: `sqlite` when `path` is set, `memory` otherwise. |
| `database.path` | a file | The SQLite file, opened with the standard library's `sqlite3`; made, readable by its owner only, when missing. |
| `database.connection` | your connection | A DB-API 2.0 connection, or a function of no argument that opens one; required for `mysql` and `pgsql`. `build()` calls the function once and keeps that one connection for the life of the `Setup`: it never reconnects (after a MySQL `wait_timeout`, say), so reconnecting and pooling are your app's. It stays yours: Shieldon never closes it, and the one a function opened is `setup.database.connection`. |
| `database.prefix` | `shieldon_` | The tables' prefix. |
| `counters.driver` | `database`, `cache`, `memory` | Where the filters' and the CAPTCHAs' counters are; `database` by default (`memory` with the `memory` database). `database` means wherever `database.driver` keeps things, so in the process with `memory`. |
| `counters.cache` | your cache | A `Cache` (`shieldon.contracts.cache`) for the `cache` driver, such as a Redis adapter. |
| `panel.sessions.driver`, `panel.sessions.cache` | as `counters` | Where the admin panel's sessions are. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | The panel's options (`PanelOptions`, see [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Without a secret key the panel is not served, and the `shieldon` command still works. |

`ShieldonConfig.from_mapping()`, `from_json()`, `from_file()` and
`from_env()` read it, and the environment variables `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY` and `SHIELDON_PANEL_SESSION_MINUTES` fill in
what it leaves out: a key the configuration sets wins over the
environment, and the environment over the defaults. The environment
never describes half of another database, though: when the configuration
gives `database.path`, `SHIELDON_DB_DRIVER` is not used, and when it gives
`database.connection` or a driver other than `sqlite`, `SHIELDON_DB_PATH`
is not. `from_mapping()` and `from_file()` read the process's environment
by default; code that builds its whole configuration (tests among them)
passes `env={}` so no stray `SHIELDON_*` variable creeps in. A mistake is
a `ConfigError` naming the key, and the variable a value came from, such
as `database.connection is required for driver mysql ... (database.driver
from SHIELDON_DB_DRIVER)`. Nothing is global: `build()` returns a `Setup`
holding everything, for your app to mount.

Which driver fits depends on how many processes and servers share the
firewall:

| Where | Database | Counters | Panel sessions |
| --- | --- | --- | --- |
| One process (tests, demos) | `memory` | `memory` | `memory` |
| Several processes on one server (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Several servers | `mysql`, `pgsql` | `database`, or `cache` on a shared Redis | `database`, or `cache` on a shared Redis |

`memory` is per process: under `gunicorn -w 4` each worker has its own
bans, counters and panel sessions, and a visitor banned by one is let in
by the next. `sqlite` is a file on one host: its processes share it, other
servers cannot. The `database` counters are atomic (one SQL statement per
count). The `cache` counters read and write in two steps, as the PHP
package's do, so two requests at the same moment can lose a count: a
filter then trips a little later. Choose them for the load they take off
the database, not for exactness.

A SQLite file:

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

`shieldon.guard()` is the middleware's `Guard` on `shieldon.firewall()`,
with what the panel's Settings page stores read on each request: how long
a challenged visitor stays banned (`bans.temporary_seconds`), the CAPTCHA
(`captcha.driver`, among those you give `build(captchas={"image":
ImageCaptcha(...), "pow": ...})`), and whether the blocked page shows the
reason and a contact link (`pages.*`). Behind Cloudflare, CloudFront,
Google's load balancer or Azure Front Door, give
`build(trusted_edge=TrustedEdge.CLOUDFLARE)`: `shieldon.visitors()` then
reads the client's address from the edge's header, trusting the edge's
ranges as the panel's Edge firewalls page keeps them (in the database,
so an edit applies to every server within a minute). Schedule the jobs
that read the rest:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(or `shieldon.prune()` and `shieldon.sync_edge()` from a job of your
own). A permanent ban the firewall makes also starts an edge sync in the
background when `edge.sync_on_change` is on, and `shieldon.ban_alerts(channels)`
alerts for the events `notifications.events` names (register its
`listeners()` with the `EventDispatcher` you give `build(events=...)`).

`shieldon.firewall()` runs the PHP package's default stages (the IP rule,
the stored rules, the trusted crawlers, the honeypot, the scanner probes,
the user agent and header rules, the frequency filter), each built from
the settings in force, in the order and with the switches the panel's
Rule components page stores, the components built there included. A
change saved in the panel is in force on the next request, in every
process and server that shares the database, with no restart: the
firewall reads the stored settings on each request (one query, no
cache; one more, for those rows alone, while any component is switched
on) and rebuilds its stages only when they changed.

Choose the stages, in their default order, with `stages`: the id of one
of Shieldon's own stages, which Shieldon builds from the settings
(`"ip"`, `"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`,
`"user_agent"`, `"header"`, `"rdns"`, `"frequency"`, `"cookie"`,
`"referer"`, `"multi_session"`, `"session_limit"`), a stage class of your
own, or a stage built already. Shieldon's stages you leave out are still
listed in the panel, switched off. `factories` builds a stage by its id,
only when it is switched on, from a `StageContext` (the settings in force,
the layout, the stores), and can replace how one of Shieldon's own is
built:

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

An `InspectionPipeline` you build by hand still works
(`shieldon.firewall(pipeline)`, or `Firewall(pipeline)` as in the quick
start), for advanced use: it runs its stages as given, so the order and
the switches stored in the panel do not apply to it. The panel can tell
only in one case: when the last `shieldon.firewall(pipeline)` call was
made in the process that serves the panel, its System page warns (a
later `shieldon.firewall()` clears it). A `Firewall(...)` you build
yourself, or a `shieldon.firewall(pipeline)` call in another process or
worker, cannot be seen: the System page then says only that the stored
stages build and that `shieldon.firewall()` runs them, and shows no
warning. `shieldon.resolve_challenge()` resets the counts of the pipeline
the last `shieldon.firewall()` call runs; give it yours
(`resolve_challenge(pipeline)`) when you build the `Firewall` yourself.

The same from a JSON file, or from the environment alone:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (or PostgreSQL with `"pgsql"`) on your app's connection; the driver
is yours (PyMySQL, mysqlclient, MySQL Connector, psycopg, psycopg2...),
since Shieldon has no dependency. JSON cannot hold a connection, so give it
as an object:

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

The counters and the panel's sessions in Redis, the rest in the
database: a `Cache` is four methods, so an adapter over redis-py is a few
lines:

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

The `shieldon` command reads the same configuration (`--config FILE`, or
the environment variables): `shieldon migrate --config
/etc/myapp/shieldon.json` creates the tables, `shieldon admin create ada
--config /etc/myapp/shieldon.json` the first Owner. It cannot open your
MySQL or PostgreSQL connection, so on those run it from a script of your
own, with the configuration your app builds:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Admin panel (preview)

The Shieldon admin panel (the PHP package's React frontend, built and
bundled in the wheel, so no Node is needed) runs as an ASGI or WSGI app of
its own under `/shieldon`. This preview signs in (a password, then a TOTP
code or a recovery code when two-factor authentication is on), keeps the
session server-side behind an opaque cookie with a CSRF token, asks for the
password again before sensitive changes (sudo mode), throttles password
and code guessing, and serves the Account page: the password, two-factor
authentication and recovery codes. It also serves the other pages: the
dashboard, the rules, the firewall log, the audit log (kept in its own
`panel_audit` table), the users, the settings and the System page with its
health checks, and the Edge firewalls pages (each provider's
test and blocklist, the edge networks' ranges) and the Rule components
page (the pipeline, its order's findings, a request tester and the probes
tester). The firewall `shieldon.firewall()` builds runs the stages as
the Rule components page stores them, so what the dashboard and that page
show is what the firewall runs; a panel given no pipeline
(`PanelOptions(pipeline=...)`, which `build()` sets) cannot tell, and its
System page says so. Every change the pages make (the rules, the
settings, the logo, the users and the two-factor policy, the edge
blocklist, ranges and sync, the pipeline and the components) goes
through the same Core actions on the firewall's stores, so it is in force
on the next request, in every process sharing the store. The REST API and
the MCP server are not in this port yet. Its pages speak of this package (its
settings, `ShieldonConfig`, its classes and commands), not of the PHP
package it was copied from. See
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) for
the stages.

Create the first Owner from the command line (the panel has no sign-up
page), in the SQLite file that keeps the accounts:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Then mount the panel beside your app; `shieldon.asgi_panel()` from the
configuration ("Choosing the storage" above) also gives it the firewall's
rules, log and settings to show, and keeps the audit log in the database:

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

`WsgiPanel` is the same for WSGI. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
lists every option, how the frontend is copied from the PHP repository
and built, and what differs.

## Documentation

The full documentation is at
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/).

- **Getting started:** [Installation](https://terrylinooo.github.io/shieldon.py/guide/installation.html),
  [How it works](https://terrylinooo.github.io/shieldon.py/guide/how-it-works.html),
  [Configuration](https://terrylinooo.github.io/shieldon.py/guide/configuration.html),
  [Middleware and frameworks](https://terrylinooo.github.io/shieldon.py/guide/middleware.html).
- **Protection:** [Rule components](https://terrylinooo.github.io/shieldon.py/guide/rule-components.html),
  [Honeypot](https://terrylinooo.github.io/shieldon.py/guide/honeypot.html),
  [Scanner probes](https://terrylinooo.github.io/shieldon.py/guide/scanner-probes.html),
  [Ban requests made for other sites](https://terrylinooo.github.io/shieldon.py/guide/cross-site-bans.html),
  [The JavaScript cookie](https://terrylinooo.github.io/shieldon.py/guide/javascript-cookie.html),
  [CAPTCHA drivers](https://terrylinooo.github.io/shieldon.py/guide/captcha.html).
- **Operations:** [Bans, allows and the clean-up](https://terrylinooo.github.io/shieldon.py/guide/actions.html),
  [Storage](https://terrylinooo.github.io/shieldon.py/guide/storage.html),
  [Alerts](https://terrylinooo.github.io/shieldon.py/guide/alerts.html),
  [Edge firewalls](https://terrylinooo.github.io/shieldon.py/guide/edge-firewalls.html),
  [Blocking on the server with fail2ban](https://terrylinooo.github.io/shieldon.py/guide/fail2ban.html),
  [Running on several servers](https://terrylinooo.github.io/shieldon.py/guide/several-servers.html),
  [Known limitations](https://terrylinooo.github.io/shieldon.py/guide/known-limitations.html).
- **Extending:** [Extending](https://terrylinooo.github.io/shieldon.py/guide/extending.html).
- **Contributors:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) explains how this port
  follows the PHP source and every deliberate difference;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) lists the changes per release.

## Development

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## Also available for

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), with first-class Laravel integration ([documentation](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Author

Created by **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (English)](https://terryl.in/en/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## License

MIT. See [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
