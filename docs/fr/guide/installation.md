# Installation

[Toute la documentation](README.md)

Ce guide installe Shieldon dans une application web Python : le paquet, ses
tables, le pare-feu, le middleware, l'adresse du client derrière un proxy et
le nettoyage planifié. Il se termine par ce qu'il faut faire après une mise à
jour de Shieldon. Pour le middleware de votre framework, consultez
[Middleware et frameworks](middleware.md).

## Prérequis {#requirements}

- Python 3.12 ou supérieur. Shieldon n'a **aucune dépendance d'exécution** :
  uniquement la bibliothèque standard (SQLite via `sqlite3`, HTTP via
  `urllib`, le CAPTCHA image et le puzzle à glissière via un petit encodeur
  PNG intégré).
- Une base de données pour les règles stockées, les journaux et les
  paramètres : SQLite, fourni avec la bibliothèque standard, ou MySQL,
  MariaDB et PostgreSQL via le pilote DB-API 2.0 que vous installez
  (PyMySQL, mysqlclient, MySQL Connector, MariaDB Connector, psycopg,
  psycopg2 ou pg8000). Consultez [Stockage](storage.md).
- Un stockage de compteurs partagé par tous les workers : la base de données
  (`SqlCounterStore`), ou un cache de votre choix tel que Redis
  (`CacheCounterStore`).
- N'importe quel framework compatible WSGI (PEP 3333) ou ASGI 3, ou aucun.
- Google reCAPTCHA et Cloudflare Turnstile nécessitent leurs clés ; les trois
  CAPTCHA auto-hébergés n'ont besoin que d'un secret. Consultez
  [Pilotes CAPTCHA](captcha.md).

## Installer le paquet {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## Créer les tables {#create-the-tables}

`SqlSchema(db).create()` crée les tables et les index qui n'existent pas
encore. Chaque instruction est idempotente : vous pouvez donc l'exécuter à
chaque déploiement sans risque, et la relancer après une mise à niveau
ajoute ce qu'apporte la nouvelle version :

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

Les tables se nomment `shieldon_rules`, `shieldon_logs`, etc. ; le second
argument de `Database` modifie le préfixe. Ce sont les tables du paquet PHP,
si bien qu'une application Python et une application PHP peuvent partager
une même base de données.

> **Créez les tables avant de placer le middleware devant votre
> application.** Les règles stockées sont lues à chaque requête. Tant que
> les tables n'existent pas, et chaque fois que la base de données est
> indisponible, les requêtes qui traversent le middleware échouent avec une
> erreur au lieu de passer sans contrôle : le pare-feu échoue en mode fermé.

## Construire le pare-feu {#build-the-firewall}

Construisez les stockages, les étapes et le `Firewall` une seule fois, au
démarrage du processus, dans un module qui vous appartient
(`myapp/firewall.py` ci-dessous) :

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

Les étapes s'exécutent dans l'ordre où vous les listez, et la première qui
rend un verdict tranche ; [Comment ça fonctionne](how-it-works.md#the-inspection-pipeline)
donne l'ordre complet et [Configuration](configuration.md#the-stages) les
options de chaque étape. Contrairement au paquet PHP, rien n'est activé par
défaut : un `FrequencyFilter` sans limites ne compte rien, donnez-lui donc
les limites que vous souhaitez (5, 60, 1 000 et 5 000 sont les valeurs par
défaut du paquet PHP).

`secrets.token_urlsafe(32)` génère un secret CAPTCHA. Conservez-le dans
votre configuration ou dans l'environnement, identique sur tous les
serveurs.

## Envelopper votre application {#wrap-your-application}

Placez le middleware devant votre application, en position la plus
externe, afin qu'il s'exécute avant tout ce qui effectue un vrai travail
(sessions, authentification, base de données) :

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[Middleware et frameworks](middleware.md) fournit la recette pour chaque
framework, ainsi que ce que le middleware répond à un visiteur bloqué ou
soumis à un défi.

## Derrière un CDN ou un répartiteur de charge {#behind-a-cdn-or-a-load-balancer}

Derrière un CDN ou un répartiteur de charge, la connexion provient du proxy,
et non du visiteur. Tant que Shieldon n'en est pas informé, chaque visiteur
porte l'adresse du proxy : tous partagent un même jeu de compteurs, quelques
minutes chargées suffisent à soumettre tout le monde à un défi, et un
bannissement frappe le proxy, et avec lui chaque visiteur. Configurez ceci
avant de placer le middleware devant votre application, avec la
`VisitorFactory` que vous lui transmettez :

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **Derrière une périphérie**, `VisitorFactory.for_edge()` lit l'adresse du
  client dans l'en-tête de la périphérie, et uniquement lorsque la connexion
  provient des plages publiées par celle-ci. Si un répartiteur de charge qui
  vous appartient se trouve entre la périphérie et votre application,
  listez-le également (`proxies=[...]`). Consultez
  [L'adresse IP réelle du client derrière une périphérie](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **Derrière un répartiteur de charge ou un proxy inverse qui vous
  appartient**, listez ses adresses dans `trusted_proxies` ; Shieldon
  parcourt `X-Forwarded-For` depuis la droite en les ignorant.
- **Derrière nginx sur un socket Unix** (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`), le serveur ne voit aucune adresse client et chaque
  requête lève `ValueError`. Faites transmettre le client par nginx
  (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) et
  utilisez `VisitorFactory(trust_unix_socket=True)`, uniquement si rien
  d'autre que votre proxy ne peut atteindre le socket.

## Planifier le nettoyage {#schedule-the-clean-up}

Les règles expirées, les anciens journaux et les compteurs expirés sont
supprimés par une tâche planifiée, jamais pendant une requête. Exécutez-la
sur un seul serveur, par exemple une fois par jour depuis cron :

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

Consultez [Bannissements, autorisations et nettoyage](actions.md#the-clean-up).

## Après une mise à jour de Shieldon {#after-updating-shieldon}

Après `pip install --upgrade shieldon`, exécutez de nouveau
`SqlSchema(db).create()` (ou laissez votre déploiement le faire) pour créer
les nouvelles tables et les nouveaux index, puis redémarrez vos workers.
[CHANGELOG.md](../../../CHANGELOG.md) répertorie les modifications par version.

## Voir aussi {#see-also}

- [Comment ça fonctionne](how-it-works.md) : ce que le middleware fait de
  chaque requête.
- [Configuration](configuration.md) : les options de chaque étape.
- [Stockage](storage.md) : MySQL, MariaDB et PostgreSQL.
