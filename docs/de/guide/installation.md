# Installation

[Gesamte Dokumentation](README.md)

Diese Anleitung installiert Shieldon in einer Python-Webanwendung: das
Paket, seine Tabellen, die Firewall, die Middleware, die Client-Adresse
hinter einem Proxy und die geplante Bereinigung. Zum Schluss erfahren
Sie, was nach einem Update von Shieldon zu tun ist. Zur Middleware in
Ihrem Framework siehe [Middleware und Frameworks](middleware.md).

## Voraussetzungen {#requirements}

- Python 3.12 oder neuer. Shieldon hat **keine Laufzeitabhängigkeiten**:
  nur die Standardbibliothek (SQLite über `sqlite3`, HTTP über `urllib`,
  das Bild-CAPTCHA und das Slider-Puzzle über einen kleinen eingebauten
  PNG-Encoder).
- Eine Datenbank für die gespeicherten Regeln, Protokolle und
  Einstellungen: SQLite, das die Standardbibliothek mitbringt, oder MySQL,
  MariaDB und PostgreSQL über den DB-API-2.0-Treiber, den Sie installieren
  (PyMySQL, mysqlclient, MySQL Connector, MariaDB Connector, psycopg,
  psycopg2 oder pg8000). Siehe [Speicher](storage.md).
- Ein Zähler-Store, den alle Worker gemeinsam nutzen: die Datenbank
  (`SqlCounterStore`) oder ein eigener Cache wie Redis (`CacheCounterStore`).
- Ein beliebiges Framework, das WSGI (PEP 3333) oder ASGI 3 spricht, oder
  gar keines.
- Google reCAPTCHA und Cloudflare Turnstile benötigen ihre Schlüssel; die
  drei selbst gehosteten CAPTCHAs benötigen nur ein Secret. Siehe
  [CAPTCHA-Treiber](captcha.md).

## Das Paket installieren {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## Die Tabellen anlegen {#create-the-tables}

`SqlSchema(db).create()` legt die Tabellen und Indizes an, die noch nicht
existieren. Jede Anweisung ist idempotent, sodass Sie sie bei jedem
Deployment gefahrlos ausführen können; nach einem Upgrade ergänzt ein
erneuter Aufruf, was eine neue Version mitbringt:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

Die Tabellen heißen `shieldon_rules`, `shieldon_logs` und so weiter; das
zweite Argument von `Database` ändert das Präfix. Es sind die Tabellen
des PHP-Pakets, sodass sich eine Python- und eine PHP-Anwendung eine
Datenbank teilen können.

> **Legen Sie die Tabellen an, bevor Sie die Middleware vor Ihre
> Anwendung setzen.** Die gespeicherten Regeln werden bei jeder Anfrage
> gelesen. Solange die Tabellen nicht existieren, und immer wenn die
> Datenbank nicht erreichbar ist, schlagen Anfragen durch die Middleware
> mit einem Fehler fehl, statt ungeprüft durchgelassen zu werden: Die
> Firewall schlägt geschlossen fehl (fail closed).

## Die Firewall aufbauen {#build-the-firewall}

Bauen Sie die Stores, die Stufen und die `Firewall` einmalig beim Start
des Prozesses auf, in einem eigenen Modul (unten `myapp/firewall.py`):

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

Die Stufen laufen in der Reihenfolge, in der Sie sie auflisten, und die
erste, die zu einer Entscheidung kommt, gibt den Ausschlag;
[Funktionsweise](how-it-works.md#the-inspection-pipeline) zeigt die
vollständige Reihenfolge und [Konfiguration](configuration.md#the-stages)
die Optionen jeder Stufe. Anders als im PHP-Paket ist standardmäßig nichts
aktiv: Ein `FrequencyFilter` ohne Grenzwerte zählt nichts, geben Sie ihm
also die gewünschten Grenzwerte (5, 60, 1.000 und 5.000 sind die
Standardwerte des PHP-Pakets).

`secrets.token_urlsafe(32)` erzeugt ein CAPTCHA-Secret. Bewahren Sie es
in Ihrer Konfiguration oder in der Umgebung auf, auf jedem Server
identisch.

## Ihre Anwendung umhüllen {#wrap-your-application}

Setzen Sie die Middleware als äußerste Schicht vor Ihre Anwendung, damit
sie vor allem läuft, was echte Arbeit verrichtet (Sessions,
Authentifizierung, die Datenbank):

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[Middleware und Frameworks](middleware.md) enthält das Rezept für jedes
Framework und beschreibt, was die Middleware einem blockierten oder
herausgeforderten Besucher antwortet.

## Hinter einem CDN oder Load Balancer {#behind-a-cdn-or-a-load-balancer}

Hinter einem CDN oder Load Balancer kommt die Verbindung vom Proxy, nicht
vom Besucher. Solange Shieldon davon nichts weiß, hat jeder Besucher die
Adresse des Proxys: Alle teilen sich einen Satz Zähler, ein paar
Minuten mit viel Verkehr fordern alle heraus, und eine Sperre trifft den Proxy
und damit jeden Besucher. Richten Sie dies ein, bevor Sie die Middleware
vor Ihre Anwendung setzen, über die `VisitorFactory`, die Sie ihr
übergeben:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **Hinter einem Edge** liest `VisitorFactory.for_edge()` die Adresse des
  Clients aus dem Header des Edge-Anbieters, und zwar nur, wenn die
  Verbindung aus den veröffentlichten Adressbereichen des Edge-Anbieters
  kommt. Steht ein eigener Load Balancer zwischen Edge und Anwendung,
  listen Sie ihn ebenfalls auf (`proxies=[...]`). Siehe
  [Die echte Client-IP hinter einem Edge](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **Hinter einem eigenen Load Balancer oder Reverse Proxy** listen Sie
  dessen Adressen in `trusted_proxies` auf; Shieldon durchläuft
  `X-Forwarded-For` von rechts an ihnen vorbei.
- **Hinter nginx über einen Unix-Socket** (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`) sieht der Server überhaupt keine Client-Adresse, und
  jede Anfrage löst `ValueError` aus. Lassen Sie nginx den Client
  mitsenden (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`)
  und verwenden Sie `VisitorFactory(trust_unix_socket=True)`, aber nur,
  wenn ausschließlich Ihr Proxy den Socket erreichen kann.

## Die Bereinigung planen {#schedule-the-clean-up}

Abgelaufene Regeln, alte Protokolle und abgelaufene Zähler werden von
einem geplanten Job gelöscht, niemals während einer Anfrage. Führen Sie
ihn auf einem Server aus, zum Beispiel täglich per cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

Siehe [Sperren, Freigaben und die Bereinigung](actions.md#the-clean-up).

## Nach einem Update von Shieldon {#after-updating-shieldon}

Führen Sie nach `pip install --upgrade shieldon` noch einmal
`SqlSchema(db).create()` aus (oder lassen Sie es Ihr Deployment
ausführen), um die neuen Tabellen und Indizes anzulegen, und starten Sie
dann Ihre Worker neu. [CHANGELOG.md](../../../CHANGELOG.md) listet die
Änderungen pro Release auf.

## Siehe auch {#see-also}

- [Funktionsweise](how-it-works.md): was die Middleware mit jeder Anfrage
  macht.
- [Konfiguration](configuration.md): die Optionen jeder Stufe.
- [Speicher](storage.md): MySQL, MariaDB und PostgreSQL.
