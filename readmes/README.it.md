<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Stato della build"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Ultima versione"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Versione di Python"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <strong>Italiano</strong> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Un firewall per applicazioni web in Python, con middleware ASGI e WSGI per
qualsiasi framework: il port di [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core.

Shieldon esamina ogni richiesta prima che lo faccia la tua applicazione. Nega
gli indirizzi e i crawler indesiderati, verifica i motori di ricerca tramite
DNS, conta la velocità e le anomalie di navigazione di ciascun client e mostra
un CAPTCHA a quelli che sembrano script. Un visitatore che lo risolve continua
a navigare; uno script che insiste può essere bannato in modo permanente, e i
ban permanenti possono essere inviati a Cloudflare, AWS WAF, Google Cloud Armor
o Azure WAF, così il client viene scartato prima ancora di raggiungere il tuo
server.

Richiede solo la libreria standard (SQLite tramite `sqlite3`, HTTP tramite
`urllib`, il CAPTCHA a immagine tramite un piccolo encoder PNG integrato), è
tipizzato (`py.typed`, verificato con `mypy --strict`) ed è testato con il 100%
di copertura delle righe su Python 3.12, 3.13 e 3.14. Mantiene le regole di
rilevamento, i valori predefiniti, le tabelle salvate e i formati dei dati del
pacchetto PHP, così un'app Python e un'app PHP possono condividere lo stesso
database.

## Come difende

![I livelli di Shieldon: le richieste attraversano il firewall edge (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), che scarta i client bannati, poi un firewall del server opzionale gestito da fail2ban, quindi il middleware ASGI o WSGI della tua app Python, la cui pipeline consente, nega, sottopone a una sfida CAPTCHA o mette in coda ogni richiesta. I ban che scadono restano nell'app; i ban permanenti e quelli manuali vengono inviati all'edge.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Ogni richiesta attraversa una pipeline di fasi nella tua app. Le regole
decidono in base all'aspetto della richiesta, i filtri in base al comportamento
del client. Decide la prima fase che raggiunge un verdetto:

| Verdetto | Cosa riceve il visitatore |
|---|---|
| allow | La tua applicazione. |
| deny | Una pagina 403. |
| challenge | Una pagina 403 con un CAPTCHA. Risolverlo revoca il ban temporaneo e riporta il visitatore alla pagina che aveva richiesto. |
| queue | Una pagina 503 che indica che il sito è occupato. |

Un client sospetto riceve un CAPTCHA e un ban temporaneo; uno che continua può
essere bannato in modo permanente, e i ban permanenti possono essere inviati al
tuo firewall edge. Su un singolo server senza un edge davanti,
[fail2ban](https://terrylinooo.github.io/shieldon.py/it/guide/fail2ban.html) può invece bloccarli sul firewall del
server stesso. Consulta [Come funziona](https://terrylinooo.github.io/shieldon.py/it/guide/how-it-works.html).

## Funzionalità

- **[Regole](https://terrylinooo.github.io/shieldon.py/it/guide/how-it-works.html#rules)**: liste di IP consentiti e
  negati, ban salvati, user agent, header e DNS inverso.
- **[Crawler attendibili](https://terrylinooo.github.io/shieldon.py/it/guide/how-it-works.html#rules)**: Google, Bing e
  altri verificati tramite DNS; gli impostori vengono negati.
- **[Filtri comportamentali](https://terrylinooo.github.io/shieldon.py/it/guide/how-it-works.html#filters)**: frequenza
  delle richieste, un [cookie JavaScript](https://terrylinooo.github.io/shieldon.py/it/guide/javascript-cookie.html), il
  referer, le sessioni per client e i visitatori online.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/it/guide/captcha.html)**: un'immagine, una proof of work o un
  puzzle a scorrimento senza terze parti, oppure reCAPTCHA e Turnstile.
- **[Honeypot](https://terrylinooo.github.io/shieldon.py/it/guide/honeypot.html)**: URL esca nascosti nel tuo
  JavaScript bannano gli scanner che li richiedono.
- **[Sonde degli scanner](https://terrylinooo.github.io/shieldon.py/it/guide/scanner-probes.html)**: `/.env`,
  `/wp-login.php` e gli altri percorsi provati dagli scanner vengono negati, e
  uno scanner che insiste viene bannato.
- **[Componenti delle regole](https://terrylinooo.github.io/shieldon.py/it/guide/rule-components.html)**: riordina e
  attiva o disattiva le fasi in fase di esecuzione, con la verifica di un
  giudice dell'ordine, e crea regole a partire dai dati.
- **[Firewall edge](https://terrylinooo.github.io/shieldon.py/it/guide/edge-firewalls.html)**: ban permanenti inviati a
  Cloudflare, AWS WAF, Google Cloud Armor o Azure WAF, senza alcun SDK cloud.
- **[Avvisi](https://terrylinooo.github.io/shieldon.py/it/guide/alerts.html)**: Slack, Discord e Telegram, con
  protezione dai flood.
- **[Impostazioni e azioni in fase di esecuzione](https://terrylinooo.github.io/shieldon.py/it/guide/actions.html)**:
  banna, rimuovi i ban, consenti, ripulisci e modifica i limiti senza un deploy.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/it/guide/middleware.html)**: un middleware ASGI e uno WSGI,
  con ricette per Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon,
  Pyramid, Bottle, Sanic e aiohttp.
- **[Più server](https://terrylinooo.github.io/shieldon.py/it/guide/several-servers.html)**: SQLite, MySQL, MariaDB
  o PostgreSQL tramite il driver DB-API che installi, condivisi da tutti i
  server e i worker.

## Installazione

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 o successivo, senza dipendenze a runtime. Consulta
[Installazione](https://terrylinooo.github.io/shieldon.py/it/guide/installation.html).

## Avvio rapido

Avvolgi la tua applicazione nel middleware. Per un'app ASGI (FastAPI,
Starlette, Litestar, Quart, l'handler ASGI di Django, ...):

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

Per un'app WSGI (Flask, l'handler WSGI di Django, Pyramid, Bottle, Falcon,
...), avvolgila in `WsgiMiddleware` al posto dell'ultima riga qui sopra:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Dietro una CDN o un load balancer, comunicalo prima a Shieldon, altrimenti ogni
visitatore sembra avere l'indirizzo del proxy e viene bannato il proxy stesso:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Pianifica la pulizia (regole scadute, log vecchi, contatori scaduti) su un solo
server, ad esempio ogni giorno da cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[Installazione](https://terrylinooo.github.io/shieldon.py/it/guide/installation.html) illustra l'intera configurazione, e
[Middleware e framework](https://terrylinooo.github.io/shieldon.py/it/guide/middleware.html) contiene una ricetta per
ogni framework.

## Documentazione

La documentazione completa è disponibile su
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/it/).

- **Per iniziare:** [Installazione](https://terrylinooo.github.io/shieldon.py/it/guide/installation.html),
  [Come funziona](https://terrylinooo.github.io/shieldon.py/it/guide/how-it-works.html),
  [Configurazione](https://terrylinooo.github.io/shieldon.py/it/guide/configuration.html),
  [Middleware e framework](https://terrylinooo.github.io/shieldon.py/it/guide/middleware.html).
- **Protezione:** [Componenti delle regole](https://terrylinooo.github.io/shieldon.py/it/guide/rule-components.html),
  [Honeypot](https://terrylinooo.github.io/shieldon.py/it/guide/honeypot.html),
  [Sonde degli scanner](https://terrylinooo.github.io/shieldon.py/it/guide/scanner-probes.html),
  [Bannare le richieste effettuate per altri siti](https://terrylinooo.github.io/shieldon.py/it/guide/cross-site-bans.html),
  [Il cookie JavaScript](https://terrylinooo.github.io/shieldon.py/it/guide/javascript-cookie.html),
  [Driver CAPTCHA](https://terrylinooo.github.io/shieldon.py/it/guide/captcha.html).
- **Operazioni:** [Ban, consensi e pulizia](https://terrylinooo.github.io/shieldon.py/it/guide/actions.html),
  [Archiviazione](https://terrylinooo.github.io/shieldon.py/it/guide/storage.html),
  [Avvisi](https://terrylinooo.github.io/shieldon.py/it/guide/alerts.html),
  [Firewall edge](https://terrylinooo.github.io/shieldon.py/it/guide/edge-firewalls.html),
  [Blocco sul server con fail2ban](https://terrylinooo.github.io/shieldon.py/it/guide/fail2ban.html),
  [Esecuzione su più server](https://terrylinooo.github.io/shieldon.py/it/guide/several-servers.html),
  [Limitazioni note](https://terrylinooo.github.io/shieldon.py/it/guide/known-limitations.html).
- **Estensione:** [Estensione](https://terrylinooo.github.io/shieldon.py/it/guide/extending.html).
- **Contributori:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) spiega come questo
  port segue il codice sorgente PHP e ogni differenza intenzionale;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) elenca le modifiche di ogni release.

## Sviluppo

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
```

## Disponibile anche per

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), con integrazione di prima classe per Laravel ([documentazione](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Autore

Creato da **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Italiano)](https://terryl.in/it/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Licenza

MIT. Consulta [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
