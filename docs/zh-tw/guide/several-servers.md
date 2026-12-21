# 在多台伺服器上執行

[所有文件](README.md)

只要共用下方所列的狀態，Shieldon 在單台伺服器上，以及在負載平衡器後方的多台應用程式伺服器、虛擬機器或容器上的執行方式完全一致；在每台伺服器上，也能以您伺服器所執行的任意數量工作程序與執行緒運作。本頁列出各項狀態的存放位置、哪些狀態必須共用、未共用時會發生什麼問題，以及如何在多台伺服器間執行排程工作與設定受信任代理。

## 簡要說明 {#in-short}

在負載平衡器後方，每台伺服器（以及同一台伺服器上的每個工作程序）都必須共用同一個存放規則、日誌與設定的資料庫、同一個計數器儲存區，以及相同的 CAPTCHA 金鑰。否則每個處理程序會各自獨立計數，用戶端只要將請求分散到不同處理程序，就能躲過頻率限制。排程工作（清理、邊緣同步）請只在一台伺服器上執行。

## 各項狀態的存放位置 {#what-state-lives-where}

| 狀態 | 存放位置 | 共用方式 |
|---|---|---|
| 規則（封鎖、允許、暫時封鎖及其升級嘗試次數） | 資料庫，`shieldon_rules`（`SqlRuleRepository`） | 共用資料庫 |
| 日誌（若有寫入） | 資料庫，`shieldon_logs`（`SqlLogRepository`） | 共用資料庫 |
| 執行期設定、管線順序與開關 | 資料庫，`shieldon_settings`（`SqlSettingsRepository`） | 共用資料庫；每個處理程序在建立各階段時讀取 |
| 邊緣同步狀態（上次執行、持有的項目） | 資料庫，`shieldon_edge_syncs`、`shieldon_edge_entries` | 共用資料庫 |
| 過濾器計數器（頻率、Cookie、Referer、多工作階段）、封鎖前累計的探測次數、工作階段上限配額池、已使用的 CAPTCHA 權杖、滑塊錯誤次數上限、受信任爬蟲的查詢配額與記住的結果、警示頻率限制 | 計數器儲存區（`SqlCounterStore` 或 `CacheCounterStore`） | 共用計數器儲存區 |
| rDNS 規則的 DNS 查詢結果 | 您交給 `CachedResolver` 的快取 | 無需共用：單機快取頂多重新查詢一次 |
| 工作階段 ID（多工作階段與工作階段上限過濾器依此計數） | 訪客的工作階段 Cookie，由您的 `session_id` 函式讀取 | 框架的工作階段簽章金鑰，每台伺服器皆相同 |
| CAPTCHA 權杖 | 訪客的表單，以驅動程式的 `secret` 簽章 | 每台伺服器使用相同的金鑰 |
| 滑塊背景圖片的縮放副本 | `cache_directory`，位於各伺服器自己的磁碟 | 無需共用：每台伺服器各自解碼一次圖片即可 |
| 誘捕陷阱檔案 | 您交給 `TrapFile` 的檔案，隨應用程式一起提交 | 部署流程：每台伺服器取得相同的檔案 |
| 邊緣網路範圍（若有更新） | 您交給 `EdgeRanges.load()` 的目錄 | 在每台伺服器上更新，或將該目錄放在共用儲存空間 |

圖片、工作量證明與滑塊 CAPTCHA 都不會在工作階段中保存任何資料：它們的權杖是針對訪客 IP 簽章，並在計數器儲存區中標記為已使用，因此只有在每台伺服器都擁有相同的 `secret` 與同一個計數器儲存區時，由某台伺服器核發的權杖才會被另一台伺服器接受。reCAPTCHA 與 Turnstile 則是向供應商驗證。

每個驗證頁面都需要花費 CPU 繪製 CAPTCHA：圖片 CAPTCHA 與滑塊以純 Python 繪製 PNG，每張需要數毫秒；工作量證明在伺服器端不花任何成本，運算成本在瀏覽器端。

## 必須共用的項目 {#what-must-be-shared}

- **所有伺服器共用一個資料庫。** 每次部署執行一次 `SqlSchema(db).create()`。
- **一個計數器儲存區**：使用同一個資料庫的 `SqlCounterStore`（具原子性），或搭配每台伺服器都能連線之快取（如 Redis）的 `CacheCounterStore`（採先讀後寫，同時競爭的請求可能會遺失計數）。處理程序內的儲存區（`InMemoryCounterStore`）只在單一工作程序內計數：若有四個工作程序，用戶端就能得到四倍的上限。
- **每台伺服器使用相同的 CAPTCHA 金鑰**，工作階段過濾器也需要相同的工作階段簽章金鑰。工作階段過濾器是依據訪客 Cookie 中的工作階段 ID 計數，從不依賴工作階段內存放的資料，因此它們需要的是共用計數器儲存區與一致的簽章金鑰，而非共用工作階段後端或黏性工作階段（sticky sessions）。

## 未共用時會發生什麼問題 {#what-breaks-when-it-is-not}

- **每個處理程序或每台伺服器各有一個計數器儲存區。** 每個都會各自獨立計數。攻擊者只要將請求分散到 N 個工作程序，就能在觸發過濾器前發送 N 倍上限的請求；在某處已使用過的 CAPTCHA 權杖，到另一處又會再被接受，而且每個都會各自消耗受信任爬蟲的查詢配額。
- **設定只在啟動時讀取一次。** 透過 `UpdateSettings` 儲存的變更會立即反映在做出變更的處理程序中（透過 `SettingsUpdated`），其他處理程序則要等到下次建立各階段時才會生效；請參閱[不重新啟動即可套用變更](configuration.md#applying-changes-without-a-restart)。
- **同時執行兩個邊緣同步。** 雖然最終狀態仍會收斂，但部分供應商會拒絕並行修改（Cloudflare 同一時間僅允許一個批次操作；AWS WAF 與 Azure 則會檢查鎖定權杖）。請只在一台伺服器上執行，或自行在外層加上鎖定。
- **每台伺服器使用不同的 CAPTCHA 金鑰。** 在某台伺服器簽章的權杖，送到另一台伺服器會被拒絕，訪客會看到「the check failed」。

## 排程任務 {#scheduling}

請在一台伺服器上，透過 cron、systemd timer 或您工作佇列的排程器執行排程工作：

| 工作 | 頻率 |
|---|---|
| `PruneExpired(...)(log_days=30)` 與 `counters.prune()` | 每天。請參閱[清理](actions.md#the-clean-up)。 |
| 邊緣同步（`EdgeSync.run()` 或 `SyncEdge`） | 每幾分鐘一次。請參閱[邊緣防火牆](edge-firewalls.md#setting-it-up)。 |
| `alerts.flush()`（搭配頻率限制時） | 每個頻率限制時段至少一次。請參閱[警示](alerts.md#how-alerts-are-sent)。 |
| 更新邊緣網路範圍（`EdgeRanges.write()`） | 每週一次，在每台伺服器上執行，或寫入共用儲存空間。 |

## 負載平衡器與邊緣服務後方的受信任代理 {#trusted-proxies-behind-a-load-balancer-and-an-edge}

必須確保用戶端的位址能正確穿過每一個跳點：

- **僅位於負載平衡器後方。** 在 `VisitorFactory(trusted_proxies=[...])` 中列出負載平衡器的位址或子網路。
- **邊緣服務（Cloudflare、CloudFront、Google、Azure Front Door）位於負載平衡器前方。** 使用 `VisitorFactory.for_edge(edge, proxies=[...])`，並在 `proxies` 中列出負載平衡器的子網路：Shieldon 便會同時信任該邊緣服務的範圍與您的負載平衡器，並從右側依序越過這兩層解析 `X-Forwarded-For`。請參閱[邊緣防火牆](edge-firewalls.md#the-real-client-ip-behind-an-edge)。
- 也請為應用程式的其餘部分設定框架的代理處理，並限制伺服器只能透過負載平衡器連線，否則用戶端就能直接連上伺服器，並在標頭中填入任何它想要的位址。
- 將各台伺服器、負載平衡器與 NAT 閘道器的位址列入 IP 允許清單與邊緣同步的 `never_block`，確保它們絕不會遭到封鎖或被推送到邊緣防火牆。

## 延伸閱讀 {#see-also}

- [安裝](installation.md)。
- [儲存區](storage.md)。
