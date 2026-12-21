<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Build Status"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Latest Version"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Python Version"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <strong>繁體中文</strong> ·
  <a href="README.zh-cn.md">简体中文</a> ·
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

專為 Python 打造的網頁應用程式防火牆，提供適用於任何框架的 ASGI 與 WSGI 中介軟體：這是 [Shieldon](https://github.com/terrylinooo/shieldon) 3.x Core 的移植版本。

Shieldon 會在您的應用程式處理之前檢查每一筆請求。它能拒絕您不希望存取的 IP 位址與爬蟲、透過 DNS 驗證搜尋引擎身分、統計每個用戶端的瀏覽速度與異常程度，並對看似腳本程式的訪客顯示驗證碼。通過驗證的訪客可以繼續瀏覽；持續高頻攻擊的腳本則可被永久封鎖，而永久封鎖可以推送至 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF，讓用戶端在抵達您的伺服器之前就被丟棄。

它只需要標準函式庫（透過 `sqlite3` 使用 SQLite、透過 `urllib` 發送 HTTP 請求、透過小型的內建 PNG 編碼器產生圖形驗證碼），具備型別標註（`py.typed`，並以 `mypy --strict` 檢查），且在 Python 3.12、3.13 與 3.14 上達到 100% 的行覆蓋率。它沿用 PHP 套件的偵測規則、預設值、儲存的資料表與資料格式，因此 Python 應用程式與 PHP 應用程式可以共用同一個資料庫。

## 防禦機制

![Shieldon 防禦層架構：請求先經過邊緣防火牆（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF）丟棄已被封鎖的用戶端，接著是可選配、由 fail2ban 執行的伺服器防火牆，再進入您 Python 應用程式中的 ASGI 或 WSGI 中介軟體，由其檢測管線對每一筆請求做出允許、拒絕、以驗證碼驗證或排隊的判定。會過期的封鎖留在應用程式內；永久封鎖與手動封鎖則會推送至邊緣。](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

每一筆請求都會在您的應用程式內依序通過由多個階段組成的檢測管線。規則依據請求的外觀進行判斷，過濾器則依據用戶端的行為進行判斷。第一個做出判定的階段即決定結果：

| 判定 | 訪客會得到 |
|---|---|
| allow | 您的應用程式。 |
| deny | 403 頁面。 |
| challenge | 附有驗證碼的 403 頁面。通過驗證即可解除暫時封鎖，並將訪客帶回原本要求的頁面。 |
| queue | 顯示網站忙碌中的 503 頁面。 |

可疑的用戶端會收到驗證碼與暫時封鎖；持續違規者可被永久封鎖，而永久封鎖可以推送至您的邊緣防火牆。若您在前端沒有邊緣防護的單台伺服器上執行，可改用 [fail2ban](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/fail2ban.html) 在伺服器自身的防火牆層將其丟棄。詳情請參閱[運作原理](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/how-it-works.html)。

## 功能特色

- **[規則](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/how-it-works.html#rules)**：IP 允許與拒絕名單、已儲存的封鎖紀錄、User-Agent、標頭與反向 DNS。
- **[受信任的爬蟲](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/how-it-works.html#rules)**：透過 DNS 驗證 Google、Bing 等爬蟲；冒充者一律拒絕。
- **[行為過濾器](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/how-it-works.html#filters)**：請求頻率、[JavaScript Cookie](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/javascript-cookie.html)、Referer、單一用戶端的工作階段數量與線上訪客人數。
- **[驗證碼](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/captcha.html)**：無需第三方服務的圖形驗證碼、工作量證明（Proof of Work）或滑塊拼圖，亦支援 reCAPTCHA 與 Turnstile。
- **[誘捕陷阱](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/honeypot.html)**：隱藏於 JavaScript 中的誘餌網址，會封鎖前來請求的掃描器。
- **[掃描器探測](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/scanner-probes.html)**：拒絕對 `/.env`、`/wp-login.php` 等掃描器常試探路徑的請求，並封鎖持續嘗試的掃描器。
- **[規則元件](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/rule-components.html)**：在執行期間重新排序與開關各個階段（由順序檢查器把關），並可從資料建立規則。
- **[邊緣防火牆](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/edge-firewalls.html)**：無需任何雲端 SDK，即可將永久封鎖推送至 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF。
- **[警示通知](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/alerts.html)**：支援 Slack、Discord 與 Telegram，並具備防洗版保護機制。
- **[執行期設定與操作](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/actions.html)**：封鎖、解除封鎖、允許、清理，以及調整限制，皆無需重新部署。
- **[中介軟體](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/middleware.html)**：一個 ASGI 與一個 WSGI 中介軟體，並提供 Django、Flask、FastAPI、Starlette、Litestar、Quart、Falcon、Pyramid、Bottle、Sanic 與 aiohttp 的使用範例。
- **[在多台伺服器上執行](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/several-servers.html)**：透過您安裝的 DB-API 驅動程式使用 SQLite、MySQL、MariaDB 或 PostgreSQL，由所有伺服器與 Worker 共用。

## 安裝

```bash
pip install shieldon
# or
uv add shieldon
```

需要 Python 3.12 或更新版本，且沒有任何執行期相依套件。請參閱[安裝](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/installation.html)。

## 快速開始

用中介軟體包裝您的應用程式。若是 ASGI 應用程式（FastAPI、Starlette、Litestar、Quart、Django 的 ASGI handler 等）：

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

若是 WSGI 應用程式（Flask、Django 的 WSGI handler、Pyramid、Bottle、Falcon 等），請改用 `WsgiMiddleware` 包裝，取代上面的最後一行：

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

若位於 CDN 或負載平衡器之後，請先告訴 Shieldon，否則每位訪客看起來都會是代理的位址，代理本身也會因此被封鎖：

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

在其中一台伺服器上排程清理工作（過期的規則、舊日誌、過期的計數器），例如每天從 cron 執行：

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[安裝](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/installation.html)會帶您走過完整的設定流程，[中介軟體與框架](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/middleware.html)則為每個框架提供使用範例。

## 文件

完整文件請見 [terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/zh-tw/)。

- **入門：**[安裝](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/installation.html)、[運作原理](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/how-it-works.html)、[設定](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/configuration.html)、[中介軟體與框架](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/middleware.html)。
- **防護：**[規則元件](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/rule-components.html)、[誘捕陷阱](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/honeypot.html)、[掃描器探測](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/scanner-probes.html)、[封鎖為其他網站發出的請求](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/cross-site-bans.html)、[JavaScript Cookie](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/javascript-cookie.html)、[驗證碼驅動程式](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/captcha.html)。
- **維運：**[封鎖、允許與清理](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/actions.html)、[儲存區](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/storage.html)、[警示通知](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/alerts.html)、[邊緣防火牆](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/edge-firewalls.html)、[使用 fail2ban 在伺服器上封鎖](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/fail2ban.html)、[在多台伺服器上執行](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/several-servers.html)、[已知限制](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/known-limitations.html)。
- **擴充：**[擴充功能](https://terrylinooo.github.io/shieldon.py/zh-tw/guide/extending.html)。
- **貢獻者：**[PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) 說明此移植版本如何對應 PHP 原始碼，以及每一項刻意的差異；[CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) 列出每個版本的變更。

## 開發

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
```

## 其他程式語言版本

- **PHP**：[Shieldon](https://github.com/terrylinooo/shieldon)，提供一流的 Laravel 整合（[文件](https://terrylinooo.github.io/shieldon/)）。
- **JavaScript**：[shieldon.js](https://github.com/terrylinooo/shieldon.js)。
- **Go**：[shieldon.go](https://github.com/terrylinooo/shieldon.go)。

## 作者

由 **Terry Lin** 開發 — [terryl.in](https://terryl.in) · [部落格（繁體中文）](https://terryl.in/zh-tw/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com/zh-tw/)

## 授權

MIT。請參閱 [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE)。
