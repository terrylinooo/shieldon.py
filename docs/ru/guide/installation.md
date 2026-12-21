# Установка

[Вся документация](README.md)

В этом руководстве Shieldon устанавливается в веб-приложение на Python:
пакет, его таблицы, файрвол, middleware, адрес клиента за прокси и очистка
по расписанию. В конце описано, что делать после обновления Shieldon.
Подключение middleware в вашем фреймворке описано в разделе
[Middleware и фреймворки](middleware.md).

## Требования {#requirements}

- Python 3.12 или выше. У Shieldon **нет зависимостей времени выполнения**:
  только стандартная библиотека (SQLite через `sqlite3`, HTTP через `urllib`,
  графическая CAPTCHA и слайдер-пазл — через небольшой встроенный
  PNG-кодировщик).
- База данных для сохранённых правил, журналов и настроек: SQLite, входящая
  в стандартную библиотеку, или MySQL, MariaDB и PostgreSQL через
  установленный вами драйвер DB-API 2.0 (PyMySQL, mysqlclient, MySQL Connector,
  MariaDB Connector, psycopg, psycopg2 или pg8000). См. [Хранилище](storage.md).
- Хранилище счётчиков, общее для всех воркеров: база данных (`SqlCounterStore`)
  или ваш собственный кэш, например Redis (`CacheCounterStore`).
- Любой фреймворк, поддерживающий WSGI (PEP 3333) или ASGI 3, либо вовсе без
  фреймворка.
- Для Google reCAPTCHA и Cloudflare Turnstile нужны их ключи; трём
  самостоятельно размещаемым CAPTCHA нужен только секрет. См.
  [Драйверы CAPTCHA](captcha.md).

## Установка пакета {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## Создание таблиц {#create-the-tables}

`SqlSchema(db).create()` создаёт ещё не существующие таблицы и индексы.
Каждая инструкция идемпотентна, поэтому её безопасно выполнять при каждом
деплое, а повторный запуск после обновления добавляет то, что появилось в
новой версии:

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

Таблицы называются `shieldon_rules`, `shieldon_logs` и так далее; второй
аргумент `Database` меняет префикс. Это те же таблицы, что и в PHP-пакете,
поэтому приложение на Python и приложение на PHP могут использовать одну
базу данных.

> **Создайте таблицы до того, как поставите middleware перед приложением.**
> Сохранённые правила читаются при каждом запросе. Пока таблиц нет, а также
> всякий раз, когда база данных недоступна, запросы через middleware
> завершаются ошибкой, а не проходят без проверки: файрвол работает по
> принципу fail-closed.

## Сборка файрвола {#build-the-firewall}

Создайте хранилища, этапы и `Firewall` один раз при запуске процесса в
собственном модуле (ниже — `myapp/firewall.py`):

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

Этапы выполняются в том порядке, в каком вы их перечислили, и решение
принимает первый этап, вынесший вердикт; полный порядок приведён в разделе
[Принцип работы](how-it-works.md#the-inspection-pipeline), а параметры
каждого этапа — в разделе [Конфигурация](configuration.md#the-stages). В
отличие от PHP-пакета, по умолчанию ничего не включено: `FrequencyFilter`
без лимитов ничего не считает, поэтому задайте нужные вам лимиты (5, 60,
1 000 и 5 000 — значения по умолчанию в PHP-пакете).

Секрет для CAPTCHA можно получить с помощью `secrets.token_urlsafe(32)`.
Храните его в конфигурации или в переменных окружения, одинаковым на всех
серверах.

## Подключение к приложению {#wrap-your-application}

Поставьте middleware перед приложением самым внешним слоем, чтобы он
выполнялся раньше всего, что делает реальную работу (сессии,
аутентификация, база данных):

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

В разделе [Middleware и фреймворки](middleware.md) приведены рецепты для
каждого фреймворка и описано, что middleware отвечает заблокированному
посетителю или посетителю, отправленному на проверку.

## За CDN или балансировщиком нагрузки {#behind-a-cdn-or-a-load-balancer}

За CDN или балансировщиком нагрузки соединение приходит от прокси, а не от
посетителя. Пока Shieldon об этом не знает, у каждого посетителя адрес
прокси: все они делят один набор счётчиков, несколько загруженных минут
приводят к проверке для всех, а блокировка ложится на прокси и вместе с ним
на всех посетителей. Настройте это до того, как поставите middleware перед
приложением, с помощью передаваемого ему `VisitorFactory`:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **За периферийным сервисом (edge)** `VisitorFactory.for_edge()` считывает
  адрес клиента из заголовка этого сервиса, и только если соединение пришло
  из его опубликованных диапазонов адресов. Если между периферийным сервисом
  и приложением стоит ваш собственный балансировщик, укажите и его
  (`proxies=[...]`). См.
  [Реальный IP клиента за периферийным сервисом](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- **За собственным балансировщиком нагрузки или обратным прокси** укажите
  их адреса в `trusted_proxies`; Shieldon проходит `X-Forwarded-For` справа
  налево, пропуская эти адреса.
- **За nginx на Unix-сокете** (`gunicorn --bind unix:...`,
  `uvicorn --uds ...`) сервер вообще не видит адреса клиента, и каждый
  запрос вызывает `ValueError`. Настройте nginx на передачу адреса клиента
  (`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`) и
  используйте `VisitorFactory(trust_unix_socket=True)` — только если к
  сокету не может подключиться никто, кроме вашего прокси.

## Очистка по расписанию {#schedule-the-clean-up}

Истёкшие правила, старые журналы и истёкшие счётчики удаляются задачей по
расписанию, а не во время обработки запроса. Запускайте её на одном
сервере, например ежедневно через cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

См. [Блокировки, разрешения и очистка](actions.md#the-clean-up).

## После обновления Shieldon {#after-updating-shieldon}

После `pip install --upgrade shieldon` ещё раз выполните
`SqlSchema(db).create()` (или поручите это процессу деплоя), чтобы создать
новые таблицы и индексы, затем перезапустите воркеры. В
[CHANGELOG.md](../../../CHANGELOG.md) приведён список изменений по релизам.

## См. также {#see-also}

- [Принцип работы](how-it-works.md): что middleware делает с каждым
  запросом.
- [Конфигурация](configuration.md): параметры каждого этапа.
- [Хранилище](storage.md): MySQL, MariaDB и PostgreSQL.
