# Shieldon for Python 說明文件

本文件說明如何安裝、設定與執行 Shieldon for Python。這是一套適用於任何 Python 網頁應用程式的網頁應用程式防火牆，並提供 ASGI 與 WSGI 中介軟體。建議先閱讀[安裝](installation.md)與[運作原理](how-it-works.md)，其餘頁面可依任意順序閱讀。專案首頁請見 [README](../../../README.md)。

本套件移植自 PHP 套件 [Shieldon](https://github.com/terrylinooo/shieldon) 3.x Core，偵測規則、預設值、儲存的資料表與資料格式皆與其相同。PHP 套件中屬於 Laravel 的頁面（管理面板、REST API、MCP 伺服器、Artisan 指令）在 Python 版本中沒有對應功能：在這裡，您會以程式碼組裝防火牆，並在執行期間透過[動作](actions.md)與[執行期設定](configuration.md#run-time-settings)進行調整。

## 快速開始 {#getting-started}

| 文件 | 涵蓋內容 |
|---|---|
| [安裝](installation.md) | 系統需求、套件、資料表、建構防火牆、位於 CDN 或負載平衡器後方時取得用戶端位址、排程清理、更新 Shieldon。 |
| [運作原理](how-it-works.md) | 專有名詞、防禦層級、檢測管線、判定結果、規則、過濾器與封鎖。 |
| [設定](configuration.md) | 各個階段的選項、執行期設定，以及訪客看到的頁面。 |
| [中介軟體與框架](middleware.md) | ASGI 與 WSGI 中介軟體的回應內容，以及 Django、Flask、FastAPI、Starlette、Litestar、Quart、Falcon、Pyramid、Bottle、Sanic 與 aiohttp 的整合範例。 |

## 防護機制 {#protection}

| 文件 | 涵蓋內容 |
|---|---|
| [規則元件](rule-components.md) | 階段的排序與開關、順序檢查、以資料建構的元件、試行請求。 |
| [誘捕陷阱](honeypot.md) | 隱藏在 JavaScript 中的誘餌網址，會封鎖任何請求它的用戶端。 |
| [掃描器探測](scanner-probes.md) | 拒絕弱點掃描器嘗試的路徑，並封鎖持續嘗試的用戶端。 |
| [封鎖為其他網站發出的請求](cross-site-bans.md) | 為什麼瀏覽器為其他網站發出的請求預設不會被封鎖，以及開啟封鎖的開關。 |
| [JavaScript Cookie](javascript-cookie.md) | 對不執行 JavaScript 的用戶端發出驗證挑戰，同時讓 AJAX 與 API 用戶端維持正常運作。 |
| [驗證碼驅動程式](captcha.md) | 圖形驗證碼、工作量證明、滑塊拼圖、reCAPTCHA 與 Turnstile：各自能證明什麼、需要付出什麼代價。 |

## 維運管理 {#operations}

| 文件 | 涵蓋內容 |
|---|---|
| [封鎖、允許與清理](actions.md) | 從您的程式碼封鎖與允許位址，以及清除已過期的資料。 |
| [儲存區](storage.md) | 使用 SQLite、MySQL、MariaDB 或 PostgreSQL 的 SQL 儲存區、計數器儲存區，以及資料表。 |
| [警示通知](alerts.md) | 透過 Slack、Discord 與 Telegram 發送封鎖警示，以及防洗版保護機制。 |
| [邊緣防火牆](edge-firewalls.md) | 將永久封鎖推送至 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF，以及在邊緣服務後方讀取用戶端位址。 |
| [使用 fail2ban 在伺服器上封鎖](fail2ban.md) | 在訪客直接連線的單一伺服器上丟棄已封鎖的位址。 |
| [在多台伺服器上執行](several-servers.md) | 各項狀態存放在哪裡，以及所有伺服器必須共用哪些資源。 |
| [已知限制](known-limitations.md) | 需要了解的取捨。 |

## 擴充 {#extending}

| 文件 | 涵蓋內容 |
|---|---|
| [擴充功能](extending.md) | 自訂階段、驗證碼驅動程式、儲存區與設定。 |

## 給貢獻者 {#for-contributors}

[PORTING.md](../../../PORTING.md) 說明本移植版本如何追隨 PHP 原始碼，並列出每一項刻意的差異。[CHANGELOG.md](../../../CHANGELOG.md) 列出每個版本的變更內容。
