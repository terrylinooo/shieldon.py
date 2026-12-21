# 安装

[全部文档](README.md)

本指南介绍如何在 Python Web 应用中安装 Shieldon：包括安装包、数据表、防火墙、中间件、代理之后的客户端地址以及定时清理，最后说明更新 Shieldon 之后需要做什么。关于在你所用框架中接入中间件，请参阅[中间件与框架](middleware.md)。

## 环境要求 {#requirements}

- Python 3.12 或更高版本。Shieldon **没有任何运行时依赖**：只使用标准库（SQLite 通过 `sqlite3`，HTTP 通过 `urllib`，图片验证码和滑块拼图通过一个内置的小型 PNG 编码器）。
- 一个用于存放已存储规则、日志和设置的数据库：可以是标准库自带的 SQLite，也可以是通过你自行安装的 DB-API 2.0 驱动（PyMySQL、mysqlclient、MySQL Connector、MariaDB Connector、psycopg、psycopg2 或 pg8000）连接的 MySQL、MariaDB 和 PostgreSQL。请参阅[存储](storage.md)。
- 一个由所有工作进程共享的计数器存储：数据库（`SqlCounterStore`），或者你自己的缓存，例如 Redis（`CacheCounterStore`）。
- 任何支持 WSGI（PEP 3333）或 ASGI 3 的框架，不使用框架也可以。
- Google reCAPTCHA 与 Cloudflare Turnstile 需要各自的密钥；三种自托管验证码只需要一个密钥（secret）。请参阅[验证码驱动](captcha.md)。

## 安装包 {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## 创建数据表 {#create-the-tables}

`SqlSchema(db).create()` 会创建尚不存在的数据表和索引。每条语句都是幂等的，因此可以在每次部署时放心运行；升级后再次运行，还会补上新版本带来的内容：

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

这些数据表名为 `shieldon_rules`、`shieldon_logs` 等；`Database` 的第二个参数可以更改表名前缀。它们与 PHP 包的数据表完全相同，因此 Python 应用和 PHP 应用可以共用同一个数据库。

> **请先创建数据表，再把中间件放到应用前面**。已存储的规则会在每次请求时读取。在数据表创建之前，以及数据库宕机期间，经过中间件的请求都会以错误失败，而不是未经检查就放行：防火墙采用故障关闭（fail-closed）策略。

## 构建防火墙 {#build-the-firewall}

在进程启动时，于你自己的模块中（下例为 `myapp/firewall.py`）一次性构建各个存储、阶段和 `Firewall`：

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

各阶段按你列出的顺序执行，首个得出裁决的阶段决定结果；完整顺序请参阅[工作原理](how-it-works.md#the-inspection-pipeline)，各阶段的选项请参阅[配置](configuration.md#the-stages)。与 PHP 包不同，这里没有任何功能是默认开启的：未设置限制的 `FrequencyFilter` 不会计数任何内容，因此请为它设置你需要的限制（5、60、1,000 和 5,000 是 PHP 包的默认值）。

`secrets.token_urlsafe(32)` 可以生成验证码密钥。请将它保存在配置或环境变量中，并在每台服务器上保持一致。

## 包装你的应用 {#wrap-your-application}

将中间件放在应用的最外层，使其在任何实际处理工作（会话、身份验证、数据库）之前运行：

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[中间件与框架](middleware.md)提供了各框架的接入示例，并说明中间件会如何响应被拦截或被质询的访客。

## 位于 CDN 或负载均衡器之后 {#behind-a-cdn-or-a-load-balancer}

在 CDN 或负载均衡器之后，连接来自代理，而不是访客。在告知 Shieldon 之前，所有访客都会显示为代理的地址：他们共用同一组计数器，几分钟的访问高峰就会让所有人都收到质询，而封禁会落在代理身上，进而波及每一位访客。请在把中间件放到应用前面之前，通过传给中间件的 `VisitorFactory` 完成这项设置：

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **位于边缘网络之后**：`VisitorFactory.for_edge()` 从边缘服务商的请求头中读取客户端地址，且仅在连接来自该边缘服务商公布的 IP 段时才会读取。如果边缘网络与应用之间还有你自己的负载均衡器，也要把它列出来（`proxies=[...]`）。请参阅[边缘网络之后的真实客户端 IP](edge-firewalls.md#the-real-client-ip-behind-an-edge)。
- **位于你自己的负载均衡器或反向代理之后**：在 `trusted_proxies` 中列出它们的地址；Shieldon 会从右向左遍历 `X-Forwarded-For`，跳过这些地址。
- **位于通过 Unix 套接字连接的 nginx 之后**（`gunicorn --bind unix:...`、`uvicorn --uds ...`）：服务器完全看不到客户端地址，每个请求都会抛出 `ValueError`。请让 nginx 传递客户端地址（`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`），并使用 `VisitorFactory(trust_unix_socket=True)`；仅当除了你的代理之外没有任何其他程序能访问该套接字时才可以这样做。

## 配置定时清理 {#schedule-the-clean-up}

过期的规则、旧日志和过期的计数器由定时任务删除，绝不会在请求期间删除。请在一台服务器上运行它，例如通过 cron 每天运行一次：

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

请参阅[封禁、允许与清理](actions.md#the-clean-up)。

## 更新 Shieldon 之后 {#after-updating-shieldon}

执行 `pip install --upgrade shieldon` 之后，请再运行一次 `SqlSchema(db).create()`（或交由部署流程运行）以创建新的数据表和索引，然后重启工作进程。[CHANGELOG.md](../../../CHANGELOG.md) 列出了各版本的变更。

## 另请参阅 {#see-also}

- [工作原理](how-it-works.md)：中间件如何处理每个请求。
- [配置](configuration.md)：各阶段的全部选项。
- [存储](storage.md)：MySQL、MariaDB 和 PostgreSQL。
