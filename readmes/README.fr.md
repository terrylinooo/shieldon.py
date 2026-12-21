<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="État du build"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Dernière version"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Version de Python"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <strong>Français</strong> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Un pare-feu d'application web pour Python, doté d'un middleware ASGI et WSGI
pour tout framework : le portage du Core de
[Shieldon](https://github.com/terrylinooo/shieldon) 3.x.

Shieldon examine chaque requête avant votre application. Il refuse les
adresses et les robots d'indexation indésirables, vérifie les moteurs de
recherche par DNS, mesure la vitesse et les anomalies de navigation de chaque
client, et présente un CAPTCHA à ceux qui se comportent comme des scripts. Un
visiteur qui le résout poursuit sa navigation ; un script qui continue à
marteler le serveur peut être banni définitivement, et les bannissements
permanents peuvent être poussés vers Cloudflare, AWS WAF, Google Cloud Armor
ou Azure WAF, afin que le client soit rejeté avant même d'atteindre votre
serveur.

Il ne requiert que la bibliothèque standard (SQLite via `sqlite3`, HTTP via
`urllib`, le CAPTCHA image via un petit encodeur PNG intégré), il est typé
(`py.typed`, vérifié avec `mypy --strict`) et testé à 100 % de couverture des
lignes sur Python 3.12, 3.13 et 3.14. Il reprend les règles de détection, les
valeurs par défaut, les tables enregistrées et les formats de données du
paquet PHP, si bien qu'une application Python et une application PHP peuvent
partager une même base de données.

## Comment il protège

![Couches de Shieldon : les requêtes traversent d'abord le pare-feu en périphérie (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), qui rejette les clients bannis, puis un pare-feu serveur optionnel piloté par fail2ban, et enfin le middleware ASGI ou WSGI de votre application Python, dont le pipeline autorise, refuse, soumet à un défi CAPTCHA ou met en file d'attente chaque requête. Les bannissements qui expirent restent dans l'application ; les bannissements permanents et manuels sont poussés vers la périphérie.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Chaque requête traverse un pipeline d'étapes au sein de votre application. Les
règles décident en fonction de l'apparence de la requête, les filtres selon le
comportement du client. La première étape qui rend un verdict tranche :

| Verdict | Ce que reçoit le visiteur |
|---|---|
| allow | Votre application. |
| deny | Une page 403. |
| challenge | Une page 403 avec un CAPTCHA. Le résoudre lève le bannissement temporaire et renvoie le visiteur vers la page demandée. |
| queue | Une page 503 indiquant que le site est surchargé. |

Un client suspect reçoit un CAPTCHA et un bannissement temporaire ; s'il
insiste, il peut être banni définitivement, et les bannissements permanents
peuvent être poussés vers votre pare-feu en périphérie. Sur un serveur unique
sans couche périphérique en frontal,
[fail2ban](https://terrylinooo.github.io/shieldon.py/fr/guide/fail2ban.html) peut les bloquer directement au niveau
du pare-feu du serveur. Consultez
[Fonctionnement](https://terrylinooo.github.io/shieldon.py/fr/guide/how-it-works.html).

## Fonctionnalités

- **[Règles](https://terrylinooo.github.io/shieldon.py/fr/guide/how-it-works.html#rules)** : listes d'autorisation et
  de refus d'adresses IP, bannissements enregistrés, agents utilisateurs,
  en-têtes et DNS inverse.
- **[Robots d'indexation de confiance](https://terrylinooo.github.io/shieldon.py/fr/guide/how-it-works.html#rules)** :
  Google, Bing et d'autres, vérifiés par DNS ; les usurpateurs sont refusés.
- **[Filtres comportementaux](https://terrylinooo.github.io/shieldon.py/fr/guide/how-it-works.html#filters)** :
  fréquence des requêtes, un
  [cookie JavaScript](https://terrylinooo.github.io/shieldon.py/fr/guide/javascript-cookie.html), le référent, les
  sessions par client et les visiteurs en ligne.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/fr/guide/captcha.html)** : image, preuve de travail ou
  puzzle à glissière sans service tiers, ou reCAPTCHA et Turnstile.
- **[Pot de miel (Honeypot)](https://terrylinooo.github.io/shieldon.py/fr/guide/honeypot.html)** : des URL leurres
  dissimulées dans votre JavaScript bannissent les scanners qui les sollicitent.
- **[Sondes de scanners](https://terrylinooo.github.io/shieldon.py/fr/guide/scanner-probes.html)** : `/.env`,
  `/wp-login.php` et les autres chemins testés par les scanners sont refusés,
  et tout scanner qui insiste est banni.
- **[Composants de règles](https://terrylinooo.github.io/shieldon.py/fr/guide/rule-components.html)** : réordonnez
  et activez/désactivez les étapes à l'exécution, sous le contrôle d'un juge
  d'ordre, et construisez des règles à partir de données.
- **[Pare-feux en périphérie](https://terrylinooo.github.io/shieldon.py/fr/guide/edge-firewalls.html)** :
  bannissements permanents poussés vers Cloudflare, AWS WAF, Google Cloud Armor
  ou Azure WAF, sans SDK cloud.
- **[Alertes](https://terrylinooo.github.io/shieldon.py/fr/guide/alerts.html)** : Slack, Discord et Telegram, avec
  protection contre la saturation.
- **[Paramètres et actions à l'exécution](https://terrylinooo.github.io/shieldon.py/fr/guide/actions.html)** :
  bannir, débannir, autoriser, purger et modifier les limites sans
  redéploiement.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/fr/guide/middleware.html)** : un middleware ASGI et un
  middleware WSGI, avec des recettes pour Django, Flask, FastAPI, Starlette,
  Litestar, Quart, Falcon, Pyramid, Bottle, Sanic et aiohttp.
- **[Plusieurs serveurs](https://terrylinooo.github.io/shieldon.py/fr/guide/several-servers.html)** : SQLite,
  MySQL, MariaDB ou PostgreSQL via le pilote DB-API que vous installez,
  partagés par tous les serveurs et tous les workers.

## Installation

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 ou supérieur, sans aucune dépendance à l'exécution. Consultez
[Installation](https://terrylinooo.github.io/shieldon.py/fr/guide/installation.html).

## Démarrage rapide

Enveloppez votre application dans le middleware. Pour une application ASGI
(FastAPI, Starlette, Litestar, Quart, le gestionnaire ASGI de Django, ...) :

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

Pour une application WSGI (Flask, le gestionnaire WSGI de Django, Pyramid,
Bottle, Falcon, ...), enveloppez-la plutôt dans `WsgiMiddleware` à la place de
la dernière ligne ci-dessus :

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Derrière un CDN ou un répartiteur de charge, informez d'abord Shieldon, sans
quoi chaque visiteur apparaîtra avec l'adresse du proxy et le proxy lui-même
finira banni :

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Planifiez le nettoyage (règles expirées, anciens journaux, compteurs expirés)
sur un seul serveur, par exemple une fois par jour depuis cron :

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

Le guide d'[Installation](https://terrylinooo.github.io/shieldon.py/fr/guide/installation.html) détaille toute la mise
en place, et [Middleware et frameworks](https://terrylinooo.github.io/shieldon.py/fr/guide/middleware.html) propose
une recette pour chaque framework.

## Documentation

La documentation complète est disponible sur
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/fr/).

- **Démarrage :** [Installation](https://terrylinooo.github.io/shieldon.py/fr/guide/installation.html),
  [Fonctionnement](https://terrylinooo.github.io/shieldon.py/fr/guide/how-it-works.html),
  [Configuration](https://terrylinooo.github.io/shieldon.py/fr/guide/configuration.html),
  [Middleware et frameworks](https://terrylinooo.github.io/shieldon.py/fr/guide/middleware.html).
- **Protection :** [Composants de règles](https://terrylinooo.github.io/shieldon.py/fr/guide/rule-components.html),
  [Pot de miel](https://terrylinooo.github.io/shieldon.py/fr/guide/honeypot.html),
  [Sondes de scanners](https://terrylinooo.github.io/shieldon.py/fr/guide/scanner-probes.html),
  [Bannir les requêtes destinées à d'autres sites](https://terrylinooo.github.io/shieldon.py/fr/guide/cross-site-bans.html),
  [Le cookie JavaScript](https://terrylinooo.github.io/shieldon.py/fr/guide/javascript-cookie.html),
  [Pilotes CAPTCHA](https://terrylinooo.github.io/shieldon.py/fr/guide/captcha.html).
- **Opérations :** [Bannissements, autorisations et nettoyage](https://terrylinooo.github.io/shieldon.py/fr/guide/actions.html),
  [Stockage](https://terrylinooo.github.io/shieldon.py/fr/guide/storage.html),
  [Alertes](https://terrylinooo.github.io/shieldon.py/fr/guide/alerts.html),
  [Pare-feux en périphérie](https://terrylinooo.github.io/shieldon.py/fr/guide/edge-firewalls.html),
  [Blocage sur le serveur avec fail2ban](https://terrylinooo.github.io/shieldon.py/fr/guide/fail2ban.html),
  [Fonctionnement sur plusieurs serveurs](https://terrylinooo.github.io/shieldon.py/fr/guide/several-servers.html),
  [Limitations connues](https://terrylinooo.github.io/shieldon.py/fr/guide/known-limitations.html).
- **Extension :** [Extension](https://terrylinooo.github.io/shieldon.py/fr/guide/extending.html).
- **Contributeurs :** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) explique comment
  ce portage suit le code source PHP et détaille chaque différence délibérée ;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) répertorie les modifications par
  version.

## Développement

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
```

## Également disponible pour

- **PHP** : [Shieldon](https://github.com/terrylinooo/shieldon), avec une intégration Laravel de premier plan ([documentation](https://terrylinooo.github.io/shieldon/)).
- **JavaScript** : [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go** : [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Auteur

Créé par **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Français)](https://terryl.in/fr/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Licence

MIT. Consultez [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
