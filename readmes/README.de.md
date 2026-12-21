<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Build-Status"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Neueste Version"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Python-Version"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
  <strong>Deutsch</strong> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Eine Web Application Firewall für Python mit ASGI- und WSGI-Middleware für
jedes Framework: die Portierung von
[Shieldon](https://github.com/terrylinooo/shieldon) 3.x Core.

Shieldon prüft jede Anfrage, noch bevor sie Ihre Anwendung erreicht. Sie
blockiert unerwünschte Adressen und Crawler, verifiziert Suchmaschinen per
DNS, zählt, wie schnell und wie ungewöhnlich sich jeder Client bewegt, und
zeigt denen, die wie Skripte wirken, ein CAPTCHA an. Wer es löst, kann normal
weitersurfen; ein Skript, das weiter angreift, kann dauerhaft gesperrt werden,
und dauerhafte Sperren lassen sich an Cloudflare, AWS WAF, Google Cloud Armor
oder Azure WAF übertragen, sodass der Client verworfen wird, noch bevor er
Ihren Server erreicht.

Sie benötigt nur die Standardbibliothek (SQLite über `sqlite3`, HTTP über
`urllib`, das Bild-CAPTCHA über einen kleinen integrierten PNG-Encoder), ist
typisiert (`py.typed`, geprüft mit `mypy --strict`) und mit 100 %
Zeilenabdeckung auf Python 3.12, 3.13 und 3.14 getestet. Sie übernimmt die
Erkennungsregeln, Standardwerte, gespeicherten Tabellen und Datenformate des
PHP-Pakets, sodass sich eine Python-App und eine PHP-App eine Datenbank teilen
können.

## So funktioniert der Schutz

![Die Schichten von Shieldon: Anfragen passieren zunächst die Edge-Firewall (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), die gesperrte Clients verwirft, danach optional eine Server-Firewall mit fail2ban und anschließend die ASGI- oder WSGI-Middleware in Ihrer Python-App, deren Pipeline jede Anfrage zulässt, ablehnt, mit einem CAPTCHA herausfordert oder in die Warteschlange stellt. Ablaufende Sperren bleiben in der App; dauerhafte und manuelle Sperren werden an das Edge übertragen.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Jede Anfrage durchläuft in Ihrer App eine Pipeline aus Phasen. Regeln
entscheiden anhand der Merkmale der Anfrage, Filter anhand des Verhaltens des
Clients. Die erste Phase, die zu einer Entscheidung kommt, entscheidet:

| Entscheidung | Was der Besucher erhält |
|---|---|
| allow | Ihre Anwendung. |
| deny | Eine 403-Seite. |
| challenge | Eine 403-Seite mit einem CAPTCHA. Wer es löst, hebt die temporäre Sperre auf und gelangt zurück zur angeforderten Seite. |
| queue | Eine 503-Seite mit dem Hinweis, dass die Website ausgelastet ist. |

Ein verdächtiger Client erhält ein CAPTCHA und eine temporäre Sperre; wer
weitermacht, kann dauerhaft gesperrt werden, und dauerhafte Sperren lassen
sich an Ihre Edge-Firewall übertragen. Auf einem einzelnen Server ohne
vorgeschaltetes Edge kann stattdessen
[fail2ban](https://terrylinooo.github.io/shieldon.py/de/guide/fail2ban.html) die Clients an der servereigenen
Firewall blockieren. Siehe [Funktionsweise](https://terrylinooo.github.io/shieldon.py/de/guide/how-it-works.html).

## Funktionen

- **[Regeln](https://terrylinooo.github.io/shieldon.py/de/guide/how-it-works.html#rules)**: IP-Positiv- und
  Negativlisten, gespeicherte Sperren, User-Agents, Header und Reverse-DNS.
- **[Vertrauenswürdige Crawler](https://terrylinooo.github.io/shieldon.py/de/guide/how-it-works.html#rules)**: Google,
  Bing und weitere per DNS verifiziert; Nachahmer werden abgelehnt.
- **[Verhaltensfilter](https://terrylinooo.github.io/shieldon.py/de/guide/how-it-works.html#filters)**: Anfrageraten,
  ein [JavaScript-Cookie](https://terrylinooo.github.io/shieldon.py/de/guide/javascript-cookie.html), der Referer,
  Sitzungen pro Client und Besucher online.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/de/guide/captcha.html)**: Bild, Proof of Work oder
  Slider-Puzzle ohne Drittanbieter – oder reCAPTCHA und Turnstile.
- **[Honeypot](https://terrylinooo.github.io/shieldon.py/de/guide/honeypot.html)**: In Ihrem JavaScript versteckte
  Köder-URLs sperren die Scanner, die sie aufrufen.
- **[Scanner-Probes](https://terrylinooo.github.io/shieldon.py/de/guide/scanner-probes.html)**: `/.env`,
  `/wp-login.php` und die anderen Pfade, die Scanner ausprobieren, werden
  abgelehnt; ein Scanner, der es weiter versucht, wird gesperrt.
- **[Regelkomponenten](https://terrylinooo.github.io/shieldon.py/de/guide/rule-components.html)**: Phasen zur
  Laufzeit neu anordnen und umschalten, geprüft durch einen Reihenfolge-Prüfer,
  und Regeln aus Daten erstellen.
- **[Edge-Firewalls](https://terrylinooo.github.io/shieldon.py/de/guide/edge-firewalls.html)**: Dauerhafte Sperren
  ohne Cloud-SDK an Cloudflare, AWS WAF, Google Cloud Armor oder Azure WAF
  übertragen.
- **[Benachrichtigungen](https://terrylinooo.github.io/shieldon.py/de/guide/alerts.html)**: Slack, Discord und
  Telegram, mit Flood-Schutz.
- **[Laufzeiteinstellungen und Aktionen](https://terrylinooo.github.io/shieldon.py/de/guide/actions.html)**: Sperren,
  entsperren, freigeben, bereinigen und Limits ändern – ohne Deployment.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/de/guide/middleware.html)**: Eine ASGI- und eine
  WSGI-Middleware, mit Rezepten für Django, Flask, FastAPI, Starlette,
  Litestar, Quart, Falcon, Pyramid, Bottle, Sanic und aiohttp.
- **[Mehrere Server](https://terrylinooo.github.io/shieldon.py/de/guide/several-servers.html)**: SQLite, MySQL,
  MariaDB oder PostgreSQL über den von Ihnen installierten DB-API-Treiber,
  gemeinsam genutzt von allen Servern und Workern.

## Installation

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 oder neuer, ohne Laufzeitabhängigkeiten. Siehe
[Installation](https://terrylinooo.github.io/shieldon.py/de/guide/installation.html).

## Schnellstart

Umhüllen Sie Ihre Anwendung mit der Middleware. Für eine ASGI-App (FastAPI,
Starlette, Litestar, Quart, der ASGI-Handler von Django, ...):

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

Für eine WSGI-App (Flask, der WSGI-Handler von Django, Pyramid, Bottle,
Falcon, ...) umhüllen Sie sie statt der letzten Zeile oben mit
`WsgiMiddleware`:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Hinter einem CDN oder Load Balancer müssen Sie das Shieldon zuerst mitteilen,
sonst erscheint jeder Besucher mit der Adresse des Proxys, und der Proxy
selbst wird gesperrt:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Planen Sie die Bereinigung (abgelaufene Regeln, alte Protokolle, abgelaufene
Zähler) auf einem Server ein, zum Beispiel täglich per Cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[Installation](https://terrylinooo.github.io/shieldon.py/de/guide/installation.html) führt durch die gesamte
Einrichtung, und [Middleware und Frameworks](https://terrylinooo.github.io/shieldon.py/de/guide/middleware.html)
enthält ein Rezept für jedes Framework.

## Dokumentation

Die vollständige Dokumentation finden Sie unter
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/de/).

- **Erste Schritte:** [Installation](https://terrylinooo.github.io/shieldon.py/de/guide/installation.html),
  [Funktionsweise](https://terrylinooo.github.io/shieldon.py/de/guide/how-it-works.html),
  [Konfiguration](https://terrylinooo.github.io/shieldon.py/de/guide/configuration.html),
  [Middleware und Frameworks](https://terrylinooo.github.io/shieldon.py/de/guide/middleware.html).
- **Schutz:** [Regelkomponenten](https://terrylinooo.github.io/shieldon.py/de/guide/rule-components.html),
  [Honeypot](https://terrylinooo.github.io/shieldon.py/de/guide/honeypot.html),
  [Scanner-Probes](https://terrylinooo.github.io/shieldon.py/de/guide/scanner-probes.html),
  [Anfragen für fremde Websites sperren](https://terrylinooo.github.io/shieldon.py/de/guide/cross-site-bans.html),
  [Das JavaScript-Cookie](https://terrylinooo.github.io/shieldon.py/de/guide/javascript-cookie.html),
  [CAPTCHA-Treiber](https://terrylinooo.github.io/shieldon.py/de/guide/captcha.html).
- **Betrieb:** [Sperren, Freigaben und die Bereinigung](https://terrylinooo.github.io/shieldon.py/de/guide/actions.html),
  [Speicherung](https://terrylinooo.github.io/shieldon.py/de/guide/storage.html),
  [Benachrichtigungen](https://terrylinooo.github.io/shieldon.py/de/guide/alerts.html),
  [Edge-Firewalls](https://terrylinooo.github.io/shieldon.py/de/guide/edge-firewalls.html),
  [Blockieren auf dem Server mit fail2ban](https://terrylinooo.github.io/shieldon.py/de/guide/fail2ban.html),
  [Betrieb auf mehreren Servern](https://terrylinooo.github.io/shieldon.py/de/guide/several-servers.html),
  [Bekannte Einschränkungen](https://terrylinooo.github.io/shieldon.py/de/guide/known-limitations.html).
- **Erweiterung:** [Erweiterung](https://terrylinooo.github.io/shieldon.py/de/guide/extending.html).
- **Mitwirkende:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) erklärt, wie diese
  Portierung dem PHP-Quellcode folgt, und jede bewusste Abweichung;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) listet die Änderungen pro Release auf.

## Entwicklung

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
```

## Auch verfügbar für

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), mit erstklassiger Laravel-Integration ([Dokumentation](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Autor

Erstellt von **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Deutsch)](https://terryl.in/de/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Lizenz

MIT. Siehe [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
