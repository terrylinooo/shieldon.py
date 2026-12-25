<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Статус сборки"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Последняя версия"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Версия Python"></a>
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
  <a href="README.it.md">Italiano</a> ·
  <strong>Русский</strong> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Веб-файрвол уровня приложений (WAF) для Python с ASGI- и WSGI-middleware
для любого фреймворка: порт ядра [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core.

Shieldon проверяет каждый запрос раньше вашего приложения. Он отклоняет
нежелательные адреса и краулеры, проверяет поисковых роботов через DNS,
отслеживает, насколько быстро и насколько странно ведёт себя каждый клиент,
и показывает CAPTCHA тем, кто похож на скрипт. Посетитель, решивший её,
продолжает работу с сайтом; скрипт, который продолжает долбить сервер, можно
заблокировать навсегда, а постоянные блокировки — отправить в Cloudflare,
AWS WAF, Google Cloud Armor или Azure WAF, чтобы клиент отбрасывался ещё до
того, как доберётся до вашего сервера.

Ему нужна только стандартная библиотека (SQLite через `sqlite3`, HTTP через
`urllib`, графическая CAPTCHA через небольшой встроенный PNG-кодировщик), он
типизирован (`py.typed`, проверка через `mypy --strict`) и протестирован со
100% покрытием строк на Python 3.12, 3.13 и 3.14. Он сохраняет правила
обнаружения, значения по умолчанию, таблицы хранилища и форматы данных
PHP-пакета, поэтому Python-приложение и PHP-приложение могут использовать одну
базу данных.

## Как работает защита

![Слои защиты Shieldon: запросы проходят через периферийный файрвол (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), который отбрасывает заблокированных клиентов, затем через необязательный серверный файрвол под управлением fail2ban, а затем через ASGI- или WSGI-middleware в вашем Python-приложении, конвейер которого разрешает, отклоняет, отправляет на проверку CAPTCHA или ставит в очередь каждый запрос. Блокировки с истекающим сроком остаются в приложении; постоянные и ручные блокировки отправляются на периферию.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Каждый запрос проходит через конвейер этапов внутри вашего приложения.
Правила принимают решение по тому, как выглядит запрос, фильтры — по тому,
как ведёт себя клиент. Решает первый этап, вынесший вердикт:

| Вердикт | Что получает посетитель |
|---|---|
| allow | Ваше приложение. |
| deny | Страницу 403. |
| challenge | Страницу 403 с CAPTCHA. Решение снимает временную блокировку и возвращает посетителя на запрошенную страницу. |
| queue | Страницу 503 с сообщением о том, что сайт перегружен. |

Подозрительный клиент получает CAPTCHA и временную блокировку; того, кто
продолжает, можно заблокировать навсегда, а постоянные блокировки — отправить
на ваш периферийный файрвол. На одном сервере без периферийного слоя перед
ним отбрасывать таких клиентов на уровне собственного файрвола сервера может
[fail2ban](https://terrylinooo.github.io/shieldon.py/ru/guide/fail2ban.html). Подробнее см. в разделе
[Принцип работы](https://terrylinooo.github.io/shieldon.py/ru/guide/how-it-works.html).

## Возможности

- **[Правила](https://terrylinooo.github.io/shieldon.py/ru/guide/how-it-works.html#rules)**: списки разрешённых и
  запрещённых IP-адресов, сохранённые блокировки, User-Agent, заголовки и
  обратный DNS.
- **[Доверенные краулеры](https://terrylinooo.github.io/shieldon.py/ru/guide/how-it-works.html#rules)**: Google, Bing
  и другие, проверенные через DNS; самозванцы отклоняются.
- **[Поведенческие фильтры](https://terrylinooo.github.io/shieldon.py/ru/guide/how-it-works.html#filters)**: частота
  запросов, [JavaScript-cookie](https://terrylinooo.github.io/shieldon.py/ru/guide/javascript-cookie.html), Referer,
  количество сессий на клиента и число посетителей онлайн.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/ru/guide/captcha.html)**: изображение, proof-of-work или
  слайдер-пазл без сторонних сервисов, а также reCAPTCHA и Turnstile.
- **[Honeypot](https://terrylinooo.github.io/shieldon.py/ru/guide/honeypot.html)**: URL-ловушки, скрытые в вашем
  JavaScript, блокируют сканеры, которые к ним обращаются.
- **[Запросы сканеров](https://terrylinooo.github.io/shieldon.py/ru/guide/scanner-probes.html)**: `/.env`,
  `/wp-login.php` и другие пути, которые пробуют сканеры, отклоняются, а
  настойчивый сканер блокируется.
- **[Компоненты правил](https://terrylinooo.github.io/shieldon.py/ru/guide/rule-components.html)**: изменение порядка
  и включение/отключение этапов во время работы с проверкой порядка, а также
  создание правил из данных.
- **[Периферийные файрволы](https://terrylinooo.github.io/shieldon.py/ru/guide/edge-firewalls.html)**: отправка
  постоянных блокировок в Cloudflare, AWS WAF, Google Cloud Armor или Azure WAF
  без облачных SDK.
- **[Оповещения](https://terrylinooo.github.io/shieldon.py/ru/guide/alerts.html)**: Slack, Discord и Telegram с
  защитой от флуда.
- **[Настройки и действия во время работы](https://terrylinooo.github.io/shieldon.py/ru/guide/actions.html)**:
  блокировка, разблокировка, разрешение, очистка и изменение лимитов без
  повторного деплоя.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/ru/guide/middleware.html)**: один ASGI- и один
  WSGI-middleware с рецептами для Django, Flask, FastAPI, Starlette, Litestar,
  Quart, Falcon, Pyramid, Bottle, Sanic и aiohttp.
- **[Несколько серверов](https://terrylinooo.github.io/shieldon.py/ru/guide/several-servers.html)**: SQLite, MySQL,
  MariaDB или PostgreSQL через установленный вами драйвер DB-API, общие для
  всех серверов и воркеров.

## Установка

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 или выше, без зависимостей во время выполнения. См.
[Установка](https://terrylinooo.github.io/shieldon.py/ru/guide/installation.html).

## Быстрый старт

Оберните приложение в middleware. Для ASGI-приложения (FastAPI, Starlette,
Litestar, Quart, ASGI-обработчик Django, ...):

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

Этот конвейер жёстко задан в коде. Чтобы панель администратора могла менять
порядок этапов, включать и отключать их и добавлять компоненты во время
работы, собирайте файрвол из конфигурации (см. «Выбор хранилища» ниже).

Для WSGI-приложения (Flask, WSGI-обработчик Django, Pyramid, Bottle, Falcon,
...) вместо последней строки выше оберните его в `WsgiMiddleware`:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Если приложение работает за CDN или балансировщиком нагрузки, сначала
сообщите об этом Shieldon, иначе все посетители будут выглядеть как адрес
прокси и сам прокси будет заблокирован:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Запланируйте очистку (истёкшие правила, старые журналы, истёкшие счётчики) на
одном сервере, например ежедневно через cron:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

Раздел [Установка](https://terrylinooo.github.io/shieldon.py/ru/guide/installation.html) шаг за шагом проводит
через всю настройку, а в разделе
[Middleware и фреймворки](https://terrylinooo.github.io/shieldon.py/ru/guide/middleware.html) есть рецепт для
каждого фреймворка.

## Выбор хранилища

Вместо того чтобы создавать каждое хранилище в коде, можно указать в
конфигурации, где всё хранится, как это делает `config/shieldon.php` в
PHP-пакете, и поручить `shieldon.config.build()` создать по ней хранилища,
части файрвола и параметры панели администратора. Создавать каждое хранилище
самостоятельно (как в быстром старте) по-прежнему можно — для всего, чего
конфигурация не покрывает.

| Ключ | Значения | Что это |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Где находятся правила, журналы, настройки, состояние периферии, а также учётные записи панели, её политика двухфакторной аутентификации, лимиты запросов и (по умолчанию) сессии. `memory` держит всё в памяти процесса: только для тестов и демо, после перезапуска ничего не сохраняется. Без драйвера: `sqlite`, если задан `path`, иначе `memory`. |
| `database.path` | файл | Файл SQLite, открываемый через модуль `sqlite3` стандартной библиотеки; если его нет, он создаётся с правами на чтение только для владельца. |
| `database.connection` | ваше подключение | Подключение DB-API 2.0 или функция без аргументов, которая его открывает; обязательно для `mysql` и `pgsql`. `build()` вызывает функцию один раз и держит это единственное подключение всё время жизни `Setup`: он никогда не переподключается (например, после `wait_timeout` в MySQL), так что переподключение и пулинг — забота вашего приложения. Подключение остаётся вашим: Shieldon никогда его не закрывает, а подключение, открытое функцией, доступно как `setup.database.connection`. |
| `database.prefix` | `shieldon_` | Префикс таблиц. |
| `counters.driver` | `database`, `cache`, `memory` | Где находятся счётчики фильтров и CAPTCHA; по умолчанию `database` (`memory` при базе данных `memory`). `database` означает там же, где хранит данные `database.driver`, то есть в памяти процесса при `memory`. |
| `counters.cache` | ваш кэш | `Cache` (`shieldon.contracts.cache`) для драйвера `cache`, например адаптер Redis. |
| `panel.sessions.driver`, `panel.sessions.cache` | как у `counters` | Где находятся сессии панели администратора. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | Параметры панели (`PanelOptions`, см. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Без секретного ключа панель не обслуживается, а команда `shieldon` продолжает работать. |

Конфигурацию читают `ShieldonConfig.from_mapping()`, `from_json()`,
`from_file()` и `from_env()`, а переменные окружения `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY` и `SHIELDON_PANEL_SESSION_MINUTES` дополняют то,
что в ней не указано: ключ, заданный в конфигурации, важнее окружения, а
окружение важнее значений по умолчанию. При этом окружение никогда не
описывает половину другой базы данных: если в конфигурации задан
`database.path`, `SHIELDON_DB_DRIVER` не используется, а если задан
`database.connection` или драйвер, отличный от `sqlite`, не используется
`SHIELDON_DB_PATH`. `from_mapping()` и `from_file()` по умолчанию читают
окружение процесса; код, который собирает всю конфигурацию сам (в том числе
тесты), передаёт `env={}`, чтобы не подхватить случайную переменную
`SHIELDON_*`. Ошибка — это `ConfigError` с именем ключа и переменной, из
которой пришло значение, например `database.connection is required for driver
mysql ... (database.driver from SHIELDON_DB_DRIVER)`. Ничего глобального нет:
`build()` возвращает `Setup`, в котором есть всё, и ваше приложение его
подключает.

Какой драйвер подходит, зависит от того, сколько процессов и серверов делят
один файрвол:

| Где | База данных | Счётчики | Сессии панели |
| --- | --- | --- | --- |
| Один процесс (тесты, демо) | `memory` | `memory` | `memory` |
| Несколько процессов на одном сервере (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Несколько серверов | `mysql`, `pgsql` | `database` или `cache` на общем Redis | `database` или `cache` на общем Redis |

`memory` у каждого процесса свой: при `gunicorn -w 4` у каждого воркера свои
блокировки, счётчики и сессии панели, и посетителя, заблокированного одним
воркером, пропустит следующий. `sqlite` — это файл на одном хосте: его
процессы делят этот файл, другие серверы доступа к нему не имеют. Счётчики
`database` атомарны (одна SQL-инструкция на подсчёт). Счётчики `cache` читают
и записывают в два шага, как в PHP-пакете, поэтому два одновременных запроса
могут потерять один подсчёт: фильтр тогда срабатывает чуть позже. Выбирайте
их ради снижения нагрузки на базу данных, а не ради точности.

Файл SQLite:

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

`shieldon.guard()` — это `Guard` middleware поверх `shieldon.firewall()`,
который на каждом запросе читает то, что сохраняет страница «Настройки»
панели: как долго заблокирован посетитель, получивший проверку
(`bans.temporary_seconds`), какая CAPTCHA используется (`captcha.driver`, из
тех, что вы передаёте в `build(captchas={"image": ImageCaptcha(...), "pow":
...})`), и показывает ли страница блокировки причину и ссылку для связи
(`pages.*`). За Cloudflare, CloudFront, балансировщиком нагрузки Google или
Azure Front Door передайте `build(trusted_edge=TrustedEdge.CLOUDFLARE)`:
тогда `shieldon.visitors()` берёт адрес клиента из заголовка периферии и
доверяет диапазонам периферии в том виде, в каком их хранит страница
«Периферийные файрволы» панели (в базе данных, поэтому изменение вступает в
силу на всех серверах в течение минуты). Запланируйте задачи, которые читают
остальное:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(или вызывайте `shieldon.prune()` и `shieldon.sync_edge()` из собственной
задачи). Постоянная блокировка, выставленная файрволом, при включённом
`edge.sync_on_change` также запускает синхронизацию с периферией в фоне, а
`shieldon.ban_alerts(channels)` отправляет оповещения о событиях, перечисленных
в `notifications.events` (зарегистрируйте его `listeners()` в
`EventDispatcher`, который вы передаёте в `build(events=...)`).

`shieldon.firewall()` запускает этапы PHP-пакета по умолчанию (правило IP,
сохранённые правила, доверенные краулеры, honeypot, запросы сканеров, правила
User-Agent и заголовков, фильтр частоты), каждый из которых собран из
действующих настроек, в том порядке и с теми переключателями, которые
сохраняет страница «Компоненты правил» панели, включая созданные там
компоненты. Изменение, сохранённое в панели, действует со следующего запроса
во всех процессах и на всех серверах, использующих эту базу данных, без
перезапуска: файрвол читает сохранённые настройки на каждом запросе (один
запрос к базе, без кэша; ещё один, только для этих строк, пока включён
какой-либо компонент) и пересобирает этапы, только если они изменились.

Этапы, в их порядке по умолчанию, выбираются через `stages`: идентификатор
одного из собственных этапов Shieldon, который Shieldon собирает из настроек
(`"ip"`, `"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`,
`"user_agent"`, `"header"`, `"rdns"`, `"frequency"`, `"cookie"`,
`"referer"`, `"multi_session"`, `"session_limit"`), ваш собственный класс
этапа или уже собранный этап. Этапы Shieldon, которые вы не указали, всё
равно перечислены в панели, но отключены. `factories` собирает этап по его
идентификатору, только когда он включён, из `StageContext` (действующие
настройки, раскладка, хранилища) и может заменить способ сборки одного из
собственных этапов Shieldon:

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

`InspectionPipeline`, собранный вручную, по-прежнему работает
(`shieldon.firewall(pipeline)` или `Firewall(pipeline)`, как в быстром
старте) — для продвинутых сценариев: он запускает этапы ровно в том виде, в
каком их получил, поэтому порядок и переключатели, сохранённые в панели, к
нему не применяются. Панель может это заметить только в одном случае: если
последний вызов `shieldon.firewall(pipeline)` был сделан в процессе, который
обслуживает панель, на странице «Система» появляется предупреждение
(последующий вызов `shieldon.firewall()` его снимает). `Firewall(...)`,
собранный вами самостоятельно, или вызов `shieldon.firewall(pipeline)` в
другом процессе или воркере увидеть нельзя: страница «Система» тогда сообщает
лишь, что сохранённые этапы собираются и что `shieldon.firewall()` их
запускает, и предупреждения не показывает. `shieldon.resolve_challenge()`
сбрасывает счётчики конвейера, который запускает последний вызов
`shieldon.firewall()`; если вы собираете `Firewall` сами, передайте ему свой
(`resolve_challenge(pipeline)`).

То же самое из JSON-файла или только из окружения:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

MySQL (или PostgreSQL с `"pgsql"`) на подключении вашего приложения; драйвер
выбираете вы (PyMySQL, mysqlclient, MySQL Connector, psycopg, psycopg2...),
поскольку у Shieldon нет зависимостей. В JSON подключение не поместить,
поэтому передайте его как объект:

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

Счётчики и сессии панели в Redis, всё остальное в базе данных: `Cache` — это
четыре метода, так что адаптер поверх redis-py занимает несколько строк:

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

Команда `shieldon` читает ту же конфигурацию (`--config FILE` или переменные
окружения): `shieldon migrate --config /etc/myapp/shieldon.json` создаёт
таблицы, `shieldon admin create ada --config /etc/myapp/shieldon.json` —
первого Owner. Открыть ваше подключение к MySQL или PostgreSQL она не может,
поэтому в этих случаях запускайте её из собственного скрипта с конфигурацией,
которую собирает ваше приложение:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Панель администратора (предварительная версия)

Панель администратора Shieldon (React-фронтенд PHP-пакета, собранный и
включённый в wheel, так что Node не нужен) работает как отдельное ASGI- или
WSGI-приложение под `/shieldon`. Эта предварительная версия выполняет вход
(пароль, а затем код TOTP или код восстановления, если включена
двухфакторная аутентификация), хранит сессию на сервере за непрозрачной
cookie с CSRF-токеном, повторно запрашивает пароль перед важными изменениями
(режим sudo), ограничивает попытки подбора паролей и кодов и обслуживает
страницу «Учётная запись»: пароль, двухфакторная аутентификация и коды
восстановления. Она обслуживает и остальные страницы: дашборд, правила,
журнал файрвола, журнал аудита (хранится в собственной таблице
`panel_audit`), пользователей, настройки и страницу «Система» с проверками
работоспособности, а также страницы «Периферийные файрволы» (проверка и
список блокировок каждого провайдера, диапазоны периферийных сетей) и
страницу «Компоненты правил» (конвейер, замечания к его порядку, тестер
запросов и тестер запросов сканеров). Файрвол, который собирает
`shieldon.firewall()`, запускает этапы так, как их сохраняет страница
«Компоненты правил», поэтому то, что показывают дашборд и эта страница, и
есть то, что выполняет файрвол; панель, которой не передан конвейер
(`PanelOptions(pipeline=...)`, его задаёт `build()`), узнать этого не может,
о чём и сообщает её страница «Система». Каждое изменение, которое вносят
страницы (правила, настройки, логотип, пользователи и политика
двухфакторной аутентификации, список блокировок, диапазоны и синхронизация
периферии, конвейер и компоненты), проходит через те же действия Core над
хранилищами файрвола, поэтому действует со следующего запроса во всех
процессах, использующих это хранилище. REST API и MCP-сервера в этом порте
пока нет. Её страницы говорят об этом пакете (его настройках,
`ShieldonConfig`, его классах и командах), а не о PHP-пакете, с которого она
скопирована. Об этапах см.
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md).

Создайте первого Owner из командной строки (страницы регистрации в панели
нет) в файле SQLite, где хранятся учётные записи:

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Затем подключите панель рядом с приложением; `shieldon.asgi_panel()`,
собранная из конфигурации (см. «Выбор хранилища» выше), также получает
правила, журнал и настройки файрвола для отображения и хранит журнал аудита
в базе данных:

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

`WsgiPanel` — то же самое для WSGI. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
перечисляет все параметры, описывает, как фронтенд копируется из
PHP-репозитория и собирается, и чем он отличается.

## Документация

Полная документация доступна по адресу
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/ru/).

- **Начало работы:** [Установка](https://terrylinooo.github.io/shieldon.py/ru/guide/installation.html),
  [Принцип работы](https://terrylinooo.github.io/shieldon.py/ru/guide/how-it-works.html),
  [Конфигурация](https://terrylinooo.github.io/shieldon.py/ru/guide/configuration.html),
  [Middleware и фреймворки](https://terrylinooo.github.io/shieldon.py/ru/guide/middleware.html).
- **Защита:** [Компоненты правил](https://terrylinooo.github.io/shieldon.py/ru/guide/rule-components.html),
  [Honeypot](https://terrylinooo.github.io/shieldon.py/ru/guide/honeypot.html),
  [Запросы сканеров](https://terrylinooo.github.io/shieldon.py/ru/guide/scanner-probes.html),
  [Блокировка запросов, сделанных для других сайтов](https://terrylinooo.github.io/shieldon.py/ru/guide/cross-site-bans.html),
  [JavaScript-cookie](https://terrylinooo.github.io/shieldon.py/ru/guide/javascript-cookie.html),
  [Драйверы CAPTCHA](https://terrylinooo.github.io/shieldon.py/ru/guide/captcha.html).
- **Эксплуатация:** [Блокировки, разрешения и очистка](https://terrylinooo.github.io/shieldon.py/ru/guide/actions.html),
  [Хранилище](https://terrylinooo.github.io/shieldon.py/ru/guide/storage.html),
  [Оповещения](https://terrylinooo.github.io/shieldon.py/ru/guide/alerts.html),
  [Периферийные файрволы](https://terrylinooo.github.io/shieldon.py/ru/guide/edge-firewalls.html),
  [Блокировка на сервере через fail2ban](https://terrylinooo.github.io/shieldon.py/ru/guide/fail2ban.html),
  [Работа на нескольких серверах](https://terrylinooo.github.io/shieldon.py/ru/guide/several-servers.html),
  [Известные ограничения](https://terrylinooo.github.io/shieldon.py/ru/guide/known-limitations.html).
- **Расширение:** [Расширение функциональности](https://terrylinooo.github.io/shieldon.py/ru/guide/extending.html).
- **Для контрибьюторов:** в [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) описано, как
  этот порт следует исходному коду PHP, и перечислены все намеренные отличия;
  в [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) приведён список изменений по релизам.

## Разработка

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## Также доступно для

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon) с полноценной интеграцией для Laravel ([документация](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Автор

Создано **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Русский)](https://terryl.in/ru/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Лицензия

MIT. См. [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
