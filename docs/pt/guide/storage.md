# Armazenamento

[Toda a documentação](README.md)

O Shieldon mantém dois tipos de estado: registros que precisam durar (regras,
logs, configurações, o estado da sincronização com a borda) em um banco de
dados SQL, e contadores que vêm e vão (as contagens dos filtros, tokens de
CAPTCHA, cotas de consulta) em um armazenamento de contadores compartilhado por
todos os workers. Esta página aborda os armazenamentos SQL em cada banco de
dados, os armazenamentos de contadores, um cache próprio e as tabelas.

## Os armazenamentos SQL {#the-sql-stores}

Todo armazenamento SQL recebe um `Database`: uma conexão DB-API 2.0 com o
prefixo de tabela que os armazenamentos compartilham. O dialeto e o estilo de
placeholder são lidos do driver:

| Banco de dados | Drivers |
|---|---|
| SQLite 3.24+ | `sqlite3`, da biblioteca padrão. |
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

No MySQL ou no PostgreSQL, abra a conexão com o seu driver; o resto é igual:

```python
import psycopg
import pymysql

db = Database(pymysql.connect(host="127.0.0.1", user="myapp", password="secret", database="myapp"))
db = Database(psycopg.connect("postgresql://myapp:secret@127.0.0.1/myapp"))
SqlSchema(db).create()
```

- **Transações.** A conexão não pode estar em modo autocommit: o `Database`
  faz commit de cada instrução à medida que ela é executada e agrupa algumas
  em uma única transação (`db.atomically()`). Deixe as transações da conexão a
  cargo dele e dê aos armazenamentos uma conexão própria, em vez da conexão da
  sua aplicação.
- **Threads.** Toda instrução mantém um lock, então as threads de um mesmo
  processo podem compartilhar a conexão quando o driver permite
  (`sqlite3.connect(check_same_thread=False)`). O middleware ASGI executa o
  firewall em threads de worker, então isso importa nesse caso; com um driver
  cujas conexões precisam ficar em uma única thread, dê a cada thread a sua
  própria conexão.
- **MySQL.** O `SqlCounterStore` lê seu novo valor por meio de
  `LAST_INSERT_ID()` na mesma conexão: dê ao armazenamento de contadores uma
  conexão própria. O upsert usa `VALUES(column)`, obsoleto desde o MySQL
  8.0.20, mas ainda suportado, para que o MariaDB e o MySQL 5.7 continuem
  funcionando.
- **Um único banco de dados para todos os servidores.** Execute
  `SqlSchema(db).create()` uma vez por deploy; veja
  [Execução em vários servidores](several-servers.md).

`SqlSchema(db).statements()` retorna o SQL que seria executado, para uma
ferramenta de migração sua; `drop()` remove as tabelas.

## As tabelas {#the-tables}

As tabelas são as mesmas do pacote PHP, sob o prefixo que você passa ao
`Database` (`shieldon_` por padrão), para que uma aplicação Python e uma
aplicação PHP possam compartilhar o mesmo banco de dados:

| Tabela | O que contém | Armazenamento |
|---|---|---|
| `shieldon_rules` | Banimentos, permissões, banimentos temporários e suas tentativas de escalonamento. | `SqlRuleRepository` |
| `shieldon_logs` | Requisições bloqueadas, se você as registrar (veja [Registro das requisições bloqueadas](actions.md#logging-blocked-requests)). | `SqlLogRepository` |
| `shieldon_settings` | Configurações em tempo de execução. | `SqlSettingsRepository` |
| `shieldon_counters`, `shieldon_pool_members` | Contadores e os pools de sessão. | `SqlCounterStore` |
| `shieldon_edge_syncs`, `shieldon_edge_entries` | A última execução da sincronização com a borda e o que cada provedor contém. | `SqlEdgeStateRepository` |

Os horários são timestamps Unix, então nenhum fuso horário do banco de dados
entra em jogo. Os ids de sessão são armazenados como hashes SHA-256, nunca
como estão.

## Armazenamentos de contadores {#counter-stores}

Os filtros, os tokens de CAPTCHA, o limite de erros do quebra-cabeça
deslizante, as cotas de consulta dos rastreadores confiáveis, as contagens das
sondas de scanner e o limitador de alertas ficam todos em um `CounterStore`,
que todo worker e servidor precisa compartilhar; caso contrário, cada um conta
por conta própria:

| Armazenamento | Quando |
|---|---|
| `SqlCounterStore(db, clock)` | O banco de dados: atômico, compartilhado por todo processo que o usa. Agende `counters.prune()` para excluir as linhas expiradas. |
| `CacheCounterStore(cache, clock)` | Um cache próprio (Redis, Memcached) por trás do contrato `Cache`. Cada atualização é uma leitura seguida de uma escrita, então requisições concorrentes no mesmo contador podem perder uma contagem; a própria expiração do cache faz a limpeza. |
| `InMemoryCounterStore(clock)` | Apenas um processo, para testes e scripts: cada worker conta por conta própria. |

## Um cache próprio {#a-cache-of-your-own}

O `CacheCounterStore` e o `CachedResolver` (o cache de DNS de que o `RdnsRule`
precisa) aceitam qualquer objeto com `get`, `set`, `delete` e `has`, a parte
da PSR-16 que o Shieldon usa. Os valores são strings, inteiros e listas e
dicts desses tipos. Sobre o Redis, por exemplo:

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

Um cache usado apenas para respostas de DNS não precisa ser compartilhado: um
cache por servidor apenas faz a consulta de novo.

## Veja também {#see-also}

- [Instalação](installation.md#create-the-tables).
- [Execução em vários servidores](several-servers.md): o que precisa ser compartilhado.
- [Extensão](extending.md#other-stores): armazenamentos próprios.
