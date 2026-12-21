# 邊緣防火牆

[所有文件](README.md)

Shieldon 負責決定誰該被封鎖；邊緣防火牆（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF）則能在這些用戶端抵達伺服器前就將其攔截。本頁說明哪些項目會被推送、哪些絕不會被推送、如何設定同步、各家供應商的設定步驟與限制，以及如何在邊緣服務後方讀取用戶端的真實位址。

- [會推送哪些項目](#what-is-pushed)
- [不會推送哪些項目](#what-is-never-pushed)
- [同步的運作方式](#how-the-sync-works)
- [設定方式](#setting-it-up)
- [供應商](#providers)
- [邊緣防火牆後方的真實用戶端 IP](#the-real-client-ip-behind-an-edge)

## 會推送哪些項目 {#what-is-pushed}

- **永久封鎖與手動封鎖**：所有手動封鎖（無論是否設有到期時間）、由暫時封鎖升級而成的永久封鎖，以及階段所要求的無期限封鎖（[誘捕陷阱](honeypot.md)與[掃描器探測](scanner-probes.md)以 `ban_seconds=None` 觸發的封鎖）。階段所要求但帶有到期時間的封鎖不會被推送：這類封鎖會造成邊緣清單頻繁變動，並可能將手動封鎖擠出上限之外。
- **暫時封鎖留在應用程式內。** 防火牆會對這些訪客要求驗證，只要解開 CAPTCHA 就能解除封鎖；如果在邊緣層就直接丟棄連線，用戶端將永遠無法做到這一點。
- **手動封鎖優先，其次為最新封鎖，最多推送至上限為止**（`max_entries`，預設 1,000 筆），確保自動封鎖絕不會取代手動封鎖的位置。超過上限的較舊封鎖仍會保留在防火牆中，繼續拒絕該用戶端。請將此上限控制在供應商允許的限制內（參閱各[供應商](#providers)說明）。

`DesiredBlocklist.pushes(rule)` 就是判斷依據：它會告訴您某條已儲存的規則是否屬於同步會推送的項目。

## 不會推送哪些項目 {#what-is-never-pushed}

當項目與以下任何位址重疊時，絕不會被推送：

- 特殊用途網段：私有網路（private）、迴環位址（loopback）、鏈路本地（link-local）、CGNAT、文件範例、基準測試、多播（multicast）及保留位址空間；
- `never_block`：您列出的位址與網段，例如伺服器本身的位址、負載平衡器與辦公室網路；
- `allowed`：您的 `IpRule` 所使用的 IP 允許清單；
- 經 `TrustedBotRule` 驗證通過的爬蟲（當您將它的 `is_verified` 作為 `is_trusted_bot` 傳入時）。

## 同步的運作方式 {#how-the-sync-works}

每次執行都會讀取供應商的現有清單，與應存在的封鎖項目比對後套用差異（先移除、再新增），因此解除封鎖與過期的項目會從清單移除，而先前失敗的執行、供應商異常或人工修改都會在下一次執行時自動修正。Shieldon 會移除任何非由它寫入的項目，因此**請為 Shieldon 建立專用的獨立清單**，並由單一 WAF 規則套用封鎖。不需要安裝任何雲端 SDK：所有供應商都透過標準函式庫的 HTTP 用戶端溝通，AWS 請求以 Signature Version 4 簽署，Google 的服務帳戶金鑰則使用內建的 RSA 簽章器。這些工作完全不會在請求處理路徑上執行，因此即使邊緣服務發生中斷，也絕不會拖慢您的網站。

## 設定方式 {#setting-it-up}

請在一台伺服器上以 cron 執行同步（例如每五分鐘一次），並使用與應用程式相同的規則儲存區：

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` 會為每組設定完整的供應商建立實例，設定為空或缺少的則略過。已設定但格式錯誤的供應商會被略過並回報（以一個指明出錯設定鍵的 `InvalidEdgeSetting`，回報給它的 `report` callable 或 `shieldon.edge` logger），其他供應商仍會正常同步。各供應商的設定鍵列於[供應商](#providers)章節。
- `run()` 絕不會因某個供應商而拋出例外：每個結果都會說明變更內容（`added`、`removed`、`held`、`excluded`、`over_cap`），失敗時也會說明原因（`error`），其中的憑證會被遮蔽；`summary()` 則輸出一行摘要。
- 每份清單同一時間只執行一個同步：若兩台伺服器可能同時執行，請自行持有一個鎖定。
- 若希望封鎖比下一次排程更早出現在邊緣，也可以在封鎖後執行同步，但請從執行緒或您的工作佇列執行，切勿在請求中執行。

### 保留每次執行的紀錄 {#keeping-each-run}

`SyncEdge` 會執行相同的 `EdgeSync`，並將每次執行的紀錄保存在 `EdgeStateRepository`（`SqlEdgeStateRepository`）中，可供您自建的健康檢查或管理頁面使用；它會派送 `EdgeSynced` 事件：

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

模擬執行（dry run）不會變更任何東西，也不會留下紀錄。執行期設定 `edge.drivers`、`edge.max_entries`、`edge.never_block`、`edge.dry_run`、`edge.skip_trusted_bots` 與 `edge.providers.<provider>.<field>`（即下方各欄位，憑證會加密保存；參閱[設定](configuration.md#credentials)）保存的是相同的選項，方便您讓管理員修改這些設定。

## 供應商 {#providers}

供應商名稱為 `cloudflare`、`aws`、`google` 與 `azure`。以下各節說明所需權限最少的設定方式、`EdgeProviders.from_settings()` 讀取的設定，以及 `max_entries` 應遵守的上限。

### Cloudflare {#cloudflare}

使用一個帳戶層級的 **IP 清單（IP list）**，並於每個需要攔截用戶端的網域（Zone）中建立一條 **WAF 自訂規則**。

1. 在帳戶中建立一個 IP 類型的自訂清單（Manage Account > Configurations > Lists），例如命名為 `shieldon_bans`。請勿將它用於其他用途：同步會移除所有非 Shieldon 寫入的項目。
2. 在網域中新增一條 WAF 自訂規則，運算式為 `ip.src in $shieldon_bans`，動作設為 Block（[在運算式中使用清單](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)）。
3. 建立一個僅具備該帳戶 **Account Filter Lists Edit** 單一權限的 API Token。
4. 設定 `cloudflare_api_token`、`cloudflare_account_id` 與 `cloudflare_list_id`（兩個 ID 皆為 32 位十六進位字元；List ID 可在儀表板清單頁面的網址中找到）。

限制（[自訂清單](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)）：

- IP 清單接受 /8 到 /32 的 IPv4 位址與網段，以及 /12 到 /128 的 IPv6 位址與網段；範圍更寬的網段會被拒絕。
- 所有自訂清單合計的項目上限：Free、Pro 與 Business 方案為 10,000 筆，Enterprise 為 500,000 筆；Free 方案僅限 1 個自訂清單。請將 `max_entries` 設為低於「方案上限減去其他清單已使用數量」。
- 每 12 小時最多 1,000,000 次項目變更，以及最多 30,000 次修改項目的 API 請求。每個批次為一個請求；使用預設的 1,000 筆批次並每五分鐘執行一次時，兩項限制都遠遠不會觸及。

### AWS WAF {#aws-waf}

使用兩個 **IP 集合（IP sets）**，一個為 `IPV4`，一個為 `IPV6`（每個 IP 集合只能存放單一種位址版本），並由 Web ACL 封鎖規則中的 IP set reference statement 參照。單一供應商會同時管理這兩個集合；若只提供其中一個集合，另一種 IP 版本的封鎖將被略過並標記為不支援。

1. 在 Web ACL 所屬的 Region 中建立這兩個空的 IP 集合（若用於 CloudFront，請在 `us-east-1` 使用範圍 `CLOUDFRONT`），例如 `shieldon-v4`（IPv4）與 `shieldon-v6`（IPv6）。請勿將它們用於其他用途。
2. 在 Web ACL 中新增一條規則：針對每個集合設定「IP set」比對條件，動作設為 Block（或使用一條以 OR 條件涵蓋兩者的規則）。
3. 為同步作業建立一個僅具備以下政策（Policy）的 IAM 身分（兩個 ARN 可在各自 IP 集合的頁面找到）：

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   當 `aws_scope` 為 `CLOUDFRONT` 時，集合屬於全域範圍，因此 ARN 格式為 `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`。
4. 設定 `aws_access_key_id`、`aws_secret_access_key`、`aws_region`、`aws_ipv4_set_name` 與 `aws_ipv4_set_id`、`aws_ipv6_set_name` 與 `aws_ipv6_set_id`，以及 `aws_scope`（`REGIONAL` 為預設值，或 `CLOUDFRONT`）。若使用暫時性憑證，請一併設定 `aws_session_token`；由於暫時性憑證會過期，執行同步的環境必須負責更新它們。

支援商業區域與 GovCloud（`us-gov-*`）區域；中國區域（`cn-*`）與隔離區域（`*-iso*-*`）會被視為 `aws_region` 設定錯誤而遭拒絕。位址會以 CIDR 表示法（`192.0.2.44/32`）送出。

限制（[AWS WAF 配額](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)）：每個 IP 集合固定最多容納 10,000 個 CIDR 表示法位址（供應商會拒絕寫入超過此數量的項目，因此請將 `max_entries` 保持在每種 IP 版本 10,000 筆以內）；每個帳戶與 Region 預設最多 100 個 IP 集合；每個帳戶與 Region 對 Update 操作限制每秒 1 次呼叫、對 Get 操作限制每秒 5 次呼叫，而 10,000 筆的批次大小可確保每次執行都遠低於此限制。

### Google Cloud Armor {#google-cloud-armor}

Cloud Armor 安全性政策規則單條僅能容納 10 個網段，因此封鎖項目會推送到由一條拒絕規則參照的 Network Security **位址群組（address groups）**。每個群組在建立時即固定為 IPv4 或 IPv6，容量也同樣固定，因此供應商會管理兩個群組，每種版本一個（也可省略其中一個）。位址群組需要 **Cloud Armor Enterprise**，且僅適用於全域後端安全性政策（global backend security policies）。

1. 啟用 Network Security API（`networksecurity.googleapis.com`）。
2. 建立位址群組，例如：

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. 在後端安全性政策中新增一條拒絕規則，運算式為 `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`。
4. 建立一個服務帳戶與其 JSON 金鑰，並在專案層級授予一個自訂角色，僅包含 `networksecurity.addressGroups.get`、`networksecurity.addressGroups.update` 與 `networksecurity.operations.get` 權限。預先定義的 Compute Network Admin 角色雖然也可運作，但授予的權限多出許多。
5. 設定 `google_credentials`（JSON 金鑰內容本身，或存放該金鑰且僅供同步處理程序讀取的檔案路徑）、`google_ipv4_group` 及／或 `google_ipv6_group`，以及選填的 `google_project_id`（預設為金鑰內的 `project_id`）和 `google_location`（`global`）。

限制（[配額說明](https://docs.cloud.google.com/armor/quotas)）：單一群組最多可容納建立時設定的容量，上限為 150,000 個 IPv4 網段或 50,000 個 IPv6 網段；單次呼叫最多變更 50,000 個 IPv4 或 20,000 個 IPv6 網段。請將 `max_entries` 控制在群組容量之內；若超過容量，Google 會拒絕變更，結果中也會註明。

### Azure WAF {#azure-waf}

在 **Front Door** 或 **Application Gateway** WAF 原則中使用帶有 `IPMatch` 條件的自訂規則。供應商會接管名為 `{prefix}1`、`{prefix}2`、...（預設為 `ShieldonBans1`、...）的規則，優先順序從 `azure_first_priority` 往上遞增（預設為 90 到 99），並原封不動保留該原則中的所有其他規則與設定。每條規則最多容納 600 個網段，因此封鎖清單會依需要拆分為多條規則，最多至 `azure_max_rules` 條（預設 10 條）。

1. 建立（或選取）與 Front Door 端點或 Application Gateway 關聯的 WAF 原則。請保留 `azure_first_priority` 到 `azure_first_priority + azure_max_rules - 1` 的優先順序區間為空：若有其他規則佔用了其中任何一個優先順序，同步將會拒絕執行。
2. 在 Entra ID 中註冊一個應用程式並為其建立用戶端密碼（client secret），然後僅在該原則上為其服務主體（service principal）指派一個自訂角色，包含以下權限：
   - Front Door：`Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read` 與 `/write`；
   - Application Gateway：`Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read` 與 `/write`。
3. 設定 `azure_tenant_id`、`azure_client_id`、`azure_client_secret`、`azure_subscription_id`、`azure_resource_group`、`azure_policy_name`、`azure_policy_type`（`front_door` 為預設值，或 `application_gateway`），以及選填的 `azure_rule_prefix`、`azure_first_priority`、`azure_max_rules`、`azure_values_per_rule`、`azure_match_variable` 與 `azure_ipv6`（見下方說明）。

規則比對的位址：

- Front Door 提供 `SocketAddr`（直接連線至 Front Door 的位址）與 `RemoteAddr`（原始用戶端位址，通常取自用戶端可自行改寫的 `X-Forwarded-For`）。供應商預設使用 `SocketAddr`，這是遭封鎖用戶端無法改變的位址。`azure_match_variable` 必須與 Shieldon 用來讀取用戶端 IP 的標頭一致：使用 `SocketAddr` 時，請讀取 `X-Azure-SocketIP`（即 `VisitorFactory.for_edge(TrustedEdge.AZURE)` 所讀取的標頭），切勿讀取 `X-Azure-ClientIP`，否則 Shieldon 會封鎖用戶端自行填寫的位址，而邊緣規則卻比對另一個位址。僅當 Front Door 前方還有受信任代理，且 Shieldon 讀取的是由該代理轉送的位址時，才應設為 `RemoteAddr`。
- Application Gateway 規則比對的是 `RemoteAddr`（連線位址），且其 `IPMatch` 僅支援 IPv4；IPv6 封鎖會被略過並標記為不支援。
- Front Door 的參考文件未明確說明 `IPMatch` 是否支援 IPv6，因此除非設定了 `azure_ipv6`，否則該處也會略過 IPv6 封鎖；開啟此設定前請先在您的原則上實測，因為寫入被拒絕會連帶導致 IPv4 封鎖也無法同步。

限制：兩者每個原則最多皆為 100 條自訂規則，並與您自己的規則共用額度；Front Door 每條自訂規則最多 600 個 IP 網段，Application Gateway 每個比對條件最多 540 個（使用 CRS 3.2 或 DRS 時為 600 個）。`azure_values_per_rule` 在 Front Door 預設為 600，在 Application Gateway 預設為 540（最高 600），而 Application Gateway 的優先順序範圍為 1 到 100。供應商會拒絕寫入超過 `azure_max_rules` x `azure_values_per_rule` 筆的項目（預設為 6,000 或 5,400）；請將 `max_entries` 保持在該範圍之內。

## 邊緣防火牆後方的真實用戶端 IP {#the-real-client-ip-behind-an-edge}

在邊緣服務後方，所有連線都來自邊緣節點：每一筆封鎖都會落在邊緣節點的位址上。請以 `VisitorFactory.for_edge()` 建立訪客，並將它傳給中介軟體。Shieldon 就會從邊緣服務的標頭讀取用戶端位址——但僅在連線確實來自該邊緣服務公佈的 IP 範圍（或您列出的 `proxies`，例如位於邊緣服務與伺服器之間的自有負載平衡器）時才會採信，並從右側開始逐層解析 `X-Forwarded-For`。同一時間只能使用一個邊緣服務，因為各邊緣服務傳送的標頭不同。

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| 邊緣服務 | 標頭 | 信任的範圍 |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Cloudflare 的 IP 範圍 |
| `TrustedEdge.AWS` | `X-Forwarded-For` | CloudFront 面向源站的伺服器（`CLOUDFRONT_ORIGIN_FACING`） |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`，扣除負載平衡器本身的位址 | `130.211.0.0/22`、`35.191.0.0/16`、`2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | `AzureFrontDoor.Backend` 服務標籤 |

- Google 的負載平衡器會在 `X-Forwarded-For` 尾端附加 `client, load-balancer`，因此 factory 只會在每個來自 Google 範圍的跳點之後多略過一個項目，其他情況則不會。
- `X-Azure-SocketIP` 是 Front Door 的 `SocketAddr` 規則所比對的位址；用戶端可自行改寫的 `X-Azure-ClientIP` 絕不會被讀取。
- AWS Application Load Balancer 沒有公開的 IP 範圍：請將其子網路加入 `proxies`。當同時位於 CloudFront 與 ALB 後方時，factory 會同時信任兩者。
- 各邊緣服務的 IP 範圍會隨 Shieldon 一起發佈，並附有其發佈日期，處理請求時絕不會從網路擷取。若要使用更新的範圍，請以每週執行的工作擷取 Cloudflare 或 AWS 的清單（`EdgeRanges.SOURCES`），用 `EdgeRanges.parse(edge, body)` 解析，再用 `EdgeRanges.write(edge, ranges, updated, source, directory)` 儲存；Azure 的服務標籤檔案每週都會換位置，需要手動下載（`EdgeRanges.AZURE_DOWNLOAD`）。`EdgeRanges.load(edge, directory)` 會優先使用該檔案，而非內建資料。Google 僅在說明文件中以文字記載其範圍，因此會隨 Shieldon 版本更新而變動。

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

邊緣服務的標頭只對 Shieldon 自己的 `Visitor` 有效：也請為應用程式的其餘部分設定框架的代理處理（Werkzeug 的 `ProxyFix`、Django 的 `SECURE_PROXY_SSL_HEADER`、Uvicorn 的 `--forwarded-allow-ips`）。若邊緣服務與應用程式之間還有負載平衡器，請參閱[在多台伺服器上執行](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge)。

## 延伸閱讀 {#see-also}

- [fail2ban](fail2ban.md)：在沒有邊緣服務、由用戶端直接連線的單台伺服器上進行封鎖。
- [封鎖、允許與清理](actions.md)：會被推送的封鎖。
