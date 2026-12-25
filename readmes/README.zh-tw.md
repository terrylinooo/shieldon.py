<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Build Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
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

這條檢測管線是直接寫在程式碼裡的。若要讓管理面板在執行期間重新排序、開關各個階段並加入元件，請改從設定建立防火牆（見下方「選擇儲存方式」）。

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

## 選擇儲存方式

除了在程式碼裡逐一建立每個儲存區，您也可以像 PHP 套件的 `config/shieldon.php` 那樣，在一份設定中指定所有資料的存放位置，再交給 `shieldon.config.build()` 依此建立儲存區、防火牆的各個組成部分，以及管理面板的選項。像快速開始那樣自行建立每個儲存區依然可行，可用來處理設定沒有涵蓋的部分。

| 鍵 | 值 | 說明 |
| --- | --- | --- |
| `database.driver` | `memory`、`sqlite`、`mysql`、`pgsql` | 規則、日誌、設定、邊緣狀態，以及管理面板的帳號、雙重驗證政策、頻率限制與（預設情況下）工作階段的存放位置。`memory` 把一切都留在行程內：僅適用於測試與展示，重新啟動後什麼都不會留下。未指定驅動程式時：有設定 `path` 就是 `sqlite`，否則為 `memory`。 |
| `database.path` | 一個檔案 | SQLite 檔案，以標準函式庫的 `sqlite3` 開啟；不存在時會自動建立，且僅限擁有者讀取。 |
| `database.connection` | 您的連線 | 一個 DB-API 2.0 連線，或一個不帶參數、會開啟連線的函式；`mysql` 與 `pgsql` 必須提供。`build()` 只會呼叫該函式一次，並在 `Setup` 的整個生命週期內沿用這條連線：它從不重新連線（例如遇到 MySQL 的 `wait_timeout` 之後），因此重新連線與連線池由您的應用程式負責。這條連線始終歸您管理：Shieldon 從不關閉它，而由函式開啟的那條連線就是 `setup.database.connection`。 |
| `database.prefix` | `shieldon_` | 資料表的前綴。 |
| `counters.driver` | `database`、`cache`、`memory` | 過濾器與驗證碼計數器的存放位置；預設為 `database`（搭配 `memory` 資料庫時為 `memory`）。`database` 指的是 `database.driver` 存放資料的地方，因此搭配 `memory` 時就在行程內。 |
| `counters.cache` | 您的快取 | 供 `cache` 驅動程式使用的 `Cache`（`shieldon.contracts.cache`），例如 Redis 轉接器。 |
| `panel.sessions.driver`、`panel.sessions.cache` | 同 `counters` | 管理面板工作階段的存放位置。 |
| `panel.secret_key`、`panel.path`、`panel.session_minutes`、`panel.secure_cookie`、`panel.cookie_name`、`panel.app_name`、`panel.locale`、`panel.logo_url` | | 管理面板的選項（`PanelOptions`，請參閱 [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)）。沒有密鑰時不會提供管理面板，但 `shieldon` 指令仍可正常使用。 |

設定由 `ShieldonConfig.from_mapping()`、`from_json()`、`from_file()` 與 `from_env()` 讀取，而環境變數 `SHIELDON_DB_DRIVER`、`SHIELDON_DB_PATH`、`SHIELDON_DB_PREFIX`、`SHIELDON_COUNTERS_DRIVER`、`SHIELDON_PANEL_SESSIONS_DRIVER`、`SHIELDON_PANEL_PATH`、`SHIELDON_PANEL_SECRET_KEY` 與 `SHIELDON_PANEL_SESSION_MINUTES` 會補上設定沒有指定的部分：設定中有的鍵優先於環境變數，環境變數又優先於預設值。不過，環境變數絕不會只描述另一個資料庫的一半：當設定指定了 `database.path`，就不採用 `SHIELDON_DB_DRIVER`；當設定指定了 `database.connection` 或 `sqlite` 以外的驅動程式，就不採用 `SHIELDON_DB_PATH`。`from_mapping()` 與 `from_file()` 預設會讀取行程的環境變數；自行組出完整設定的程式碼（包括測試）會傳入 `env={}`，避免零星的 `SHIELDON_*` 變數混進來。設定有誤時會拋出 `ConfigError`，指出出錯的鍵，以及值來自哪個環境變數，例如 `database.connection is required for driver mysql ... (database.driver from SHIELDON_DB_DRIVER)`。沒有任何全域狀態：`build()` 會回傳一個包含所有元件的 `Setup`，供您的應用程式掛載。

該用哪種驅動程式，取決於有多少行程與伺服器共用這個防火牆：

| 部署方式 | 資料庫 | 計數器 | 管理面板工作階段 |
| --- | --- | --- | --- |
| 單一行程（測試、展示） | `memory` | `memory` | `memory` |
| 單台伺服器上的多個行程（`gunicorn -w 4`） | `sqlite`、`mysql`、`pgsql` | `database` | `database` |
| 多台伺服器 | `mysql`、`pgsql` | `database`，或共用 Redis 上的 `cache` | `database`，或共用 Redis 上的 `cache` |

`memory` 以行程為單位：在 `gunicorn -w 4` 下，每個 Worker 都有自己的封鎖、計數器與管理面板工作階段，被其中一個 Worker 封鎖的訪客，換到下一個 Worker 就能進來。`sqlite` 是單一主機上的檔案：同一台主機上的行程可以共用，其他伺服器則無法存取。`database` 計數器是原子操作（每次計數只用一條 SQL 陳述式）。`cache` 計數器的讀取與寫入分成兩個步驟，與 PHP 套件的做法相同，因此同一時間的兩筆請求可能會少算一次：過濾器就會稍晚一點才觸發。選用它們是為了減輕資料庫的負擔，而不是為了精確。

使用 SQLite 檔案：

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

`shieldon.guard()` 是套用在 `shieldon.firewall()` 上的中介軟體 `Guard`，每次請求都會讀取管理面板「設定」頁面所儲存的內容：被要求驗證的訪客要封鎖多久（`bans.temporary_seconds`）、使用哪種驗證碼（`captcha.driver`，從您傳給 `build(captchas={"image": ImageCaptcha(...), "pow": ...})` 的驗證碼中選擇），以及封鎖頁面是否顯示原因與聯絡連結（`pages.*`）。若位於 Cloudflare、CloudFront、Google 的負載平衡器或 Azure Front Door 之後，請傳入 `build(trusted_edge=TrustedEdge.CLOUDFLARE)`：`shieldon.visitors()` 便會從邊緣服務的標頭讀取用戶端位址，並信任管理面板「邊緣防火牆」頁面所保存的邊緣 IP 範圍（存放在資料庫中，因此修改會在一分鐘內套用到每台伺服器）。其餘的部分，請排程以下工作來處理：

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

（或在您自己的排程工作中呼叫 `shieldon.prune()` 與 `shieldon.sync_edge()`。）當 `edge.sync_on_change` 開啟時，防火牆做出的永久封鎖也會在背景觸發一次邊緣同步；`shieldon.ban_alerts(channels)` 則會針對 `notifications.events` 所列的事件發出警示（請將它的 `listeners()` 註冊到您傳給 `build(events=...)` 的 `EventDispatcher`）。

`shieldon.firewall()` 會執行 PHP 套件的預設階段（IP 規則、已儲存的規則、受信任的爬蟲、誘捕陷阱、掃描器探測、User-Agent 與標頭規則、頻率過濾器），每個階段都依當下生效的設定建立，並依照管理面板「規則元件」頁面所儲存的順序與開關執行，包括在該頁面建立的元件。在管理面板儲存的變更，下一筆請求就會生效，而且適用於共用該資料庫的每個行程與伺服器，無需重新啟動：防火牆在每次請求時都會讀取儲存的設定（一次查詢，不使用快取；只要有任何元件開啟，就再多一次只針對那些資料列的查詢），並且只在階段有變動時才重新建立。

用 `stages` 選擇要使用的階段（依預設順序排列）：可以是 Shieldon 內建階段的 id，由 Shieldon 依設定建立（`"ip"`、`"rule_list"`、`"trusted_bots"`、`"honeypot"`、`"probes"`、`"user_agent"`、`"header"`、`"rdns"`、`"frequency"`、`"cookie"`、`"referer"`、`"multi_session"`、`"session_limit"`），也可以是您自己的階段類別，或是已經建立好的階段。您沒有列出的 Shieldon 內建階段仍會顯示在管理面板中，但處於關閉狀態。`factories` 依 id 建立階段，只在該階段開啟時才會從 `StageContext`（當下生效的設定、階段配置、各個儲存區）建立，也可以用來取代 Shieldon 內建階段的建立方式：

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

您手動建立的 `InspectionPipeline` 依然可用（`shieldon.firewall(pipeline)`，或像快速開始那樣使用 `Firewall(pipeline)`），適合進階用途：它會照原樣執行其中的階段，因此管理面板儲存的順序與開關對它不起作用。管理面板只有在一種情況下能察覺：當最後一次 `shieldon.firewall(pipeline)` 呼叫發生在提供管理面板的那個行程中時，其「系統」頁面會顯示警告（之後再呼叫 `shieldon.firewall()` 即可清除）。您自行建立的 `Firewall(...)`，或是在其他行程或 Worker 中呼叫的 `shieldon.firewall(pipeline)`，管理面板都無從得知：此時「系統」頁面只會說明儲存的階段可以建立、且由 `shieldon.firewall()` 執行，不會顯示警告。`shieldon.resolve_challenge()` 會重設最後一次 `shieldon.firewall()` 呼叫所執行之檢測管線的計數；若您自行建立 `Firewall`，請把您的檢測管線傳給它（`resolve_challenge(pipeline)`）。

同樣的設定也可以來自 JSON 檔案，或完全來自環境變數：

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

在您應用程式的連線上使用 MySQL（若用 PostgreSQL 則指定 `"pgsql"`）；驅動程式由您自行選擇（PyMySQL、mysqlclient、MySQL Connector、psycopg、psycopg2……），因為 Shieldon 沒有任何相依套件。JSON 無法存放連線，因此請以物件的形式提供：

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

計數器與管理面板的工作階段放在 Redis，其餘放在資料庫：`Cache` 只有四個方法，因此以 redis-py 實作的轉接器只需短短幾行：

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

`shieldon` 指令會讀取同一份設定（`--config FILE` 或環境變數）：`shieldon migrate --config /etc/myapp/shieldon.json` 會建立資料表，`shieldon admin create ada --config /etc/myapp/shieldon.json` 則會建立第一位 Owner。它無法開啟您的 MySQL 或 PostgreSQL 連線，因此使用這兩種資料庫時，請透過您自己的腳本執行，並傳入您應用程式所建立的設定：

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## 管理面板（預覽版）

Shieldon 管理面板（即 PHP 套件的 React 前端，已建置並打包在 wheel 中，因此不需要 Node）會以獨立的 ASGI 或 WSGI 應用程式在 `/shieldon` 底下執行。這個預覽版支援登入（先輸入密碼，啟用雙重驗證時再輸入 TOTP 驗證碼或復原碼），將工作階段保存在伺服器端，並以不透明的 Cookie 搭配 CSRF 權杖保護；在進行敏感變更前會再次要求輸入密碼（sudo 模式），限制猜測密碼與驗證碼的頻率，並提供「帳號」頁面：密碼、雙重驗證與復原碼。它也提供其他頁面：儀表板、規則、防火牆日誌、稽核日誌（保存在獨立的 `panel_audit` 資料表中）、使用者、設定，以及附有健康檢查的「系統」頁面，還有「邊緣防火牆」頁面（各供應商的測試與封鎖清單、邊緣網路的 IP 範圍）與「規則元件」頁面（檢測管線、其順序的檢查結果、請求測試器與探測測試器）。由 `shieldon.firewall()` 建立的防火牆會依照「規則元件」頁面儲存的內容執行各階段，因此儀表板與該頁面顯示的，就是防火牆實際執行的內容；沒有提供檢測管線的管理面板（`PanelOptions(pipeline=...)`，由 `build()` 設定）無從得知，其「系統」頁面也會如實說明。各頁面所做的每一項變更（規則、設定、標誌、使用者與雙重驗證政策、邊緣封鎖清單、IP 範圍與同步、檢測管線與元件）都會經由同一組 Core 操作寫入防火牆的儲存區，因此下一筆請求就會生效，並套用到共用該儲存區的每個行程。REST API 與 MCP 伺服器尚未移植到此版本。它的頁面談的是這個套件（它的設定、`ShieldonConfig`、它的類別與指令），而不是它所移植自的 PHP 套件。各開發階段請參閱 [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)。

從命令列建立第一位 Owner（管理面板沒有註冊頁面），寫入保存帳號的 SQLite 檔案：

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

接著把管理面板掛載在您的應用程式旁；從設定（見上方「選擇儲存方式」）取得的 `shieldon.asgi_panel()` 還會把防火牆的規則、日誌與設定提供給頁面顯示，並將稽核日誌保存在資料庫中：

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

`WsgiPanel` 是對應 WSGI 的版本。[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) 列出了所有選項、前端如何從 PHP 儲存庫複製並建置，以及有哪些差異。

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
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## 其他程式語言版本

- **PHP**：[Shieldon](https://github.com/terrylinooo/shieldon)，提供一流的 Laravel 整合（[文件](https://terrylinooo.github.io/shieldon/)）。
- **JavaScript**：[shieldon.js](https://github.com/terrylinooo/shieldon.js)。
- **Go**：[shieldon.go](https://github.com/terrylinooo/shieldon.go)。

## 作者

由 **Terry Lin** 開發 — [terryl.in](https://terryl.in) · [部落格（繁體中文）](https://terryl.in/zh-tw/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com/zh-tw/)

## 授權

MIT。請參閱 [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE)。
