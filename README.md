<h1><img src="https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Build Status"></a>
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

## Admin panel (preview)

The Shieldon admin panel (the PHP package's React frontend, built and
bundled in the wheel, so no Node is needed) runs as an ASGI or WSGI app of
its own under `/shieldon`. This preview signs in (a password, then a TOTP
code or a recovery code when two-factor authentication is on), keeps the
session server-side behind an opaque cookie with a CSRF token, asks for the
password again before sensitive changes (sudo mode), throttles password
and code guessing, and serves the Account page: the password, two-factor
authentication and recovery codes. The other pages' API (rules, logs, edge
firewalls, settings, users...) arrives in later stages. See
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) for
the stages.

Create the first Owner from the command line (the panel has no sign-up
page), in the SQLite file that keeps the accounts:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DATABASE
```

Then mount the panel beside your app:

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions
from shieldon.panel.stores import (
    PanelSchema,
    SqlAccountStore,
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
