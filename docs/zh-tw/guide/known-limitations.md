# 已知限制

[所有文件](README.md)

在依賴 Shieldon for Python 之前，您應該先了解它不支援哪些行為，以及哪些設計採取了權衡取捨。

- **封鎖以單一位址為單位，計數則以網段為單位。** 暫時封鎖與升級機制是針對單一 IP 位址生效，而過濾器則以 `/64` 網段計算 IPv6 用戶端（`ipv6_prefix`）。在同一個 `/64` 網段內輪換位址的用戶端會因為共用計數而立即再次觸發過濾器，但每個新位址都會拿到各自的封鎖。若改為以網段為單位封鎖，將會連帶封鎖共用該網段的所有人，而且對 `/64` 套用永久封鎖過於粗糙，不適合當作預設行為。
- **防火牆採用失效關閉（fail-closed）設計。** 若資料庫無法連線，經過中介層的請求將會直接失敗，而不會未經檢查就放行（請參閱[安裝](installation.md#create-the-tables)）。
- **核心是同步式的。** 儲存區與 DNS 查詢都會阻塞。ASGI 中介層會在工作執行緒中執行防火牆（`asyncio.to_thread`），因此事件迴圈（event loop）永遠不必等待，但每個請求在受檢查期間都會佔用預設 executor 的一條執行緒。
- **DNS 查詢會阻塞工作程序。** 受信任爬蟲規則與 rDNS 規則在解析器回應前會阻塞一條執行緒。受信任爬蟲會限制查詢次數；請將解析器的逾時時間設短（例如在 `/etc/resolv.conf` 中設定 `options timeout:1 attempts:1`，或使用本機快取解析器），並為 `RdnsRule` 提供一個 `CachedResolver`。
- **MySQL 的 upsert 語法使用 `VALUES(column)`**，此語法自 MySQL 8.0.20 起已標記為過時（deprecated），但目前仍受支援，因此 MariaDB 與 MySQL 5.7 都能繼續正常運作。
- **沒有管理面板、REST API 或 MCP 伺服器。** 這些屬於 PHP 套件的 Laravel 整合。Python 移植版提供了它們所依賴的動作、查詢與檢查（`BanIp`、`UpdateSettings`、`ArrangePipeline`、`OrderJudge`、`PipelineTrial`、`Dashboard`），讓您打造自己的管理頁面。
- **驗證表單沒有頻率限制。** 中介層無法像 PHP 套件的路由那樣在 `/shieldon/challenge` 前加上頻率限制；請在您的代理伺服器上設定（請參閱 [CAPTCHA 驅動程式](captcha.md#the-challenge-form)）。
- **元件**無法讀取查詢字串（query string）或請求主體（body），因為 `Visitor` 兩者都不保存。
- **Shieldon 絕不會修改伺服器本身的防火牆。** 您的網頁應用程式不應以 root 權限執行，因此設計上不會去異動 nftables 與 iptables。若要在 Python 執行前就將已封鎖的用戶端攔截下來，請使用[邊緣防火牆](edge-firewalls.md)，或在訪客直接連線的單台伺服器上使用 [fail2ban](fail2ban.md)。

## 延伸閱讀 {#see-also}

- [PORTING.md](../../../PORTING.md)：與 PHP 套件之間的每一項刻意差異。
- [CHANGELOG.md](../../../CHANGELOG.md)。
