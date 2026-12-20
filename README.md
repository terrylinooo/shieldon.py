# Shieldon for Python

A web application firewall for Python: the port of
[Shieldon](https://github.com/terrylinooo/shieldon) 3.x Core, with ASGI and
WSGI middleware for any framework.

Shieldon looks at every request before your application does. It denies
addresses and crawlers you do not want, verifies search engines by DNS,
counts how fast and how strangely each client browses, and shows a CAPTCHA
to the ones that look like scripts. A visitor who solves it goes on
browsing; a script that keeps hammering can be banned for good, and
permanent bans can be pushed to Cloudflare, AWS WAF, Google Cloud Armor or
Azure WAF so the client is dropped before it reaches your server.

- Python 3.12 or later. **No runtime dependencies**: the standard library
  only (SQLite through `sqlite3`, HTTP through `urllib`, the image CAPTCHA
  through a small built-in PNG encoder).
- Framework-agnostic: one ASGI and one WSGI middleware, written against
  the bare protocols. See [the framework recipes](https://github.com/terrylinooo/shieldon.py/blob/main/docs/frameworks.md).
- Typed (`py.typed`, checked with `mypy --strict`), tested at 100% line
  coverage on Python 3.12, 3.13 and 3.14.
- The same detection rules, defaults, stored schema and data formats as
  the PHP package, so a Python app and a PHP app can share one database.

## How it defends

Every request runs through a pipeline of stages. Rules decide from what
the request looks like, filters from how the client behaves. The first
stage that reaches a verdict decides:

| Verdict | What the visitor gets |
|---|---|
| allow | Your application. |
| deny | A 403 page. |
| challenge | A 403 page with a CAPTCHA. Solving it lifts the temporary ban and sends the visitor back to the page they asked for. |
| queue | A 503 page saying the site is busy. |

A suspicious client gets a CAPTCHA and a temporary ban; one that keeps
going can be banned for good. See [How it works](https://github.com/terrylinooo/shieldon.py/blob/main/docs/how-it-works.md).

## Features

- **Rules**: IP allow and deny lists, stored bans, user agents, headers,
  reverse DNS, and trusted crawlers (Google, Bing and others) verified by
  DNS, with impostors denied.
- **Behaviour filters**: request rates, a JavaScript cookie, the referer,
  sessions per client and visitors online.
- **CAPTCHA**: an image, a proof of work or a slider puzzle with no third
  party, or reCAPTCHA and Turnstile. See [CAPTCHA drivers](https://github.com/terrylinooo/shieldon.py/blob/main/docs/captcha.md).
- **Honeypot** and **scanner probes**: decoy URLs and the paths scanners
  try (`/.env`, `/wp-login.php`, ...) ban the clients that request them.
- **Edge firewalls**: permanent bans pushed to Cloudflare, AWS WAF,
  Google Cloud Armor or Azure WAF, with no cloud SDK.
- **Alerts**: Slack, Discord and Telegram, with flood protection.
- **Run-time settings and actions**: ban, unban, allow, prune, and change
  the limits without a deploy. See
  [Settings and actions](https://github.com/terrylinooo/shieldon.py/blob/main/docs/settings-and-actions.md).

## Install

```bash
pip install shieldon
# or
uv add shieldon
```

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
...), wrap it in `WsgiMiddleware` instead:

```python
from shieldon.middleware import WsgiMiddleware

app.wsgi_app = WsgiMiddleware(app.wsgi_app, guard)  # Flask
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

[Without a framework](https://github.com/terrylinooo/shieldon.py/blob/main/docs/without-a-framework.md) walks through the
whole setup: the middleware's options, the honeypot, the scanner probes,
alerts and the edge firewalls.

## How the middleware answers

The middleware inspects every HTTP request and WebSocket handshake. An
allowed request goes to your application untouched. Otherwise:

- **deny** answers 403 with a block page, **queue** 503, both with
  `Retry-After` when the visitor may come back.
- **challenge** answers 403 with the CAPTCHA in a form that posts to
  `/shieldon/challenge` (below your app's mount point; the middleware
  answers it, your app never sees it). Solved, the visitor is redirected
  (303) to the page they asked for and goes through; a wrong answer shows
  the form again (422). The answers are not inspected, so they never
  count as more requests against a banned visitor.
- A refused WebSocket is closed before it is accepted (the server answers
  403).

Every page is sent with `Cache-Control: no-store`. Pass `pages=` to
`Guard` to draw them in your site's style, and `form_options=` to give
the CAPTCHA the visitor's language and your CSP nonce. The ASGI middleware
runs the synchronous core in a worker thread (`asyncio.to_thread`), so the
event loop never waits on the database. The verdict is left for your app
in `environ["shieldon.verdict"]` (WSGI) or
`scope["state"]["shieldon.verdict"]` (ASGI), and a request is inspected
once even if the middleware is wrapped twice.

## Documentation

- [How it works](https://github.com/terrylinooo/shieldon.py/blob/main/docs/how-it-works.md): stages, verdicts, rules, filters
  and bans.
- [Framework recipes](https://github.com/terrylinooo/shieldon.py/blob/main/docs/frameworks.md): Django, Flask, FastAPI,
  Starlette, Litestar, Quart, Falcon, Pyramid, Bottle and others.
- [Without a framework](https://github.com/terrylinooo/shieldon.py/blob/main/docs/without-a-framework.md): the full setup,
  honeypot, scanner probes, alerts and edge firewalls.
- [CAPTCHA drivers](https://github.com/terrylinooo/shieldon.py/blob/main/docs/captcha.md).
- [Settings and actions](https://github.com/terrylinooo/shieldon.py/blob/main/docs/settings-and-actions.md): run-time
  settings, bans, allows and the clean-up.
- [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md): how this port follows the PHP source, and
  every deliberate difference.
- [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md).

## Development

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
```

## Author

Created by **Terry Lin**: [terryl.in](https://terryl.in).

## License

MIT. See [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
