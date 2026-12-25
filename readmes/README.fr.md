<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="État du build"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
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

Ce pipeline est figé dans le code. Pour que le panneau d'administration puisse
réordonner les étapes, les activer ou les désactiver et ajouter des composants
à l'exécution, construisez plutôt le pare-feu à partir d'une configuration
(voir « Choisir le stockage » ci-dessous).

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

## Choisir le stockage

Au lieu de créer chaque stockage dans le code, vous pouvez indiquer dans une
configuration où tout est conservé, comme le fait le `config/shieldon.php` du
paquet PHP, et laisser `shieldon.config.build()` créer à partir d'elle les
stockages, les éléments du pare-feu et les options du panneau
d'administration. Créer chaque stockage vous-même (comme dans le démarrage
rapide) reste possible, pour tout ce que la configuration ne couvre pas.

| Clé | Valeurs | Rôle |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Là où se trouvent les règles, les journaux, les paramètres, l'état de la périphérie ainsi que les comptes du panneau, sa politique d'authentification à deux facteurs, ses limites de débit et (par défaut) ses sessions. `memory` garde tout dans le processus : réservé aux tests et aux démos, rien ne survit à un redémarrage. Sans pilote : `sqlite` si `path` est défini, `memory` sinon. |
| `database.path` | un fichier | Le fichier SQLite, ouvert avec le module `sqlite3` de la bibliothèque standard ; créé s'il n'existe pas, lisible par son seul propriétaire. |
| `database.connection` | votre connexion | Une connexion DB-API 2.0, ou une fonction sans argument qui en ouvre une ; obligatoire pour `mysql` et `pgsql`. `build()` appelle la fonction une seule fois et garde cette connexion pendant toute la durée de vie du `Setup` : il ne se reconnecte jamais (après un `wait_timeout` MySQL, par exemple), la reconnexion et le pooling relèvent donc de votre application. Elle vous appartient : Shieldon ne la ferme jamais, et celle qu'une fonction a ouverte est `setup.database.connection`. |
| `database.prefix` | `shieldon_` | Le préfixe des tables. |
| `counters.driver` | `database`, `cache`, `memory` | Là où se trouvent les compteurs des filtres et des CAPTCHA ; `database` par défaut (`memory` avec la base `memory`). `database` signifie là où `database.driver` conserve les données, donc dans le processus avec `memory`. |
| `counters.cache` | votre cache | Un `Cache` (`shieldon.contracts.cache`) pour le pilote `cache`, par exemple un adaptateur Redis. |
| `panel.sessions.driver`, `panel.sessions.cache` | comme `counters` | Là où se trouvent les sessions du panneau d'administration. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | Les options du panneau (`PanelOptions`, voir [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Sans clé secrète, le panneau n'est pas servi, et la commande `shieldon` fonctionne toujours. |

`ShieldonConfig.from_mapping()`, `from_json()`, `from_file()` et
`from_env()` la lisent, et les variables d'environnement `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY` et `SHIELDON_PANEL_SESSION_MINUTES` complètent ce
qu'elle omet : une clé définie par la configuration l'emporte sur
l'environnement, et l'environnement sur les valeurs par défaut.
L'environnement ne décrit toutefois jamais la moitié d'une autre base de
données : quand la configuration fournit `database.path`, `SHIELDON_DB_DRIVER`
n'est pas utilisée, et quand elle fournit `database.connection` ou un pilote
autre que `sqlite`, `SHIELDON_DB_PATH` ne l'est pas. `from_mapping()` et
`from_file()` lisent par défaut l'environnement du processus ; le code qui
construit toute sa configuration (les tests notamment) passe `env={}` pour
qu'aucune variable `SHIELDON_*` égarée ne s'y glisse. Une erreur se traduit
par une `ConfigError` qui nomme la clé, et la variable d'où provient une
valeur, par exemple `database.connection is required for driver mysql ...
(database.driver from SHIELDON_DB_DRIVER)`. Rien n'est global : `build()`
renvoie un `Setup` qui contient tout, que votre application monte.

Le pilote qui convient dépend du nombre de processus et de serveurs qui
partagent le pare-feu :

| Où | Base de données | Compteurs | Sessions du panneau |
| --- | --- | --- | --- |
| Un seul processus (tests, démos) | `memory` | `memory` | `memory` |
| Plusieurs processus sur un serveur (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Plusieurs serveurs | `mysql`, `pgsql` | `database`, ou `cache` sur un Redis partagé | `database`, ou `cache` sur un Redis partagé |

`memory` est propre à chaque processus : sous `gunicorn -w 4`, chaque worker a
ses propres bannissements, compteurs et sessions du panneau, et un visiteur
banni par l'un est laissé passer par le suivant. `sqlite` est un fichier sur
un seul hôte : ses processus le partagent, les autres serveurs n'y ont pas
accès. Les compteurs `database` sont atomiques (une instruction SQL par
comptage). Les compteurs `cache` lisent puis écrivent en deux temps, comme
ceux du paquet PHP, si bien que deux requêtes simultanées peuvent perdre un
comptage : un filtre se déclenche alors un peu plus tard. Choisissez-les pour
la charge qu'ils retirent à la base de données, pas pour leur exactitude.

Un fichier SQLite :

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

`shieldon.guard()` est le `Guard` du middleware sur `shieldon.firewall()`,
avec ce que la page Paramètres du panneau enregistre, relu à chaque requête :
la durée pendant laquelle un visiteur mis à l'épreuve reste banni
(`bans.temporary_seconds`), le CAPTCHA (`captcha.driver`, parmi ceux que vous
passez à `build(captchas={"image": ImageCaptcha(...), "pow": ...})`), et si la
page de blocage affiche le motif et un lien de contact (`pages.*`). Derrière
Cloudflare, CloudFront, le répartiteur de charge de Google ou Azure Front
Door, passez `build(trusted_edge=TrustedEdge.CLOUDFLARE)` : `shieldon.visitors()`
lit alors l'adresse du client dans l'en-tête de la périphérie, en faisant
confiance aux plages de la périphérie telles que la page Pare-feux en
périphérie du panneau les conserve (dans la base de données, de sorte qu'une
modification s'applique à tous les serveurs en moins d'une minute).
Planifiez les tâches qui lisent le reste :

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(ou `shieldon.prune()` et `shieldon.sync_edge()` depuis une tâche de votre
cru). Un bannissement permanent prononcé par le pare-feu déclenche aussi une
synchronisation de la périphérie en arrière-plan lorsque
`edge.sync_on_change` est activé, et `shieldon.ban_alerts(channels)` envoie
des alertes pour les événements que `notifications.events` nomme
(enregistrez ses `listeners()` auprès de l'`EventDispatcher` que vous passez à
`build(events=...)`).

`shieldon.firewall()` exécute les étapes par défaut du paquet PHP (la règle
IP, les règles enregistrées, les robots d'indexation de confiance, le pot de
miel, les sondes de scanners, les règles d'agent utilisateur et d'en-têtes, le
filtre de fréquence), chacune construite à partir des paramètres en vigueur,
dans l'ordre et avec les activations que la page Composants de règles du
panneau enregistre, y compris les composants qui y sont créés. Une
modification enregistrée dans le panneau est en vigueur dès la requête
suivante, dans chaque processus et sur chaque serveur qui partage la base de
données, sans redémarrage : le pare-feu lit les paramètres enregistrés à
chaque requête (une requête SQL, sans cache ; une de plus, pour ces seules
lignes, tant qu'un composant est activé) et ne reconstruit ses étapes que
lorsqu'elles ont changé.

Choisissez les étapes, dans leur ordre par défaut, avec `stages` :
l'identifiant de l'une des étapes de Shieldon, que Shieldon construit à partir
des paramètres (`"ip"`, `"rule_list"`, `"trusted_bots"`, `"honeypot"`,
`"probes"`, `"user_agent"`, `"header"`, `"rdns"`, `"frequency"`, `"cookie"`,
`"referer"`, `"multi_session"`, `"session_limit"`), une classe d'étape à vous,
ou une étape déjà construite. Les étapes de Shieldon que vous laissez de côté
restent listées dans le panneau, désactivées. `factories` construit une étape
d'après son identifiant, uniquement lorsqu'elle est activée, à partir d'un
`StageContext` (les paramètres en vigueur, la disposition, les stockages), et
peut remplacer la façon dont l'une des étapes de Shieldon est construite :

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

Un `InspectionPipeline` construit à la main fonctionne toujours
(`shieldon.firewall(pipeline)`, ou `Firewall(pipeline)` comme dans le
démarrage rapide), pour un usage avancé : il exécute ses étapes telles
qu'elles sont fournies, donc l'ordre et les activations enregistrés dans le
panneau ne s'y appliquent pas. Le panneau ne peut le détecter que dans un
cas : lorsque le dernier appel à `shieldon.firewall(pipeline)` a eu lieu dans
le processus qui sert le panneau, sa page Système affiche un avertissement
(un appel ultérieur à `shieldon.firewall()` l'efface). Un `Firewall(...)` que
vous construisez vous-même, ou un appel à `shieldon.firewall(pipeline)` dans
un autre processus ou un autre worker, reste invisible : la page Système dit
alors seulement que les étapes enregistrées se construisent et que
`shieldon.firewall()` les exécute, sans afficher d'avertissement.
`shieldon.resolve_challenge()` remet à zéro les compteurs du pipeline
qu'exécute le dernier appel à `shieldon.firewall()` ; passez-lui le vôtre
(`resolve_challenge(pipeline)`) lorsque vous construisez le `Firewall`
vous-même.

La même chose depuis un fichier JSON, ou depuis l'environnement seul :

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (ou PostgreSQL avec `"pgsql"`) sur la connexion de votre application ;
le pilote est le vôtre (PyMySQL, mysqlclient, MySQL Connector, psycopg,
psycopg2...), puisque Shieldon n'a aucune dépendance. Le JSON ne peut pas
contenir une connexion, passez-la donc comme objet :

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

Les compteurs et les sessions du panneau dans Redis, le reste dans la base de
données : un `Cache` se résume à quatre méthodes, si bien qu'un adaptateur
au-dessus de redis-py tient en quelques lignes :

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

La commande `shieldon` lit la même configuration (`--config FILE`, ou les
variables d'environnement) : `shieldon migrate --config
/etc/myapp/shieldon.json` crée les tables, `shieldon admin create ada
--config /etc/myapp/shieldon.json` le premier Owner. Elle ne peut pas ouvrir
votre connexion MySQL ou PostgreSQL ; dans ces cas, lancez-la depuis un
script à vous, avec la configuration que construit votre application :

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Panneau d'administration (aperçu)

Le panneau d'administration de Shieldon (le frontend React du paquet PHP,
construit et embarqué dans le wheel, donc sans besoin de Node) s'exécute comme
une application ASGI ou WSGI à part entière sous `/shieldon`. Cet aperçu gère
la connexion (un mot de passe, puis un code TOTP ou un code de récupération
lorsque l'authentification à deux facteurs est activée), conserve la session
côté serveur derrière un cookie opaque avec un jeton CSRF, redemande le mot de
passe avant les modifications sensibles (mode sudo), freine les tentatives de
deviner les mots de passe et les codes, et sert la page Compte : le mot de
passe, l'authentification à deux facteurs et les codes de récupération. Il
sert aussi les autres pages : le tableau de bord, les règles, le journal du
pare-feu, le journal d'audit (conservé dans sa propre table `panel_audit`),
les utilisateurs, les paramètres et la page Système avec ses vérifications
d'état, ainsi que les pages Pare-feux en périphérie (le test et la liste de
blocage de chaque fournisseur, les plages des réseaux de périphérie) et la
page Composants de règles (le pipeline, les constats sur son ordre, un testeur
de requêtes et le testeur de sondes). Le pare-feu que construit
`shieldon.firewall()` exécute les étapes telles que la page Composants de
règles les enregistre, si bien que ce que montrent le tableau de bord et cette
page correspond à ce qu'exécute le pare-feu ; un panneau sans pipeline
(`PanelOptions(pipeline=...)`, que `build()` renseigne) ne peut pas le savoir,
et sa page Système le signale. Chaque modification faite depuis les pages (les
règles, les paramètres, le logo, les utilisateurs et la politique
d'authentification à deux facteurs, la liste de blocage, les plages et la
synchronisation de la périphérie, le pipeline et les composants) passe par les
mêmes actions du Core sur les stockages du pare-feu ; elle est donc en vigueur
dès la requête suivante, dans chaque processus qui partage le stockage.
L'API REST et le serveur MCP ne font pas encore partie de ce portage. Ses
pages parlent de ce paquet (ses paramètres, `ShieldonConfig`, ses classes et
ses commandes), et non du paquet PHP dont il est copié. Consultez
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) pour
les étapes.

Créez le premier Owner en ligne de commande (le panneau n'a pas de page
d'inscription), dans le fichier SQLite qui conserve les comptes :

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Montez ensuite le panneau à côté de votre application ;
`shieldon.asgi_panel()`, construit à partir de la configuration (voir
« Choisir le stockage » ci-dessus), lui fournit aussi les règles, le journal
et les paramètres du pare-feu à afficher, et conserve le journal d'audit dans
la base de données :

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

`WsgiPanel` est l'équivalent pour WSGI. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
liste toutes les options, explique comment le frontend est copié depuis le
dépôt PHP puis construit, et ce qui diffère.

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
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## Également disponible pour

- **PHP** : [Shieldon](https://github.com/terrylinooo/shieldon), avec une intégration Laravel de premier plan ([documentation](https://terrylinooo.github.io/shieldon/)).
- **JavaScript** : [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go** : [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Auteur

Créé par **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Français)](https://terryl.in/fr/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Licence

MIT. Consultez [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
