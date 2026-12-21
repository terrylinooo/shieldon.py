# Shieldon for Python documentation

The guides for installing, configuring and running Shieldon for Python, a
web application firewall for any Python web application, with ASGI and
WSGI middleware. Start with [Installation](installation.md) and
[How it works](how-it-works.md); the rest can be read in any order. The
project's front page is the [README](../../README.md).

This package is the port of [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core, the PHP package, with the same detection rules, defaults, stored
tables and data formats. The PHP package's Laravel pages (the admin panel,
the REST API, the MCP server, the Artisan commands) have no Python
counterpart: here you wire the firewall in code, and change it at run time
with [actions](actions.md) and [run-time settings](configuration.md#run-time-settings).

## Getting started

| Document | What it covers |
|---|---|
| [Installation](installation.md) | Requirements, the package, the tables, building the firewall, the client's address behind a CDN or load balancer, the scheduled clean-up, updating Shieldon. |
| [How it works](how-it-works.md) | The terms, the layers, the inspection pipeline, verdicts, rules, filters and bans. |
| [Configuration](configuration.md) | The options of every stage, run-time settings, and the pages visitors see. |
| [Middleware and frameworks](middleware.md) | What the ASGI and WSGI middleware answer, and the recipes for Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon, Pyramid, Bottle, Sanic and aiohttp. |

## Protection

| Document | What it covers |
|---|---|
| [Rule components](rule-components.md) | Ordering and switching the stages, the order check, components built from data, trying a request. |
| [Honeypot](honeypot.md) | Decoy URLs hidden in your JavaScript that ban whoever requests one. |
| [Scanner probes](scanner-probes.md) | Denying the paths vulnerability scanners try, and banning those who keep trying. |
| [Ban requests made for other sites](cross-site-bans.md) | Why a request a browser made for another site is not banned by default, and the switch that bans it. |
| [The JavaScript cookie](javascript-cookie.md) | Challenging clients that run no JavaScript, and keeping AJAX and API clients working. |
| [CAPTCHA drivers](captcha.md) | Image, proof of work, slider puzzle, reCAPTCHA and Turnstile: what each proves and costs. |

## Operations

| Document | What it covers |
|---|---|
| [Bans, allows and the clean-up](actions.md) | Banning and allowing addresses from your code, and pruning what expired. |
| [Storage](storage.md) | The SQL stores on SQLite, MySQL, MariaDB or PostgreSQL, the counter stores, and the tables. |
| [Alerts](alerts.md) | Ban alerts on Slack, Discord and Telegram, and the flood protection. |
| [Edge firewalls](edge-firewalls.md) | Pushing permanent bans to Cloudflare, AWS WAF, Google Cloud Armor or Azure WAF, and reading the client's address behind an edge. |
| [Blocking on the server with fail2ban](fail2ban.md) | Dropping banned addresses on a single server reached directly. |
| [Running on several servers](several-servers.md) | What state lives where and what every server must share. |
| [Known limitations](known-limitations.md) | Trade-offs to know about. |

## Extending

| Document | What it covers |
|---|---|
| [Extending](extending.md) | Stages, CAPTCHA drivers, stores and settings of your own. |

## For contributors

[PORTING.md](../../PORTING.md) explains how this port follows the PHP
source, and lists every deliberate difference.
[CHANGELOG.md](../../CHANGELOG.md) lists the changes per release.
