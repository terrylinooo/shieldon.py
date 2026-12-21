# Installazione

[Tutta la documentazione](README.md)

Questa guida installa Shieldon in un'applicazione web Python: il pacchetto, le sue tabelle, il firewall, il middleware, l'indirizzo del client dietro un proxy e la pulizia pianificata. Si conclude con cosa fare dopo aver aggiornato Shieldon. Per il middleware nel tuo framework, consulta [Middleware e framework](middleware.md).

## Requisiti {#requirements}

- Python 3.12 o successivo. Shieldon **non ha dipendenze a runtime**: solo la libreria standard (SQLite tramite `sqlite3`, HTTP tramite `urllib`, il CAPTCHA a immagine e il puzzle a scorrimento tramite un piccolo encoder PNG integrato).
- Un database per le regole salvate, i log e le impostazioni: SQLite, incluso nella libreria standard, oppure MySQL, MariaDB e PostgreSQL tramite il driver DB-API 2.0 che installi tu (PyMySQL, mysqlclient, MySQL Connector, MariaDB Connector, psycopg, psycopg2 o pg8000). Consulta [Archiviazione](storage.md).
- Uno store dei contatori condiviso da tutti i worker: il database (`SqlCounterStore`) oppure una tua cache come Redis (`CacheCounterStore`).
- Qualsiasi framework che parli WSGI (PEP 3333) o ASGI 3, oppure nessuno.
- Google reCAPTCHA e Cloudflare Turnstile richiedono le proprie chiavi; i tre CAPTCHA self-hosted richiedono solo un segreto. Consulta [Driver CAPTCHA](captcha.md).

## Installare il pacchetto {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## Creare le tabelle {#create-the-tables}

`SqlSchema(db).create()` crea le tabelle e gli indici che non esistono ancora. Ogni istruzione è idempotente, quindi è sicuro eseguirla a ogni deploy, e rieseguirla dopo un aggiornamento aggiunge ciò che porta la nuova versione:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

Le tabelle si chiamano `shieldon_rules`, `shieldon_logs` e così via; il secondo argomento di `Database` cambia il prefisso. Sono le stesse tabelle del pacchetto PHP, quindi un'app Python e un'app PHP possono condividere un unico database.

> **Crea le tabelle prima di mettere il middleware davanti alla tua app.** Le regole salvate vengono lette a ogni richiesta. Finché le tabelle non esistono, e ogni volta che il database non è raggiungibile, le richieste che passano dal middleware falliscono con un errore invece di passare senza controllo: il firewall fallisce in modo chiuso (fail closed).

## Costruire il firewall {#build-the-firewall}

Costruisci gli store, le fasi e il `Firewall` una sola volta, all'avvio del processo, in un tuo modulo (`myapp/firewall.py` qui sotto):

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

Le fasi vengono eseguite nell'ordine in cui le elenchi, e decide la prima che arriva a un verdetto; [Come funziona](how-it-works.md#the-inspection-pipeline) riporta l'ordine completo e [Configurazione](configuration.md#the-stages) le opzioni di ogni fase. A differenza del pacchetto PHP, nulla è attivo per impostazione predefinita: un `FrequencyFilter` senza limiti non conta nulla, quindi assegnagli i limiti che desideri (5, 60, 1.000 e 5.000 sono i valori predefiniti del pacchetto PHP).

`secrets.token_urlsafe(32)` genera un segreto per il CAPTCHA. Conservalo nella configurazione o nell'ambiente, identico su ogni server.

## Avvolgere l'applicazione {#wrap-your-application}

Metti il middleware davanti alla tua applicazione, come livello più esterno, in modo che venga eseguito prima di qualsiasi cosa che svolga lavoro reale (sessioni, autenticazione, database):

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[Middleware e framework](middleware.md) contiene la ricetta per ciascun framework e cosa risponde il middleware a un visitatore bloccato o sfidato.

## Dietro un CDN o un load balancer {#behind-a-cdn-or-a-load-balancer}

Dietro un CDN o un load balancer, la connessione proviene dal proxy, non dal visitatore. Finché Shieldon non ne viene informato, ogni visitatore ha l'indirizzo del proxy: condividono tutti un unico insieme di contatori, pochi minuti di traffico intenso sottopongono una sfida a tutti e un ban colpisce il proxy, e con esso ogni visitatore. Configura questo aspetto prima di mettere il middleware davanti alla tua app, con il `VisitorFactory` che gli passi:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **Dietro un edge**, `VisitorFactory.for_edge()` legge l'indirizzo del client dall'header dell'edge, e solo quando la connessione proviene dagli intervalli pubblicati dall'edge. Con un tuo load balancer tra l'edge e la tua app, elenca anche quello (`proxies=[...]`). Consulta [Il vero IP del client dietro un edge](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **Dietro un tuo load balancer o reverse proxy**, elencane gli indirizzi in `trusted_proxies`; Shieldon percorre `X-Forwarded-For` da destra, oltrepassandoli.
- **Dietro nginx su un socket Unix** (`gunicorn --bind unix:...`, `uvicorn --uds ...`), il server non vede alcun indirizzo del client e ogni richiesta solleva `ValueError`. Fai in modo che nginx invii il client (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) e usa `VisitorFactory(trust_unix_socket=True)`, solo quando nient'altro che il tuo proxy può raggiungere il socket.

## Pianificare la pulizia {#schedule-the-clean-up}

Le regole scadute, i log vecchi e i contatori scaduti vengono eliminati da un job pianificato, mai durante una richiesta. Eseguilo su un solo server, ad esempio ogni giorno tramite cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

Consulta [Ban, autorizzazioni e pulizia](actions.md#the-clean-up).

## Dopo l'aggiornamento di Shieldon {#after-updating-shieldon}

Dopo `pip install --upgrade shieldon`, esegui ancora una volta `SqlSchema(db).create()` (o lascia che lo faccia il tuo deploy) per le nuove tabelle e i nuovi indici, poi riavvia i worker. [CHANGELOG.md](../../../CHANGELOG.md) elenca le modifiche di ogni release.

## Vedi anche {#see-also}

- [Come funziona](how-it-works.md): cosa fa il middleware con ogni richiesta.
- [Configurazione](configuration.md): le opzioni di ogni fase.
- [Archiviazione](storage.md): MySQL, MariaDB e PostgreSQL.
