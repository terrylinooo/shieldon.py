<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Stato della build"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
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

Questa pipeline è fissata nel codice. Perché il pannello di amministrazione
possa riordinare le fasi, attivarle o disattivarle e aggiungere componenti in
fase di esecuzione, costruisci invece il firewall a partire da una
configurazione (vedi "Scegliere lo storage" più sotto).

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

## Scegliere lo storage

Invece di creare ogni store nel codice, puoi scegliere in una configurazione
dove viene conservato tutto, come fa il `config/shieldon.php` del pacchetto
PHP, e lasciare che `shieldon.config.build()` crei a partire da essa gli
store, i pezzi del firewall e le opzioni del pannello di amministrazione.
Creare ogni store da te (come nell'avvio rapido) continua a funzionare, per
tutto ciò che la configurazione non copre.

| Chiave | Valori | Che cos'è |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Dove si trovano le regole, i log, le impostazioni, lo stato dell'edge e gli account del pannello, la sua policy di autenticazione a due fattori, i suoi limiti di frequenza e (per impostazione predefinita) le sue sessioni. `memory` tiene tutto nel processo: solo per test e demo, nulla sopravvive a un riavvio. Senza driver: `sqlite` se `path` è impostato, altrimenti `memory`. |
| `database.path` | un file | Il file SQLite, aperto con il modulo `sqlite3` della libreria standard; se manca viene creato, leggibile solo dal proprietario. |
| `database.connection` | la tua connessione | Una connessione DB-API 2.0, o una funzione senza argomenti che ne apre una; obbligatoria per `mysql` e `pgsql`. `build()` chiama la funzione una sola volta e conserva quell'unica connessione per tutta la vita del `Setup`: non si riconnette mai (dopo un `wait_timeout` di MySQL, per esempio), quindi riconnessione e pooling spettano alla tua app. La connessione resta tua: Shieldon non la chiude mai, e quella aperta da una funzione è `setup.database.connection`. |
| `database.prefix` | `shieldon_` | Il prefisso delle tabelle. |
| `counters.driver` | `database`, `cache`, `memory` | Dove si trovano i contatori dei filtri e dei CAPTCHA; `database` per impostazione predefinita (`memory` con il database `memory`). `database` significa ovunque `database.driver` conservi i dati, quindi nel processo con `memory`. |
| `counters.cache` | la tua cache | Una `Cache` (`shieldon.contracts.cache`) per il driver `cache`, come un adapter Redis. |
| `panel.sessions.driver`, `panel.sessions.cache` | come `counters` | Dove si trovano le sessioni del pannello di amministrazione. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | Le opzioni del pannello (`PanelOptions`, vedi [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Senza una chiave segreta il pannello non viene servito, e il comando `shieldon` funziona comunque. |

`ShieldonConfig.from_mapping()`, `from_json()`, `from_file()` e
`from_env()` la leggono, e le variabili d'ambiente `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY` e `SHIELDON_PANEL_SESSION_MINUTES` completano ciò
che tralascia: una chiave impostata dalla configurazione prevale
sull'ambiente, e l'ambiente sui valori predefiniti. L'ambiente però non
descrive mai metà di un altro database: quando la configurazione fornisce
`database.path`, `SHIELDON_DB_DRIVER` non viene usata, e quando fornisce
`database.connection` o un driver diverso da `sqlite`, non viene usata
`SHIELDON_DB_PATH`. `from_mapping()` e `from_file()` leggono per impostazione
predefinita l'ambiente del processo; il codice che costruisce l'intera
configurazione (i test, tra gli altri) passa `env={}` così che nessuna
variabile `SHIELDON_*` vagante si infili. Un errore è un `ConfigError` che
nomina la chiave, e la variabile da cui proviene un valore, come
`database.connection is required for driver mysql ... (database.driver from
SHIELDON_DB_DRIVER)`. Niente è globale: `build()` restituisce un `Setup` che
contiene tutto, da montare nella tua app.

Il driver giusto dipende da quanti processi e server condividono il firewall:

| Dove | Database | Contatori | Sessioni del pannello |
| --- | --- | --- | --- |
| Un solo processo (test, demo) | `memory` | `memory` | `memory` |
| Più processi su un server (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Più server | `mysql`, `pgsql` | `database`, o `cache` su un Redis condiviso | `database`, o `cache` su un Redis condiviso |

`memory` è per processo: con `gunicorn -w 4` ogni worker ha i propri ban,
contatori e sessioni del pannello, e un visitatore bannato da uno viene fatto
entrare dal successivo. `sqlite` è un file su un solo host: i suoi processi
lo condividono, gli altri server no. I contatori `database` sono atomici
(un'istruzione SQL per conteggio). I contatori `cache` leggono e scrivono in
due passaggi, come quelli del pacchetto PHP, quindi due richieste nello
stesso istante possono perdere un conteggio: un filtro allora scatta un po'
più tardi. Sceglili per il carico che tolgono al database, non per la loro
esattezza.

Un file SQLite:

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

`shieldon.guard()` è il `Guard` del middleware su `shieldon.firewall()`, con
ciò che la pagina Impostazioni del pannello salva, letto a ogni richiesta:
per quanto tempo un visitatore sottoposto a verifica resta bannato
(`bans.temporary_seconds`), il CAPTCHA (`captcha.driver`, tra quelli che
passi a `build(captchas={"image": ImageCaptcha(...), "pow": ...})`) e se la
pagina di blocco mostra il motivo e un link di contatto (`pages.*`). Dietro
Cloudflare, CloudFront, il load balancer di Google o Azure Front Door, passa
`build(trusted_edge=TrustedEdge.CLOUDFLARE)`: `shieldon.visitors()` legge
allora l'indirizzo del client dall'header dell'edge, fidandosi degli
intervalli dell'edge così come li conserva la pagina Firewall edge del
pannello (nel database, così una modifica si applica a ogni server entro un
minuto). Pianifica i job che leggono il resto:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(oppure `shieldon.prune()` e `shieldon.sync_edge()` da un tuo job). Un ban
permanente emesso dal firewall avvia anche una sincronizzazione dell'edge in
background quando `edge.sync_on_change` è attivo, e
`shieldon.ban_alerts(channels)` invia avvisi per gli eventi indicati da
`notifications.events` (registra i suoi `listeners()` sull'`EventDispatcher`
che passi a `build(events=...)`).

`shieldon.firewall()` esegue le fasi predefinite del pacchetto PHP (la regola
IP, le regole salvate, i crawler attendibili, l'honeypot, le sonde degli
scanner, le regole su user agent e header, il filtro di frequenza), ciascuna
costruita dalle impostazioni in vigore, nell'ordine e con l'attivazione che
la pagina Componenti delle regole del pannello salva, compresi i componenti
creati lì. Una modifica salvata nel pannello è in vigore dalla richiesta
successiva, in ogni processo e server che condivide il database, senza
riavvio: il firewall legge le impostazioni salvate a ogni richiesta (una
query, senza cache; una in più, solo per quelle righe, finché un componente è
attivo) e ricostruisce le sue fasi solo quando sono cambiate.

Scegli le fasi, nel loro ordine predefinito, con `stages`: l'id di una delle
fasi di Shieldon, che Shieldon costruisce dalle impostazioni (`"ip"`,
`"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`, `"user_agent"`,
`"header"`, `"rdns"`, `"frequency"`, `"cookie"`, `"referer"`,
`"multi_session"`, `"session_limit"`), una tua classe di fase, oppure una
fase già costruita. Le fasi di Shieldon che lasci fuori restano elencate nel
pannello, disattivate. `factories` costruisce una fase in base al suo id, solo
quando è attiva, a partire da uno `StageContext` (le impostazioni in vigore,
il layout, gli store), e può sostituire il modo in cui viene costruita una
delle fasi di Shieldon:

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

Una `InspectionPipeline` costruita a mano funziona ancora
(`shieldon.firewall(pipeline)`, oppure `Firewall(pipeline)` come nell'avvio
rapido), per usi avanzati: esegue le sue fasi così come le riceve, quindi
l'ordine e le attivazioni salvati nel pannello non si applicano. Il pannello
può accorgersene in un solo caso: quando l'ultima chiamata a
`shieldon.firewall(pipeline)` è avvenuta nel processo che serve il pannello,
la sua pagina Sistema mostra un avviso (una chiamata successiva a
`shieldon.firewall()` lo rimuove). Un `Firewall(...)` che costruisci da te, o
una chiamata a `shieldon.firewall(pipeline)` in un altro processo o worker,
non è visibile: la pagina Sistema dice allora solo che le fasi salvate si
costruiscono e che `shieldon.firewall()` le esegue, senza mostrare avvisi.
`shieldon.resolve_challenge()` azzera i conteggi della pipeline eseguita
dall'ultima chiamata a `shieldon.firewall()`; passagli la tua
(`resolve_challenge(pipeline)`) quando costruisci il `Firewall` da te.

Lo stesso da un file JSON, o solo dall'ambiente:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (o PostgreSQL con `"pgsql"`) sulla connessione della tua app; il driver
lo scegli tu (PyMySQL, mysqlclient, MySQL Connector, psycopg, psycopg2...),
dato che Shieldon non ha dipendenze. Il JSON non può contenere una
connessione, quindi passala come oggetto:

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

I contatori e le sessioni del pannello in Redis, il resto nel database: una
`Cache` è fatta di quattro metodi, quindi un adapter sopra redis-py richiede
poche righe:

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

Il comando `shieldon` legge la stessa configurazione (`--config FILE`, o le
variabili d'ambiente): `shieldon migrate --config /etc/myapp/shieldon.json`
crea le tabelle, `shieldon admin create ada --config
/etc/myapp/shieldon.json` il primo Owner. Non può aprire la tua connessione
MySQL o PostgreSQL, quindi in quei casi eseguilo da un tuo script, con la
configurazione che costruisce la tua app:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Pannello di amministrazione (anteprima)

Il pannello di amministrazione di Shieldon (il frontend React del pacchetto
PHP, compilato e incluso nel wheel, quindi Node non serve) gira come
un'applicazione ASGI o WSGI a sé sotto `/shieldon`. Questa anteprima gestisce
l'accesso (una password, poi un codice TOTP o un codice di recupero quando
l'autenticazione a due fattori è attiva), conserva la sessione lato server
dietro un cookie opaco con un token CSRF, richiede di nuovo la password prima
delle modifiche sensibili (modalità sudo), limita i tentativi di indovinare
password e codici, e serve la pagina Account: la password, l'autenticazione a
due fattori e i codici di recupero. Serve anche le altre pagine: la
dashboard, le regole, il log del firewall, il log di audit (conservato nella
sua tabella `panel_audit`), gli utenti, le impostazioni e la pagina Sistema
con i suoi controlli di stato, oltre alle pagine Firewall edge (il test e la
blocklist di ogni provider, gli intervalli delle reti edge) e alla pagina
Componenti delle regole (la pipeline, i rilievi sul suo ordine, un tester
delle richieste e il tester delle sonde). Il firewall costruito da
`shieldon.firewall()` esegue le fasi così come le salva la pagina Componenti
delle regole, quindi ciò che mostrano la dashboard e quella pagina è ciò che
il firewall esegue; un pannello senza pipeline (`PanelOptions(pipeline=...)`,
che `build()` imposta) non può saperlo, e la sua pagina Sistema lo segnala.
Ogni modifica fatta dalle pagine (le regole, le impostazioni, il logo, gli
utenti e la policy a due fattori, la blocklist, gli intervalli e la
sincronizzazione dell'edge, la pipeline e i componenti) passa per le stesse
azioni del Core sugli store del firewall, quindi è in vigore dalla richiesta
successiva, in ogni processo che condivide lo store. L'API REST e il server
MCP non fanno ancora parte di questo port. Le sue pagine parlano di questo
pacchetto (le sue impostazioni, `ShieldonConfig`, le sue classi e i suoi
comandi), non del pacchetto PHP da cui è stato copiato. Vedi
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) per
le fasi.

Crea il primo Owner da riga di comando (il pannello non ha una pagina di
registrazione), nel file SQLite che conserva gli account:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Poi monta il pannello accanto alla tua app; `shieldon.asgi_panel()`, a
partire dalla configurazione (vedi "Scegliere lo storage" più sopra), gli
fornisce anche le regole, il log e le impostazioni del firewall da mostrare,
e conserva il log di audit nel database:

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

`WsgiPanel` è l'equivalente per WSGI. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
elenca tutte le opzioni, come il frontend viene copiato dal repository PHP e
compilato, e cosa cambia.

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
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## Disponibile anche per

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon), con integrazione di prima classe per Laravel ([documentazione](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Autore

Creato da **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Italiano)](https://terryl.in/it/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Licenza

MIT. Consulta [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
