# Stockage

[Toute la documentation](README.md)

Shieldon conserve deux types d'état : les enregistrements qui doivent durer
(règles, journaux, paramètres, état de la synchronisation en périphérie) dans une base de
données SQL, et les compteurs éphémères (compteurs des filtres, jetons CAPTCHA,
budgets de résolution) dans un stockage de compteurs partagé par tous les
workers. Cette page couvre les stockages SQL pour chaque base de données, les
stockages de compteurs, un cache de votre cru et les tables.

## Les stockages SQL {#the-sql-stores}

Chaque stockage SQL prend une `Database` : une connexion DB-API 2.0 assortie du
préfixe de table que partagent les stockages. Le dialecte et le style de
paramètres sont déduits du pilote :

| Base de données | Pilotes |
|---|---|
| SQLite 3.24+ | `sqlite3`, dans la bibliothèque standard. |
| MySQL 5.7+, MariaDB 10.3+ | PyMySQL, mysqlclient (`MySQLdb`), MySQL Connector, MariaDB Connector. |
| PostgreSQL 10+ | psycopg (3), psycopg2, pg8000. |

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository
from shieldon.storage.sql.sql_log_repository import SqlLogRepository
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()

rules = SqlRuleRepository(db, clock)
logs = SqlLogRepository(db)
settings_store = SqlSettingsRepository(db)
edge_state = SqlEdgeStateRepository(db)
counters = SqlCounterStore(db, clock)
```

Avec MySQL ou PostgreSQL, ouvrez la connexion avec votre pilote ; le reste est
identique :

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **Transactions.** La connexion ne doit pas être en mode autocommit :
  `Database` valide chaque instruction au moment où elle s'exécute, et en
  regroupe certaines dans une même transaction (`db.atomically()`). Laissez-lui
  la gestion des transactions de la connexion, et donnez aux stockages une
  connexion dédiée plutôt que celle de votre application.
- **Threads.** Chaque instruction détient un verrou, de sorte que les threads
  d'un même processus peuvent partager la connexion lorsque le pilote le permet
  (`sqlite3.connect(check_same_thread=False)`). Le middleware ASGI exécute le
  pare-feu dans des threads de travail, ce point compte donc dans ce cas ; avec
  un pilote dont les connexions doivent rester dans un seul thread, donnez à
  chaque thread la sienne.
- **MySQL.** `SqlCounterStore` lit sa nouvelle valeur via `LAST_INSERT_ID()` sur
  la même connexion : donnez au stockage de compteurs une connexion dédiée.
  L'upsert utilise `VALUES(column)`, déprécié depuis MySQL 8.0.20 mais toujours
  pris en charge, afin que MariaDB et MySQL 5.7 continuent de fonctionner.
- **Une base de données pour tous les serveurs.** Exécutez
  `SqlSchema(db).create()` une fois par déploiement ; consultez
  [Fonctionnement sur plusieurs serveurs](several-servers.md).

`SqlSchema(db).statements()` renvoie le SQL qu'il exécuterait, pour un outil de
migration de votre cru ; `drop()` supprime les tables.

## Les tables {#the-tables}

Les tables sont celles du paquet PHP, sous le préfixe que vous donnez à
`Database` (`shieldon_` par défaut), si bien qu'une application Python et une
application PHP peuvent partager une même base de données :

| Table | Ce qu'elle contient | Stockage |
|---|---|---|
| `shieldon_rules` | Bannissements, autorisations, bannissements temporaires et leurs tentatives d'escalade. | `SqlRuleRepository` |
| `shieldon_logs` | Les requêtes bloquées, si vous les journalisez (voir [Journaliser les requêtes bloquées](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Paramètres d'exécution. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Compteurs et pools de sessions. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | La dernière exécution de la synchronisation en périphérie et ce que contient chaque fournisseur. | `SqlEdgeStateRepository` |

Les dates sont des horodatages Unix, si bien qu'aucun fuseau horaire de la base
de données n'intervient. Les identifiants de session sont stockés sous forme de
hachages SHA-256, jamais en clair.

## Stockages de compteurs {#counter-stores}

Les filtres, les jetons CAPTCHA, la limite d'erreurs du puzzle à glissière, les
budgets de résolution des robots d'indexation de confiance, les compteurs des
sondes de scanners et la limitation des alertes résident tous dans un
`CounterStore`, que chaque worker et chaque serveur doivent partager, faute de
quoi chacun compte de son côté :

| Stockage | Quand |
|---|---|
| `SqlCounterStore(db, clock)` | La base de données : atomique, partagée par chaque processus qui l'utilise. Planifiez `counters.prune()` pour supprimer les lignes expirées. |
| `CacheCounterStore(cache, clock)` | Un cache de votre cru (Redis, Memcached) derrière le contrat `Cache`. Chaque mise à jour est une lecture suivie d'une écriture, de sorte que des requêtes concurrentes sur le même compteur peuvent perdre un incrément ; l'expiration propre au cache assure le nettoyage. |
| `InMemoryCounterStore(clock)` | Un seul processus, pour les tests et les scripts : chaque worker compte de son côté. |

## Un cache de votre cru {#a-cache-of-your-own}

`CacheCounterStore` et `CachedResolver` (le cache DNS dont `RdnsRule` a besoin)
acceptent n'importe quel objet doté de `get`, `set`, `delete` et `has`, la
partie de PSR-16 qu'utilise Shieldon. Les valeurs sont des chaînes, des entiers,
ainsi que des listes et des dictionnaires de ceux-ci. Avec Redis, par exemple :

```python
import json

import redis

from shieldon.dns.cached_resolver import CachedResolver
from shieldon.dns.system_resolver import SystemResolver
from shieldon.inspection.rules.rdns_rule import RdnsRule
from shieldon.storage.cache.cache_counter_store import CacheCounterStore


class RedisCache:
    """Shieldon's Cache contract over redis-py, values kept as JSON."""

    def __init__(self, client: redis.Redis) -> None:
        self._redis = client

    def get(self, key: str, default: object = None) -> object:
        value = self._redis.get(key)
        return default if value is None else json.loads(value)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        return bool(self._redis.set(key, json.dumps(value), ex=ttl if ttl and ttl > 0 else None))

    def delete(self, key: str) -> bool:
        self._redis.delete(key)
        return True

    def has(self, key: str) -> bool:
        return bool(self._redis.exists(key))


cache = RedisCache(redis.Redis(host="127.0.0.1", port=6379))
counters = CacheCounterStore(cache, clock)
rdns = RdnsRule(CachedResolver(SystemResolver(), cache), deny=["example-bad-host.net"])
```

Un cache réservé aux réponses DNS n'a pas besoin d'être partagé : un cache par
serveur ne fait qu'effectuer de nouveau la résolution.

## Voir aussi {#see-also}

- [Installation](installation.md#create-the-tables).
- [Fonctionnement sur plusieurs serveurs](several-servers.md) : ce qui doit être
  partagé.
- [Extension](extending.md#other-stores) : vos propres stockages.
