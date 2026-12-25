<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="构建状态"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="最新版本"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Python 版本"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <strong>简体中文</strong> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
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

适用于 Python 的 Web 应用防火墙，为任意框架提供 ASGI 与 WSGI 中间件：它是
[Shieldon](https://github.com/terrylinooo/shieldon) 3.x Core 的移植版本。

Shieldon 会在您的应用程序处理之前检查每一个请求。它会拒绝您不希望访问的地址和爬虫，通过 DNS 验证搜索引擎身份，统计每个客户端的访问速度与异常浏览行为，并向疑似脚本的访问者展示验证码。通过验证的访客可以继续浏览；持续高频攻击的脚本则可被永久封禁，而永久封禁可以推送至 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF，让该客户端在到达您的服务器之前就被丢弃。

它只依赖标准库（通过 `sqlite3` 使用 SQLite，通过 `urllib` 发送 HTTP 请求，图片验证码则使用一个小巧的内置 PNG 编码器），提供完整的类型标注（`py.typed`，通过 `mypy --strict` 检查），并在 Python 3.12、3.13 与 3.14 上达到 100% 的行覆盖率。它沿用了 PHP 包的检测规则、默认值、存储数据表与数据格式，因此 Python 应用与 PHP 应用可以共享同一个数据库。

## 防御机制

![Shieldon 防御层级：请求首先经过边缘防火墙（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF），已被封禁的客户端在此被丢弃；随后经过可选的、由 fail2ban 管理的服务器防火墙；再进入您 Python 应用中的 ASGI 或 WSGI 中间件，由其检查管道对每个请求作出放行、拒绝、验证码质询或排队的裁决。会过期的封禁保留在应用内部；永久封禁与手动封禁则会被推送至边缘。](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

每个请求都会在您的应用中依次经过一条由多个阶段组成的检查管道。规则依据请求本身的特征作出判断，过滤器则依据客户端的行为模式进行评估。第一个作出裁决的阶段即决定结果：

| 裁决 | 访客看到的内容 |
|---|---|
| allow | 您的应用。 |
| deny | 一个 403 页面。 |
| challenge | 一个附带验证码的 403 页面。通过验证后即可解除临时封禁，并将访客送回其原本请求的页面。 |
| queue | 一个提示站点繁忙的 503 页面。 |

可疑客户端会收到验证码与临时封禁；持续触发的客户端可被永久封禁，永久封禁还可以推送到您的边缘防火墙。若在前端没有部署边缘防护的单台服务器上运行，也可以改用
[fail2ban](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/fail2ban.html) 在服务器自身的防火墙层将其丢弃。详见[工作原理](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/how-it-works.html)。

## 核心特性

- **[规则](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/how-it-works.html#rules)**：IP 白名单与黑名单、已存储的封禁记录、User-Agent、请求头以及反向 DNS。
- **[可信爬虫](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/how-it-works.html#rules)**：通过 DNS 验证 Google、Bing 等爬虫，拒绝伪造的爬虫。
- **[行为过滤器](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/how-it-works.html#filters)**：请求频率、[JavaScript Cookie](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/javascript-cookie.html)、Referer、单个客户端的会话数以及在线访客数。
- **[验证码](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/captcha.html)**：无需第三方服务的图片验证码、工作量证明或滑块拼图，亦支持 reCAPTCHA 与 Turnstile。
- **[蜜罐](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/honeypot.html)**：在您的 JavaScript 中隐藏诱饵 URL，封禁访问这些地址的扫描器。
- **[扫描器探测](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/scanner-probes.html)**：拒绝扫描器常试探的 `/.env`、`/wp-login.php` 等路径，持续尝试的扫描器将被封禁。
- **[规则组件](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/rule-components.html)**：在运行时调整各检测阶段的顺序与开关（由顺序检查器校验），并可根据数据构建规则。
- **[边缘防火墙](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/edge-firewalls.html)**：无需任何云 SDK，即可将永久封禁推送至 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF。
- **[告警通知](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/alerts.html)**：支持 Slack、Discord 与 Telegram，并内置防洪泛保护。
- **[运行时设置与操作](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/actions.html)**：无需重新部署即可封禁、解封、放行、清理以及调整各项限制。
- **[中间件](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/middleware.html)**：一个 ASGI 中间件与一个 WSGI 中间件，并提供 Django、Flask、FastAPI、Starlette、Litestar、Quart、Falcon、Pyramid、Bottle、Sanic 与 aiohttp 的接入示例。
- **[多服务器部署](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/several-servers.html)**：通过您安装的 DB-API 驱动使用 SQLite、MySQL、MariaDB 或 PostgreSQL，由所有服务器与工作进程共享。

## 安装

```bash
pip install shieldon
# or
uv add shieldon
```

需要 Python 3.12 或更高版本，无任何运行时依赖。详见[安装文档](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/installation.html)。

## 快速开始

用中间件包装您的应用。对于 ASGI 应用（FastAPI、Starlette、Litestar、Quart、Django 的 ASGI handler 等）：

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

这条检查管道是直接写在代码里的。若要让管理面板在运行时调整各阶段的顺序与开关、并添加组件，请改为通过配置构建防火墙（见下文“选择存储方式”）。

对于 WSGI 应用（Flask、Django 的 WSGI handler、Pyramid、Bottle、Falcon 等），请用 `WsgiMiddleware` 包装，以替换上面的最后一行：

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

若应用部署在 CDN 或负载均衡器之后，请先告知 Shieldon，否则所有访客看起来都来自代理的地址，导致代理本身被封禁：

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

在其中一台服务器上安排定时清理任务（过期规则、旧日志、过期计数器），例如每天通过 cron 执行：

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[安装文档](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/installation.html)会逐步讲解完整配置，[中间件与框架](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/middleware.html)则为每个框架提供了接入示例。

## 选择存储方式

除了在代码中逐个创建各个存储，您也可以像 PHP 包的 `config/shieldon.php` 那样，在一份配置中指定所有数据的存放位置，再交给 `shieldon.config.build()` 据此创建各个存储、防火墙的各个组成部分以及管理面板的选项。像快速开始那样自行创建每个存储依然可行，可用于处理配置未覆盖的部分。

| 键 | 取值 | 说明 |
| --- | --- | --- |
| `database.driver` | `memory`、`sqlite`、`mysql`、`pgsql` | 规则、日志、设置、边缘状态，以及管理面板的账号、双因素认证策略、频率限制和（默认情况下）会话的存放位置。`memory` 将一切保存在进程内：仅用于测试和演示，重启后不会保留任何数据。未指定驱动时：设置了 `path` 则为 `sqlite`，否则为 `memory`。 |
| `database.path` | 一个文件 | SQLite 文件，通过标准库的 `sqlite3` 打开；不存在时会自动创建，且仅所有者可读。 |
| `database.connection` | 您的连接 | 一个 DB-API 2.0 连接，或一个无参数、用于打开连接的函数；`mysql` 和 `pgsql` 必须提供。`build()` 只调用该函数一次，并在 `Setup` 的整个生命周期内沿用这一个连接：它从不重新连接（例如在 MySQL 的 `wait_timeout` 之后），因此重连与连接池由您的应用负责。连接始终归您管理：Shieldon 从不关闭它，由函数打开的那个连接即为 `setup.database.connection`。 |
| `database.prefix` | `shieldon_` | 数据表前缀。 |
| `counters.driver` | `database`、`cache`、`memory` | 过滤器与验证码计数器的存放位置；默认为 `database`（搭配 `memory` 数据库时为 `memory`）。`database` 指 `database.driver` 存放数据的位置，因此搭配 `memory` 时即在进程内。 |
| `counters.cache` | 您的缓存 | 供 `cache` 驱动使用的 `Cache`（`shieldon.contracts.cache`），例如一个 Redis 适配器。 |
| `panel.sessions.driver`、`panel.sessions.cache` | 同 `counters` | 管理面板会话的存放位置。 |
| `panel.secret_key`、`panel.path`、`panel.session_minutes`、`panel.secure_cookie`、`panel.cookie_name`、`panel.app_name`、`panel.locale`、`panel.logo_url` | | 管理面板的选项（`PanelOptions`，详见 [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)）。未设置密钥时不提供管理面板，但 `shieldon` 命令仍可正常使用。 |

配置由 `ShieldonConfig.from_mapping()`、`from_json()`、`from_file()` 和 `from_env()` 读取，而环境变量 `SHIELDON_DB_DRIVER`、`SHIELDON_DB_PATH`、`SHIELDON_DB_PREFIX`、`SHIELDON_COUNTERS_DRIVER`、`SHIELDON_PANEL_SESSIONS_DRIVER`、`SHIELDON_PANEL_PATH`、`SHIELDON_PANEL_SECRET_KEY` 和 `SHIELDON_PANEL_SESSION_MINUTES` 会补充配置中未指定的部分：配置中设置的键优先于环境变量，环境变量又优先于默认值。不过，环境变量绝不会只描述另一个数据库的一半：当配置给出了 `database.path`，就不使用 `SHIELDON_DB_DRIVER`；当配置给出了 `database.connection` 或 `sqlite` 以外的驱动，就不使用 `SHIELDON_DB_PATH`。`from_mapping()` 和 `from_file()` 默认读取进程的环境变量；自行构建完整配置的代码（包括测试）会传入 `env={}`，以免混入零散的 `SHIELDON_*` 变量。配置有误时会抛出 `ConfigError`，指明出错的键以及取值来自哪个环境变量，例如 `database.connection is required for driver mysql ... (database.driver from SHIELDON_DB_DRIVER)`。不存在任何全局状态：`build()` 返回一个包含所有组件的 `Setup`，供您的应用挂载。

选用哪种驱动，取决于有多少进程和服务器共享这个防火墙：

| 部署方式 | 数据库 | 计数器 | 管理面板会话 |
| --- | --- | --- | --- |
| 单个进程（测试、演示） | `memory` | `memory` | `memory` |
| 单台服务器上的多个进程（`gunicorn -w 4`） | `sqlite`、`mysql`、`pgsql` | `database` | `database` |
| 多台服务器 | `mysql`、`pgsql` | `database`，或共享 Redis 上的 `cache` | `database`，或共享 Redis 上的 `cache` |

`memory` 以进程为单位：在 `gunicorn -w 4` 下，每个工作进程都有各自的封禁、计数器和管理面板会话，被其中一个工作进程封禁的访客，到了下一个工作进程就能进来。`sqlite` 是单台主机上的一个文件：该主机上的进程可以共享，其他服务器则无法访问。`database` 计数器是原子操作（每次计数一条 SQL 语句）。`cache` 计数器的读和写分两步完成，与 PHP 包的做法相同，因此同一时刻的两个请求可能会少计一次：过滤器就会稍晚一点触发。选用它们是为了减轻数据库的负载，而不是为了精确。

使用 SQLite 文件：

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

`shieldon.guard()` 是作用于 `shieldon.firewall()` 的中间件 `Guard`，每个请求都会读取管理面板“设置”页面保存的内容：被质询的访客要封禁多久（`bans.temporary_seconds`）、使用哪种验证码（`captcha.driver`，从您传给 `build(captchas={"image": ImageCaptcha(...), "pow": ...})` 的验证码中选择），以及拦截页面是否显示原因和联系链接（`pages.*`）。若部署在 Cloudflare、CloudFront、Google 负载均衡器或 Azure Front Door 之后，请传入 `build(trusted_edge=TrustedEdge.CLOUDFLARE)`：`shieldon.visitors()` 便会从边缘服务的请求头中读取客户端地址，并信任管理面板“边缘防火墙”页面所保存的边缘 IP 段（保存在数据库中，因此修改会在一分钟内应用到每台服务器）。其余部分，请安排以下定时任务来处理：

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

（或在您自己的定时任务中调用 `shieldon.prune()` 和 `shieldon.sync_edge()`。）当 `edge.sync_on_change` 开启时，防火墙作出的永久封禁还会在后台触发一次边缘同步；`shieldon.ban_alerts(channels)` 则会针对 `notifications.events` 所列的事件发出告警（请将它的 `listeners()` 注册到您传给 `build(events=...)` 的 `EventDispatcher`）。

`shieldon.firewall()` 会运行 PHP 包的默认阶段（IP 规则、已存储的规则、可信爬虫、蜜罐、扫描器探测、User-Agent 与请求头规则、频率过滤器），每个阶段都根据当前生效的设置构建，并按照管理面板“规则组件”页面保存的顺序与开关运行，包括在该页面构建的组件。在管理面板中保存的更改，下一个请求即生效，并且适用于共享该数据库的每个进程和服务器，无需重启：防火墙在每个请求中都会读取已保存的设置（一次查询，不缓存；只要有任何组件开启，就再多一次只针对这些行的查询），并且只在阶段发生变化时才重新构建。

用 `stages` 选择要使用的阶段（按默认顺序排列）：可以是 Shieldon 内置阶段的 id，由 Shieldon 根据设置构建（`"ip"`、`"rule_list"`、`"trusted_bots"`、`"honeypot"`、`"probes"`、`"user_agent"`、`"header"`、`"rdns"`、`"frequency"`、`"cookie"`、`"referer"`、`"multi_session"`、`"session_limit"`），也可以是您自己的阶段类，或已经构建好的阶段。未列出的 Shieldon 内置阶段仍会显示在管理面板中，处于关闭状态。`factories` 按 id 构建阶段，仅在该阶段开启时才根据 `StageContext`（当前生效的设置、阶段布局、各个存储）构建，也可以用来替换 Shieldon 内置阶段的构建方式：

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

您手动构建的 `InspectionPipeline` 依然可用（`shieldon.firewall(pipeline)`，或像快速开始那样使用 `Firewall(pipeline)`），适用于高级场景：它会按原样运行其中的阶段，因此管理面板保存的顺序与开关对它无效。管理面板只有在一种情况下能察觉：当最后一次 `shieldon.firewall(pipeline)` 调用发生在提供管理面板的进程中时，其“系统”页面会给出警告（之后再调用 `shieldon.firewall()` 即可清除）。您自行构建的 `Firewall(...)`，或在其他进程、工作进程中调用的 `shieldon.firewall(pipeline)`，管理面板都无法察觉：此时“系统”页面只会说明已保存的阶段能够构建、且由 `shieldon.firewall()` 运行，不会显示警告。`shieldon.resolve_challenge()` 会重置最后一次 `shieldon.firewall()` 调用所运行的检查管道的计数；若您自行构建 `Firewall`，请把您的检查管道传给它（`resolve_challenge(pipeline)`）。

同样的配置也可以来自 JSON 文件，或完全来自环境变量：

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

在您应用的连接上使用 MySQL（PostgreSQL 则指定 `"pgsql"`）；驱动由您自行选择（PyMySQL、mysqlclient、MySQL Connector、psycopg、psycopg2……），因为 Shieldon 没有任何依赖。JSON 无法保存连接，因此请以对象的形式传入：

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

计数器和管理面板会话放在 Redis 中，其余放在数据库中：`Cache` 只有四个方法，因此基于 redis-py 的适配器只需寥寥几行：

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

`shieldon` 命令读取同一份配置（`--config FILE` 或环境变量）：`shieldon migrate --config /etc/myapp/shieldon.json` 创建数据表，`shieldon admin create ada --config /etc/myapp/shieldon.json` 创建第一个 Owner。它无法打开您的 MySQL 或 PostgreSQL 连接，因此使用这两种数据库时，请通过您自己的脚本运行它，并传入您的应用所构建的配置：

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## 管理面板（预览版）

Shieldon 管理面板（即 PHP 包的 React 前端，已构建并打包在 wheel 中，因此无需 Node）以一个独立的 ASGI 或 WSGI 应用的形式运行在 `/shieldon` 下。这个预览版支持登录（先输入密码，开启双因素认证时再输入 TOTP 验证码或恢复码），将会话保存在服务器端，并通过不透明的 Cookie 配合 CSRF 令牌加以保护；在进行敏感更改前会再次要求输入密码（sudo 模式），限制密码与验证码的猜测频率，并提供“账号”页面：密码、双因素认证和恢复码。它还提供其他页面：仪表盘、规则、防火墙日志、审计日志（保存在独立的 `panel_audit` 表中）、用户、设置，以及带健康检查的“系统”页面，还有“边缘防火墙”页面（各服务商的测试与封禁列表、边缘网络的 IP 段）和“规则组件”页面（检查管道、其顺序的检查结果、请求测试器和探测测试器）。`shieldon.firewall()` 构建的防火墙会按照“规则组件”页面保存的内容运行各阶段，因此仪表盘和该页面显示的，就是防火墙实际运行的内容；未提供检查管道的管理面板（`PanelOptions(pipeline=...)`，由 `build()` 设置）无法得知，其“系统”页面也会如实说明。各页面所做的每一项更改（规则、设置、标志、用户与双因素认证策略、边缘封禁列表、IP 段与同步、检查管道与组件）都会通过同一组 Core 操作写入防火墙的存储，因此下一个请求即生效，并应用到共享该存储的每个进程。REST API 和 MCP 服务器尚未移植到这个版本。它的页面讲的是这个包（它的设置、`ShieldonConfig`、它的类与命令），而不是它所移植自的 PHP 包。各开发阶段详见 [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)。

通过命令行创建第一个 Owner（管理面板没有注册页面），写入保存账号的 SQLite 文件：

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

然后将管理面板挂载在您的应用旁边；通过配置（见上文“选择存储方式”）得到的 `shieldon.asgi_panel()` 还会把防火墙的规则、日志和设置提供给页面展示，并将审计日志保存在数据库中：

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

`WsgiPanel` 是对应 WSGI 的版本。[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) 列出了所有选项、前端如何从 PHP 仓库复制并构建，以及有哪些差异。

## 文档

完整文档位于
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/zh-cn/)。

- **快速开始：** [安装](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/installation.html)、[工作原理](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/how-it-works.html)、[配置](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/configuration.html)、[中间件与框架](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/middleware.html)。
- **防护功能：** [规则组件](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/rule-components.html)、[蜜罐](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/honeypot.html)、[扫描器探测](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/scanner-probes.html)、[跨站封禁](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/cross-site-bans.html)、[JavaScript Cookie](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/javascript-cookie.html)、[验证码驱动](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/captcha.html)。
- **运维：** [封禁、放行与清理](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/actions.html)、[存储](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/storage.html)、[告警通知](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/alerts.html)、[边缘防火墙](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/edge-firewalls.html)、[使用 fail2ban 在服务器上封禁](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/fail2ban.html)、[在多台服务器上运行](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/several-servers.html)、[已知限制](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/known-limitations.html)。
- **扩展：** [扩展开发](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/extending.html)。
- **贡献者：** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) 说明了本移植版如何遵循 PHP 源码，以及每一处有意为之的差异；[CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) 列出了各版本的变更。

## 开发

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## 其他编程语言版本

- **PHP**：[Shieldon](https://github.com/terrylinooo/shieldon)，提供一流的 Laravel 集成（[文档](https://terrylinooo.github.io/shieldon/)）。
- **JavaScript**：[shieldon.js](https://github.com/terrylinooo/shieldon.js)。
- **Go**：[shieldon.go](https://github.com/terrylinooo/shieldon.go)。

## 作者

由 **Terry Lin** 创建 — [terryl.in](https://terryl.in) · [Blog (简体中文)](https://terryl.in/zh-cn/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## 许可证

MIT。详见 [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE)。
