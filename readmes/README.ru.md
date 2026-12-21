<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Статус сборки"></a>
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
```

## Также доступно для

- **PHP**: [Shieldon](https://github.com/terrylinooo/shieldon) с полноценной интеграцией для Laravel ([документация](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Автор

Создано **Terry Lin** — [terryl.in](https://terryl.in) · [Blog (Русский)](https://terryl.in/ru/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Лицензия

MIT. См. [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
