# 安裝

[所有文件](README.md)

本指南說明如何在 Python 網頁應用程式中安裝 Shieldon：包括套件、資料表、防火牆、中介軟體、位於代理伺服器後方時取得用戶端位址，以及排程清理。最後說明更新 Shieldon 之後該做的事。關於您所用框架的中介軟體，請參閱[中介軟體與框架](middleware.md)。

## 系統需求 {#requirements}

- Python 3.12 或更新版本。Shieldon **沒有任何執行期相依套件**：只使用標準函式庫（透過 `sqlite3` 使用 SQLite、透過 `urllib` 處理 HTTP，圖形驗證碼與滑塊拼圖則透過一個小型的內建 PNG 編碼器）。
- 一個用來存放已儲存規則、日誌與設定的資料庫：可以是標準函式庫內建的 SQLite，或是透過您自行安裝的 DB-API 2.0 驅動程式（PyMySQL、mysqlclient、MySQL Connector、MariaDB Connector、psycopg、psycopg2 或 pg8000）連線的 MySQL、MariaDB 與 PostgreSQL。請參閱[儲存](storage.md)。
- 一個所有 worker 共用的計數器儲存：可以是資料庫（`SqlCounterStore`），或是您自己的快取，例如 Redis（`CacheCounterStore`）。
- 任何支援 WSGI（PEP 3333）或 ASGI 3 的框架，或不使用框架。
- Google reCAPTCHA 與 Cloudflare Turnstile 需要各自的金鑰；三種自行託管的驗證碼只需要一組密鑰。請參閱[驗證碼驅動程式](captcha.md)。

## 安裝套件 {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## 建立資料表 {#create-the-tables}

`SqlSchema(db).create()` 會建立尚未存在的資料表與索引。每一道陳述式都是冪等的，因此可以安心地在每次部署時執行；升級後再執行一次，也會加入新版本帶來的內容：

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

資料表的名稱為 `shieldon_rules`、`shieldon_logs` 等；`Database` 的第二個引數可以變更前綴。這些資料表與 PHP 套件的資料表相同，因此 Python 應用程式與 PHP 應用程式可以共用同一個資料庫。

> **請先建立資料表，再將中介軟體放在應用程式前方。** 每一筆請求都會讀取已儲存的規則。在資料表建立之前，以及資料庫無法連線的任何時候，經過中介軟體的請求都會以錯誤結束，而不會在未經檢查的情況下放行：防火牆採取安全失敗（fail-closed）模式。

## 建構防火牆 {#build-the-firewall}

在處理程序啟動時，於您自己的模組（下例為 `myapp/firewall.py`）中建構一次儲存、各個階段與 `Firewall`：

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

各個階段會依照您列出的順序執行，第一個做出判定的階段即決定結果；完整順序請參閱[運作原理](how-it-works.md#the-inspection-pipeline)，各階段的選項請參閱[設定](configuration.md#the-stages)。與 PHP 套件不同的是，這裡沒有任何預設開啟的功能：沒有設定限制的 `FrequencyFilter` 不會計算任何東西，因此請給它您想要的限制（5、60、1,000 與 5,000 是 PHP 套件的預設值）。

`secrets.token_urlsafe(32)` 可以產生驗證碼密鑰。請將它保存在設定檔或環境變數中，並在每台伺服器上使用相同的值。

## 包裝您的應用程式 {#wrap-your-application}

將中介軟體放在應用程式的最外層，讓它在任何實際處理工作的元件（Session、身分驗證、資料庫）之前執行：

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

[中介軟體與框架](middleware.md)提供每種框架的整合範例，並說明中介軟體會如何回應遭攔截或收到驗證挑戰的訪客。

## 位於 CDN 或負載平衡器後方 {#behind-a-cdn-or-a-load-balancer}

位於 CDN 或負載平衡器後方時，連線來自代理伺服器，而不是訪客。在您告知 Shieldon 之前，每位訪客都會帶著代理伺服器的位址：所有人共用同一組計數器，短短幾分鐘的忙碌就會讓每個人都收到驗證挑戰，而封鎖會落在代理伺服器上，連帶封鎖所有訪客。請在將中介軟體放到應用程式前方之前，透過您傳給它的 `VisitorFactory` 完成這項設定：

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **位於邊緣服務後方時**，`VisitorFactory.for_edge()` 會從邊緣節點的標頭讀取用戶端位址，而且只在連線來自該邊緣服務公布的 IP 範圍時才會這麼做。若邊緣服務與應用程式之間還有您自己的負載平衡器，也請將它列出（`proxies=[...]`）。請參閱[位於邊緣服務後方時的用戶端真實 IP](edge-firewalls.md#the-real-client-ip-behind-an-edge)。
- **位於您自己的負載平衡器或反向代理後方時**，請將其位址列在 `trusted_proxies` 中；Shieldon 會從右側開始逐一略過這些位址來解析 `X-Forwarded-For`。
- **位於透過 Unix socket 連線的 nginx 後方時**（`gunicorn --bind unix:...`、`uvicorn --uds ...`），伺服器完全看不到用戶端位址，每一筆請求都會引發 `ValueError`。請讓 nginx 傳送用戶端位址（`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`），並使用 `VisitorFactory(trust_unix_socket=True)`；但僅限於除了您的代理伺服器之外沒有其他程式能存取該 socket 的情況。

## 排程清理 {#schedule-the-clean-up}

過期的規則、舊的日誌與過期的計數器是由排程工作刪除，絕不會在處理請求時進行。請在一台伺服器上執行，例如每天透過 cron 執行：

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

請參閱[封鎖、允許與清理](actions.md#the-clean-up)。

## 更新 Shieldon 之後 {#after-updating-shieldon}

執行 `pip install --upgrade shieldon` 之後，請再執行一次 `SqlSchema(db).create()`（或交由您的部署流程執行）以建立新的資料表與索引，然後重新啟動 worker。[CHANGELOG.md](../../../CHANGELOG.md) 列出每個版本的變更內容。

## 延伸閱讀 {#see-also}

- [運作原理](how-it-works.md)：中介軟體如何處理每一筆請求。
- [設定](configuration.md)：各個階段的所有選項。
- [儲存](storage.md)：MySQL、MariaDB 與 PostgreSQL。
