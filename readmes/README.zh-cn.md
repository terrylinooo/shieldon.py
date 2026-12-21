<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="构建状态"></a>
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

![Shieldon 防御层级：请求首先经过边缘防火墙（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF），已被封禁的客户端在此被丢弃；随后经过可选的、由 fail2ban 管理的服务器防火墙；再进入您 Python 应用中的 ASGI 或 WSGI 中间件，由其检测管道对每个请求作出放行、拒绝、验证码质询或排队的裁决。会过期的封禁保留在应用内部；永久封禁与手动封禁则会被推送至边缘。](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

每个请求都会在您的应用中依次经过一条由多个阶段组成的检测管道。规则依据请求本身的特征作出判断，过滤器则依据客户端的行为模式进行评估。第一个作出裁决的阶段即决定结果：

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

## 文档

完整文档位于
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/zh-cn/)。

- **快速开始：** [安装](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/installation.html)、[工作原理](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/how-it-works.html)、[配置](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/configuration.html)、[中间件与框架](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/middleware.html)。
- **防护功能：** [规则组件](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/rule-components.html)、[蜜罐](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/honeypot.html)、[扫描器探测](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/scanner-probes.html)、[封禁面向其他站点的请求](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/cross-site-bans.html)、[JavaScript Cookie](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/javascript-cookie.html)、[验证码驱动](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/captcha.html)。
- **运维：** [封禁、放行与清理](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/actions.html)、[存储](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/storage.html)、[告警通知](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/alerts.html)、[边缘防火墙](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/edge-firewalls.html)、[使用 fail2ban 在服务器端封禁](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/fail2ban.html)、[在多台服务器上运行](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/several-servers.html)、[已知限制](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/known-limitations.html)。
- **扩展：** [扩展开发](https://terrylinooo.github.io/shieldon.py/zh-cn/guide/extending.html)。
- **贡献者：** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) 说明了本移植版如何遵循 PHP 源码，以及每一处有意为之的差异；[CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) 列出了各版本的变更。

## 开发

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
```

## 其他编程语言版本

- **PHP**：[Shieldon](https://github.com/terrylinooo/shieldon)，提供一流的 Laravel 集成（[文档](https://terrylinooo.github.io/shieldon/)）。
- **JavaScript**：[shieldon.js](https://github.com/terrylinooo/shieldon.js)。
- **Go**：[shieldon.go](https://github.com/terrylinooo/shieldon.go)。

## 作者

由 **Terry Lin** 创建 — [terryl.in](https://terryl.in) · [Blog (简体中文)](https://terryl.in/zh-cn/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## 许可证

MIT。详见 [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE)。
