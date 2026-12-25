<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Build-Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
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

Jede Anfrage durchläuft in Ihrer App eine Pipeline aus Stufen. Regeln
entscheiden anhand der Merkmale der Anfrage, Filter anhand des Verhaltens des
Clients. Die erste Stufe, die zu einer Entscheidung kommt, entscheidet:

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
- **[Regelkomponenten](https://terrylinooo.github.io/shieldon.py/de/guide/rule-components.html)**: Stufen zur
  Laufzeit neu anordnen und umschalten, geprüft durch einen Reihenfolgeprüfung,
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

Diese Pipeline ist im Code festgelegt. Damit das Admin-Panel die Stufen zur
Laufzeit neu ordnen, ein- und ausschalten und um Komponenten ergänzen kann,
bauen Sie die Firewall stattdessen aus einer Konfiguration („Den Speicher
wählen“ weiter unten).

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

## Den Speicher wählen

Statt jeden Speicher im Code anzulegen, können Sie in einer Konfiguration
festlegen, wo alles abgelegt wird, so wie es `config/shieldon.php` im
PHP-Paket tut, und `shieldon.config.build()` daraus die Speicher, die
Bausteine der Firewall und die Optionen des Admin-Panels erzeugen lassen.
Jeden Speicher selbst anzulegen (wie im Schnellstart) funktioniert weiterhin,
für alles, was die Konfiguration nicht abdeckt.

| Schlüssel | Werte | Bedeutung |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Wo die Regeln, Protokolle, Einstellungen, der Edge-Zustand sowie die Konten, die Zwei-Faktor-Richtlinie, die Ratenbegrenzungen und (standardmäßig) die Sitzungen des Panels liegen. `memory` hält alles im Prozess: nur für Tests und Demos, nach einem Neustart ist nichts mehr da. Ohne Treiber: `sqlite`, wenn `path` gesetzt ist, sonst `memory`. |
| `database.path` | eine Datei | Die SQLite-Datei, geöffnet mit `sqlite3` aus der Standardbibliothek; fehlt sie, wird sie angelegt, lesbar nur für ihren Eigentümer. |
| `database.connection` | Ihre Verbindung | Eine DB-API-2.0-Verbindung oder eine Funktion ohne Argument, die eine öffnet; Pflicht für `mysql` und `pgsql`. `build()` ruft die Funktion einmal auf und behält genau diese Verbindung für die Lebensdauer des `Setup`: Es verbindet sich nie neu (etwa nach einem MySQL-`wait_timeout`), Wiederverbinden und Pooling sind also Sache Ihrer App. Die Verbindung bleibt Ihre: Shieldon schließt sie nie, und die von einer Funktion geöffnete ist `setup.database.connection`. |
| `database.prefix` | `shieldon_` | Das Präfix der Tabellen. |
| `counters.driver` | `database`, `cache`, `memory` | Wo die Zähler der Filter und der CAPTCHAs liegen; standardmäßig `database` (`memory` bei der `memory`-Datenbank). `database` bedeutet dort, wo `database.driver` die Daten ablegt, bei `memory` also im Prozess. |
| `counters.cache` | Ihr Cache | Ein `Cache` (`shieldon.contracts.cache`) für den Treiber `cache`, etwa ein Redis-Adapter. |
| `panel.sessions.driver`, `panel.sessions.cache` | wie `counters` | Wo die Sitzungen des Admin-Panels liegen. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | Die Optionen des Panels (`PanelOptions`, siehe [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Ohne geheimen Schlüssel wird das Panel nicht ausgeliefert, der Befehl `shieldon` funktioniert trotzdem. |

`ShieldonConfig.from_mapping()`, `from_json()`, `from_file()` und `from_env()`
lesen sie ein, und die Umgebungsvariablen `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY` und `SHIELDON_PANEL_SESSION_MINUTES` ergänzen, was
sie offenlässt: Ein Schlüssel aus der Konfiguration hat Vorrang vor der
Umgebung, die Umgebung vor den Standardwerten. Die Umgebung beschreibt aber
nie die Hälfte einer anderen Datenbank: Gibt die Konfiguration `database.path`
an, wird `SHIELDON_DB_DRIVER` nicht verwendet, und gibt sie
`database.connection` oder einen anderen Treiber als `sqlite` an, wird
`SHIELDON_DB_PATH` nicht verwendet. `from_mapping()` und `from_file()` lesen
standardmäßig die Umgebung des Prozesses; Code, der seine gesamte
Konfiguration selbst aufbaut (Tests eingeschlossen), übergibt `env={}`, damit
sich keine verirrte `SHIELDON_*`-Variable einschleicht. Ein Fehler ist ein
`ConfigError`, der den Schlüssel nennt und die Variable, aus der ein Wert
stammt, etwa `database.connection is required for driver mysql ...
(database.driver from SHIELDON_DB_DRIVER)`. Nichts ist global: `build()` gibt
ein `Setup` zurück, das alles enthält und das Ihre App einbindet.

Welcher Treiber passt, hängt davon ab, wie viele Prozesse und Server sich die
Firewall teilen:

| Wo | Datenbank | Zähler | Panel-Sitzungen |
| --- | --- | --- | --- |
| Ein Prozess (Tests, Demos) | `memory` | `memory` | `memory` |
| Mehrere Prozesse auf einem Server (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Mehrere Server | `mysql`, `pgsql` | `database` oder `cache` auf einem gemeinsamen Redis | `database` oder `cache` auf einem gemeinsamen Redis |

`memory` gilt pro Prozess: Unter `gunicorn -w 4` hat jeder Worker seine
eigenen Sperren, Zähler und Panel-Sitzungen, und ein Besucher, den einer
sperrt, wird vom nächsten hereingelassen. `sqlite` ist eine Datei auf einem
Host: Dessen Prozesse teilen sie sich, andere Server nicht. Die
`database`-Zähler sind atomar (eine SQL-Anweisung pro Zählung). Die
`cache`-Zähler lesen und schreiben in zwei Schritten, wie die des PHP-Pakets,
sodass zwei gleichzeitige Anfragen eine Zählung verlieren können: Ein Filter
greift dann etwas später. Wählen Sie sie wegen der Last, die sie der Datenbank
abnehmen, nicht wegen ihrer Genauigkeit.

Eine SQLite-Datei:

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

`shieldon.guard()` ist der `Guard` der Middleware auf `shieldon.firewall()`
und liest bei jeder Anfrage, was die Einstellungsseite des Panels speichert:
wie lange ein herausgeforderter Besucher gesperrt bleibt
(`bans.temporary_seconds`), das CAPTCHA (`captcha.driver`, unter denen, die
Sie `build(captchas={"image": ImageCaptcha(...), "pow": ...})` übergeben) und
ob die Sperrseite den Grund und einen Kontaktlink zeigt (`pages.*`). Hinter
Cloudflare, CloudFront, dem Load Balancer von Google oder Azure Front Door
übergeben Sie `build(trusted_edge=TrustedEdge.CLOUDFLARE)`:
`shieldon.visitors()` liest dann die Adresse des Clients aus dem Header des
Edge und vertraut dabei den Adressbereichen des Edge, wie die Seite
„Edge-Firewalls“ des Panels sie pflegt (in der Datenbank, sodass eine Änderung
innerhalb einer Minute auf jedem Server gilt). Planen Sie die Jobs ein, die
den Rest lesen:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(oder `shieldon.prune()` und `shieldon.sync_edge()` aus einem eigenen Job).
Eine dauerhafte Sperre der Firewall startet außerdem im Hintergrund eine
Edge-Synchronisierung, wenn `edge.sync_on_change` aktiviert ist, und
`shieldon.ban_alerts(channels)` meldet die Ereignisse, die
`notifications.events` nennt (registrieren Sie seine `listeners()` beim
`EventDispatcher`, den Sie `build(events=...)` übergeben).

`shieldon.firewall()` führt die Standardstufen des PHP-Pakets aus (die
IP-Regel, die gespeicherten Regeln, die vertrauenswürdigen Crawler, den
Honeypot, die Scanner-Probes, die User-Agent- und Header-Regeln, den
Frequenzfilter), jede aus den geltenden Einstellungen gebaut, in der
Reihenfolge und mit den Schaltern, die die Seite „Regelkomponenten“ des Panels
speichert, die dort gebauten Komponenten eingeschlossen. Eine im Panel
gespeicherte Änderung gilt ab der nächsten Anfrage, in jedem Prozess und auf
jedem Server, der die Datenbank teilt, ohne Neustart: Die Firewall liest die
gespeicherten Einstellungen bei jeder Anfrage (eine Abfrage, kein Cache; eine
weitere nur für diese Zeilen, solange eine Komponente eingeschaltet ist) und
baut ihre Stufen nur neu, wenn sie sich geändert haben.

Wählen Sie die Stufen in ihrer Standardreihenfolge mit `stages`: die ID einer
von Shieldons eigenen Stufen, die Shieldon aus den Einstellungen baut (`"ip"`,
`"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`, `"user_agent"`,
`"header"`, `"rdns"`, `"frequency"`, `"cookie"`, `"referer"`,
`"multi_session"`, `"session_limit"`), eine eigene Stufenklasse oder eine
bereits gebaute Stufe. Shieldons Stufen, die Sie weglassen, erscheinen
weiterhin im Panel, ausgeschaltet. `factories` baut eine Stufe anhand ihrer
ID, nur wenn sie eingeschaltet ist, aus einem `StageContext` (die geltenden
Einstellungen, das Layout, die Speicher) und kann ersetzen, wie eine von
Shieldons eigenen gebaut wird:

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

Eine von Hand gebaute `InspectionPipeline` funktioniert weiterhin
(`shieldon.firewall(pipeline)` oder `Firewall(pipeline)` wie im Schnellstart),
für fortgeschrittene Fälle: Sie führt ihre Stufen so aus, wie sie übergeben
wurden, sodass die im Panel gespeicherte Reihenfolge und die Schalter für sie
nicht gelten. Das Panel erkennt das nur in einem Fall: Wurde der letzte Aufruf
von `shieldon.firewall(pipeline)` in dem Prozess gemacht, der das Panel
ausliefert, warnt seine Systemseite (ein späterer Aufruf von
`shieldon.firewall()` hebt die Warnung auf). Ein selbst gebautes
`Firewall(...)` oder ein Aufruf von `shieldon.firewall(pipeline)` in einem
anderen Prozess oder Worker ist nicht erkennbar: Die Systemseite sagt dann
nur, dass sich die gespeicherten Stufen bauen lassen und dass
`shieldon.firewall()` sie ausführt, und zeigt keine Warnung.
`shieldon.resolve_challenge()` setzt die Zählungen der Pipeline zurück, die
der letzte Aufruf von `shieldon.firewall()` ausführt; übergeben Sie Ihre
eigene (`resolve_challenge(pipeline)`), wenn Sie die `Firewall` selbst bauen.

Dasselbe aus einer JSON-Datei oder allein aus der Umgebung:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (oder PostgreSQL mit `"pgsql"`) über die Verbindung Ihrer App; der
Treiber ist Ihre Wahl (PyMySQL, mysqlclient, MySQL Connector, psycopg,
psycopg2 ...), da Shieldon keine Abhängigkeiten hat. JSON kann keine
Verbindung enthalten, also übergeben Sie sie als Objekt:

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

Die Zähler und die Sitzungen des Panels in Redis, der Rest in der Datenbank:
Ein `Cache` besteht aus vier Methoden, ein Adapter über redis-py ist also nur
ein paar Zeilen lang:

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

Der Befehl `shieldon` liest dieselbe Konfiguration (`--config FILE` oder die
Umgebungsvariablen): `shieldon migrate --config /etc/myapp/shieldon.json` legt
die Tabellen an, `shieldon admin create ada --config /etc/myapp/shieldon.json`
den ersten Owner. Ihre MySQL- oder PostgreSQL-Verbindung kann er nicht öffnen;
führen Sie ihn dort also aus einem eigenen Skript aus, mit der Konfiguration,
die Ihre App baut:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Admin-Panel (Vorschau)

Das Admin-Panel von Shieldon (das React-Frontend des PHP-Pakets, gebaut und im
Wheel mitgeliefert, sodass kein Node nötig ist) läuft als eigene ASGI- oder
WSGI-App unter `/shieldon`. Diese Vorschau meldet an (ein Passwort, dann ein
TOTP-Code oder ein Wiederherstellungscode, wenn die
Zwei-Faktor-Authentifizierung aktiv ist), hält die Sitzung serverseitig hinter
einem opaken Cookie mit CSRF-Token, fragt vor sensiblen Änderungen erneut nach
dem Passwort (Sudo-Modus), bremst das Erraten von Passwörtern und Codes und
liefert die Kontoseite aus: das Passwort, die Zwei-Faktor-Authentifizierung
und die Wiederherstellungscodes. Sie liefert auch die übrigen Seiten aus: das
Dashboard, die Regeln, das Firewall-Protokoll, das Audit-Protokoll (in seiner
eigenen Tabelle `panel_audit`), die Benutzer, die Einstellungen und die
Systemseite mit ihren Zustandsprüfungen sowie die Seiten „Edge-Firewalls“
(Test und Sperrliste jedes Anbieters, die Adressbereiche der Edge-Netzwerke)
und die Seite „Regelkomponenten“ (die Pipeline, die Befunde zu ihrer
Reihenfolge, ein Anfragetester und der Probe-Tester). Die Firewall, die
`shieldon.firewall()` baut, führt die Stufen so aus, wie die Seite
„Regelkomponenten“ sie speichert, sodass das, was das Dashboard und diese
Seite zeigen, das ist, was die Firewall ausführt; ein Panel ohne Pipeline
(`PanelOptions(pipeline=...)`, das `build()` setzt) kann das nicht
feststellen, und seine Systemseite sagt das auch. Jede Änderung über die
Seiten (die Regeln, die Einstellungen, das Logo, die Benutzer und die
Zwei-Faktor-Richtlinie, die Edge-Sperrliste, die Adressbereiche und die
Synchronisierung, die Pipeline und die Komponenten) läuft über dieselben
Core-Aktionen auf den Speichern der Firewall und gilt daher ab der nächsten
Anfrage in jedem Prozess, der den Speicher teilt. Die REST-API und der
MCP-Server sind in dieser Portierung noch nicht enthalten. Die Seiten sprechen
von diesem Paket (seinen Einstellungen, `ShieldonConfig`, seinen Klassen und
Befehlen), nicht von dem PHP-Paket, aus dem es übernommen wurde. Die
Ausbaustufen beschreibt
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md).

Legen Sie den ersten Owner über die Kommandozeile an (das Panel hat keine
Registrierungsseite), in der SQLite-Datei, die die Konten enthält:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Binden Sie das Panel dann neben Ihrer App ein; `shieldon.asgi_panel()` aus der
Konfiguration („Den Speicher wählen“ oben) übergibt ihm außerdem die Regeln,
das Protokoll und die Einstellungen der Firewall zur Anzeige und legt das
Audit-Protokoll in der Datenbank ab:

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

`WsgiPanel` ist dasselbe für WSGI.
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
listet jede Option auf, beschreibt, wie das Frontend aus dem PHP-Repository
übernommen und gebaut wird, und was sich unterscheidet.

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
  [Speicher](https://terrylinooo.github.io/shieldon.py/de/guide/storage.html),
  [Benachrichtigungen](https://terrylinooo.github.io/shieldon.py/de/guide/alerts.html),
  [Edge-Firewalls](https://terrylinooo.github.io/shieldon.py/de/guide/edge-firewalls.html),
  [Auf dem Server mit fail2ban blockieren](https://terrylinooo.github.io/shieldon.py/de/guide/fail2ban.html),
  [Betrieb auf mehreren Servern](https://terrylinooo.github.io/shieldon.py/de/guide/several-servers.html),
  [Bekannte Einschränkungen](https://terrylinooo.github.io/shieldon.py/de/guide/known-limitations.html).
- **Erweitern:** [Erweitern](https://terrylinooo.github.io/shieldon.py/de/guide/extending.html).
- **Mitwirkende:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) erklärt, wie diese
  Portierung dem PHP-Quellcode folgt, und jede bewusste Abweichung;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) listet die Änderungen pro Release auf.

## Entwicklung

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## Auch verfügbar für

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), mit erstklassiger Laravel-Integration ([Dokumentation](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Autor

Erstellt von **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Deutsch)](https://terryl.in/de/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Lizenz

MIT. Siehe [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
