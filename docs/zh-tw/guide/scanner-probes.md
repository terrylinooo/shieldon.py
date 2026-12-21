# 掃描器探測

[所有文件](README.md)

弱點掃描器會在每個網站上嘗試相同的路徑：`/.env`、`/.git/config`、`/wp-login.php`、`/phpmyadmin/`、`/backup.sql`、`/vendor/phpunit/.../eval-stdin.php`，以及 Web Shell 的檔名。`ProbeRule` 階段會拒絕這些請求，並封鎖持續嘗試的用戶端。本頁說明封鎖機制、路徑目錄、如何選擇群組與撰寫樣式，以及為什麼您自己的路由永遠優先。

## 作用 {#what-it-does}

`ProbeRule` 會拒絕對探測路徑發出的請求（無論使用何種方法），原因為 `scan_probe`；當用戶端在 `ban_window` 秒內發出 `ban_after` 次這類請求（預設為 10 分鐘內 3 次）時，便會將其封鎖 `ban_seconds` 秒（預設為一天；設為 `None` 則為永久封鎖，同時會推送至[邊緣防火牆](edge-firewalls.md)）。無論如何，每一次探測都會被拒絕：計數只是為了放過偶然點到一個過時連結的真人，而掃描器則會嘗試數十個路徑。

- 計數保存在您提供給 `RequestedBans` 的計數器儲存區中，因此當儲存區由多台伺服器共用時，計數也會共用。沒有計數器儲存區時，`RequestedBans` 會在第一次探測時就執行封鎖。
- 它會將目前的時間窗口與前一個時間窗口加總，因此刻意配合時間窗口邊界調整探測節奏的掃描器仍會被計入。
- 與頻率過濾器相同，它會依網段計算 IPv6 用戶端（`ipv6_prefix`，預設為 /64）；計數所涵蓋的每個位址都會遭到封鎖。
- 封鎖會以 `probe_ban` 發出[警示](alerts.md)；在公開網站上，請將它排除在警示的 `kinds` 之外，因為探測是任何公開網站都有的背景雜訊。

中介軟體會看到每一筆請求，因此無論您的路由為何，每一次探測都會抵達此階段。

![掃描器探測如何遇上防火牆：中介軟體會在您的路由器之前看到每一筆請求；掃描器探測階段會將路徑與目錄比對，放行您的應用程式實際提供的路徑（AppRoutes），並以 403 拒絕其他路徑、記錄為 scan_probe，且在 10 分鐘內第三次探測時將該位址封鎖一天。](../../images/probes.svg)

## 路徑目錄 {#the-catalogue}

路徑依群組分類，保存在 `shieldon.probes.default_catalogue.DefaultCatalogue` 中，並隨套件一起更新：

| 群組 | 範例 |
|---|---|
| `dotfiles` | `.env`、`.env.*`、`.git/`、`.svn/`、`.aws/`、`.ssh/`、`.htpasswd`、`.DS_Store`、`.idea/`，位於任何深度 |
| `wordpress` | `wp-login.php`、`xmlrpc.php`、`wp-config*`、`wp-admin/`、`wp-includes/`、`wp-content/plugins/`（不含 `wp-content/uploads`） |
| `db_admin` | 任何深度的 `phpmyadmin*/`、`adminer*.php`；從根目錄開始的 `/pma/`、`/adminer/` |
| `server_info` | `phpinfo.php`、`info.php`、`server-status` |
| `cms` | Drupal、Joomla、Magento、TYPO3 與其他 CMS 的路徑 |
| `frameworks` | `_ignition/`、`telescope/`、`horizon/`、`_debugbar/`、`vendor/phpunit/`；從根目錄開始的 `/actuator/` |
| `config_files` | `config.json`、`config.php.bak`、`web.config`、`docker-compose.yml`、`appsettings.json` |
| `backups` | `*.sql` 及其壓縮檔、`backup.zip`、`site.tar.gz` 與其他編輯器留下的副本；從根目錄開始的 `/backup/`、`/backups/` |
| `webshells` | `shell*.php`、`c99.php`、`wso*.php`、`alfa*.php` |
| `devices` | 路由器、VPN 閘道、Exchange、Tomcat、WebLogic 與 Solr 的路徑 |
| `php_files` | 任何 `.php`、`.asp`、`.aspx` 或 `.jsp` 網址；預設為關閉 |

由一般單字構成的樣式（`backups`、`adminer`、`actuator`）只會從根目錄開始比對，因此 `/settings/backups` 仍屬於您。Python 網站不會提供任何 `.php` 檔案，因此開啟 `php_files` 通常是安全的，而且能攔截其他群組沒有列出的所有 PHP 探測。

## 選擇群組與樣式 {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` 會回傳內建的群組，但不包含預設為關閉的群組（`DefaultCatalogue.OFF`，也就是 `php_files`）；您也可以改為傳入要排除的群組名稱。`ProbeCatalogue` 接受依嘗試順序排列的群組，以及例外清單：也就是永遠不算探測的路徑，例如由網頁伺服器直接提供、不經過應用程式的路徑，或是過去曾經提供的路徑（從 WordPress 搬家的網站仍會保留指向 `/wp-content/...` 的舊連結）。

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

請在啟動時建立一次目錄：它會在那時編譯所有樣式。`probes.find(path)` 會告訴您哪個樣式攔下某個路徑，相當於 PHP 面板提供的測試工具。它接受的是此階段所看到的路徑，也就是已解碼並解析後的形式（`/.env`，而非 `/%2eenv`）；若是原始的請求路徑，請傳入訪客的 `visitor.normalized_path`。執行期設定 `probes.disabled_groups`、`probes.enabled_groups`、`probes.patterns`、`probes.exceptions` 以及封鎖相關的鍵保存的是相同的選擇，方便您讓管理員變更它們；請參閱[設定](configuration.md#run-time-settings)。

## 撰寫樣式 {#writing-a-pattern}

樣式的寫法與目錄中的樣式相同，不使用正規表示式：

| 樣式 | 符合 |
|---|---|
| `/wp-login.php` | 從根目錄開始的該路徑。 |
| `/wp-admin/` | 結尾有 `/`：該路徑及其下的所有路徑。 |
| `/*.sql` | `*` 代表單一路徑區段內的任意字元。 |
| `**/.env` | 第一個區段為 `**` 時可比對任何深度：`/.env`、`/api/.env` 與 `/django/core/.env` 都符合。 |

比對時不分大小寫。樣式除了 `*` 與 `/` 之外至少需要 3 個字元，且最多只能有 8 個星號，因此沒有任何樣式能攔下所有路徑；不符合規定的樣式會引發 `InvalidProbePattern`。樣式的路徑區段不能以句點結尾，因為比對時的路徑都不會保留這種句點。

路徑會以解碼並解析後的形式進行比較：`\` 會被視為 `/`，每個區段會在 NUL 位元組處截斷，並去掉結尾的句點與空白，因此 `/%2eenv`、`//.env`、`/x/../.env`、`/.ENV` 與 `/.env.` 都會被視為 `/.env`。

## 應用程式的路由永遠優先 {#a-route-of-your-app-always-wins}

無論樣式怎麼寫，您的應用程式實際提供的路徑永遠不算探測：提供 `/info.php` 的應用程式仍可保有它。請以 `AppRoutes` 將您的路由提供給 `ProbeRule`；`AppRoutes` 是只有一個方法 `answering(visitor)` 的物件，會回傳負責處理該訪客路徑的路由，或回傳 `None`。`StaticAppRoutes` 接受一份以樣式寫成的路徑清單：

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

或者詢問您框架的路由器。`AppRoutes` 不得引發例外，也不得把會回應任何路徑的路由算進去（例如 `/<path:anything>` 這類萬用路由或後備路由）：這類路由會讓每個路徑都變成屬於您的。

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

此階段只會針對被樣式攔下的路徑詢問路由器，因此一般請求不會查詢路由器。沒有提供 `routes` 時，只有例外清單能指出哪些路徑屬於您。

### 單頁應用程式與萬用路由 {#single-page-apps-and-catch-all-routes}

單頁應用程式或萬用路由會把每個路徑都交給同一個處理器，因此沒有任何探測路徑會被視為「屬於您的」，此階段會在處理器執行之前就拒絕每一個探測路徑。如果您的前端會路由某個被樣式列出的路徑（例如 `/backups` 頁面或 `/adminer` 畫面），請將它加入例外清單，或關閉其所屬群組；`probes.find()` 會告訴您是哪個樣式攔下了該路徑。

## 不會觸發封鎖的請求 {#hits-that-do-not-ban}

其餘部分的運作方式與[誘捕陷阱](honeypot.md#hits-that-do-not-ban)相同：

- 內部位址會被拒絕，但絕不會遭到封鎖。
- 手動封鎖會維持原狀。
- 宣稱自己是受信任爬蟲 User-Agent（您所傳入的 `crawlers` 之一）但未通過驗證的用戶端，最多會被封鎖 10 分鐘。
- 為其他網站發出的瀏覽器請求（某人頁面上指向 `/.env` 的 `<img>`）會被拒絕，但除非您傳入 `ban_cross_site=True`，否則不會遭到封鎖；關於這個開關能攔截與無法攔截的情況，請參閱[封鎖為其他網站發出的請求](cross-site-bans.md)。

請將此階段放在 IP 規則、已儲存的規則與受信任的爬蟲下方；在讓您自己的安全掃描器存取網站之前，請先允許它們。快取在應用程式前方的頁面（CDN、由網頁伺服器提供的靜態檔案）永遠不會抵達 Python；由網頁伺服器自行回應的探測也一樣，例如在拒絕所有隱藏檔的規則下對 `/.git/config` 的請求。

## 延伸閱讀 {#see-also}

- [誘捕陷阱](honeypot.md)。
- [封鎖為其他網站發出的請求](cross-site-bans.md)。
- [規則元件](rule-components.md#try-a-request)：針對管線試跑某個路徑。
