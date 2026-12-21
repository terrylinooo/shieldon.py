# 運作原理

[所有文件](README.md)

本頁說明 Shieldon 如何處理一筆請求：包括所使用的專有名詞、防禦層級、每一筆請求都會經過的檢測管線、管線可做出的判定結果、做出這些判定的規則與過濾器，以及隨之而來的封鎖。從本頁連結的各個頁面會完整介紹每一項元件。

## 專有名詞 {#terms}

| 名詞 | 意義 |
|---|---|
| 階段（Stage） | 檢測管線中的一個步驟：可以是規則或過濾器。 |
| 規則（Rule） | 根據請求的外觀（位址、User-Agent、標頭、路徑）做出判定的階段。 |
| 過濾器（Filter） | 根據用戶端一段時間內的行為（計數）做出判定的階段。 |
| 元件（Component） | 以資料（條件與動作）而非程式碼建構的階段；請參閱[規則元件](rule-components.md)。 |
| 判定（Verdict） | 階段做出的決定：允許（allow）、拒絕（deny）、驗證挑戰（challenge）或排隊（queue）。 |
| 遭攔截（Blocked） | 獲得「允許」以外任何判定的請求。 |
| 受信任爬蟲（Trusted crawler） | 經 DNS 驗證身分的搜尋引擎爬蟲（Google、Bing 等）。 |
| 暫時封鎖（Temporary ban） | 當某個階段（通常是過濾器）對訪客發出驗證挑戰時開始的封鎖；會在一段時間後結束，或在訪客通過驗證碼後解除。 |
| 永久封鎖（Permanent ban） | 不會自行結束、且無法透過驗證碼解除的封鎖：包括升級封鎖、未設定到期時間的手動封鎖，或未設定到期時間的階段請求封鎖。這些封鎖以及設有到期時間的手動封鎖，都可以推送至[邊緣防火牆](edge-firewalls.md)。 |
| 手動封鎖（Manual ban） | 由您的程式碼透過 `BanIp` 建立的封鎖，可設定或不設定到期時間。無法透過驗證碼解除。 |
| 階段請求的封鎖（Stage-requested ban） | 階段在拒絕請求時要求施加的封鎖，例如誘捕陷阱的封鎖：預設為期一天，或不設到期時間。 |

## 防禦層級 {#layers}

![Shieldon 的防禦層級：請求先經過邊緣封鎖名單（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF）丟棄已封鎖的用戶端，接著通過選用的伺服器層 fail2ban，然後進入 Python 應用程式的 ASGI 或 WSGI 中介軟體與檢測管線，回傳允許、拒絕 403、驗證挑戰 CAPTCHA 或排隊 503；會過期的封鎖保留在應用程式中，而永久封鎖（透過升級機制觸發，預設關閉）與手動封鎖則會推送至邊緣防火牆，並可寫入日誌供 fail2ban 讀取。](../../images/layers.svg)

Shieldon 採用多層式防禦。由外而內，一筆請求會依序經過：

- **邊緣層（Edge）。** 位於伺服器前方的 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF。永久封鎖可以推送至此處，讓遭封鎖的用戶端在消耗任何伺服器資源之前就被丟棄。位於邊緣層後方時，Shieldon 會從邊緣節點的標頭讀取用戶端的真實位址。請參閱[邊緣防火牆](edge-firewalls.md)。
- **伺服器層（Server）**（選用）。位於邊緣層與應用程式之間的 fail2ban。Shieldon 絕不會修改伺服器本身的防火牆，但您可以用幾行自己的程式碼，將每一筆永久封鎖寫入 fail2ban 讀取的日誌，讓伺服器的防火牆在 Python 執行之前就丟棄該用戶端。這適合訪客直接連線的單一伺服器；若位於邊緣層後方，伺服器只會看到邊緣節點的位址。請參閱 [fail2ban](fail2ban.md)。
- **應用程式層（Application）。** 中介軟體在您的程式碼前方執行。其規則根據請求的外觀判斷，其過濾器根據用戶端的行為判斷；可疑的用戶端會收到驗證碼與暫時封鎖，而持續不停的用戶端則可能遭到永久封鎖。

## 檢測管線 {#the-inspection-pipeline}

![請求在檢測管線中的流動方式：各階段依序執行，首先是 IP 規則與已儲存的規則，接著是受信任爬蟲、誘捕陷阱、掃描器探測與其他規則，最後是過濾器；第一個回傳判定的階段決定結果；允許會將請求放行至應用程式，拒絕會回應 403，驗證挑戰會顯示驗證碼並開始暫時封鎖，排隊則會回應 503；沒有任何階段做出判定的請求會被允許。](../../images/pipeline.svg)

每一筆請求都會成為一個 `Visitor`（IP、User-Agent、標頭、Session、HTTP 方法、路徑），由 `VisitorFactory` 從 WSGI environ 或 ASGI scope 建構而成。`Firewall` 會讓它通過 `InspectionPipeline`：也就是您所列出的各個階段，依序執行。第一個回傳判定的階段即決定結果；通過所有階段的訪客則予以允許。

Shieldon 內建階段合理的排列順序（`BuiltinStages.CLASSES`），以及 PHP 套件的預設順序如下：

| 階段 | 在 PHP 套件預設值中是否開啟 | 判定依據 |
|---|---|---|
| `IpRule` | 是 | IP 允許與拒絕名單。 |
| `RuleListRule` | 是 | 儲存在資料庫中的允許與封鎖紀錄。 |
| `TrustedBotRule` | 是 | 受信任爬蟲：經 DNS 驗證的搜尋引擎。 |
| `HoneypotRule` | 是（在陷阱檔案存在之前不做任何事） | 對[誘餌網址](honeypot.md)的請求。 |
| `ProbeRule` | 是 | [弱點掃描器](scanner-probes.md)常嘗試的路徑。 |
| `UserAgentRule` | 是 | User-Agent。 |
| `HeaderRule` | 是（其清單預設為空） | 請求的標頭。 |
| `RdnsRule` | 否 | 用戶端的反向 DNS 名稱。 |
| `FrequencyFilter` | 是 | 用戶端送出的請求次數。 |
| `CookieFilter` | 否 | 用戶端是否執行了 [JavaScript Cookie](javascript-cookie.md) 指令碼。 |
| `RefererFilter` | 否 | 沒有 `Referer` 的請求。 |
| `MultiSessionFilter` | 否 | 每個用戶端的 Session 數量。 |
| `SessionLimitFilter` | 否 | 同時在線的訪客數。 |

在 Python 中，管線只會包含您所列出的階段。請將規則放在過濾器之前：被允許的 IP 或受信任爬蟲會略過其規則之後的所有階段。`OrderJudge` 會檢查順序，並指出找到的錯誤；請參閱[規則元件](rule-components.md#the-order-check)。沒有任何階段做出判定的請求會得到 `Verdict.undecided_allow()`，也就是允許：請使用 `verdict.is_allowed()` 檢驗判定結果，絕不要拿它與 `Verdict.allow()` 比較。

## 判定結果 {#verdicts}

| 判定 | 訪客從中介軟體收到的回應 |
|---|---|
| allow | 進入您的應用程式。 |
| deny | 403 頁面。 |
| challenge | 帶有[驗證碼](captcha.md)的 403 頁面。通過驗證後會解除訪客的暫時封鎖、重新開始計數，並將其導回原本請求的頁面。 |
| queue | 表示網站忙碌中的 503 頁面（已達同時在線人數上限）。 |

當封鎖有結束時間時，403 頁面也會刻意帶上 `Retry-After`：因為暫時封鎖會結束，而這是用戶端早已用來判斷「稍後再來」的標頭。對於剛觸發過濾器的訪客而言，這個值是暫時封鎖的時長，而不是過濾器的時間窗。

內部原因代碼（例如 `minutely_limit`）絕不會顯示，除非您傳入 `DefaultPages(show_reason=True)`：這對技術支援很有幫助，但也會讓爬蟲知道自己觸發了哪一項限制。請參閱[設定](configuration.md#the-pages-visitors-see)。

## 規則 {#rules}

**規則**根據請求的外觀做出判定：

- `IpRule`：IPv4 與 IPv6 位址及 CIDR 網段。允許名單優先；`deny_all=True` 會拒絕所有未被允許的來源。
- `RuleListRule`：儲存在資料庫中的允許與封鎖紀錄（手動允許與封鎖、暫時封鎖，以及階段請求的封鎖）。傳入一個 `Escalation`，即可將暫時封鎖升級為永久封鎖（見下文）。
- `TrustedBotRule`：Google、Bing、Yahoo、Yandex、Facebook 與 Twitter，以及您自行加入的爬蟲，透過反向與正向 DNS 進行驗證。受信任的爬蟲會被允許；冒用其 User-Agent 的偽裝者則會被拒絕。每個驗證結果都會以位址為單位記住，新位址則會在每個用戶端與整體的查詢預算內進行驗證，避免大量偽造的爬蟲讓所有 worker 都卡在 DNS 查詢上。
- `HoneypotRule`：封鎖請求誘餌網址的用戶端；請參閱[誘捕陷阱](honeypot.md)。
- `ProbeRule`：拒絕弱點掃描器嘗試的路徑，例如 `/.env` 或 `/wp-login.php`，並封鎖持續嘗試的用戶端；請參閱[掃描器探測](scanner-probes.md)。
- `UserAgentRule`：要拒絕的 User-Agent 片段，並可選擇拒絕空白的 User-Agent。
- `HeaderRule`：要拒絕的標頭值，以及每個瀏覽器都會送出、請求必須具備的標頭。
- `RdnsRule`：拒絕屬於您所列網域之下的主機名稱，並可選擇拒絕沒有主機名稱，或主機名稱無法反向解析回原位址的用戶端。它會在每一筆請求時查詢 DNS（若您傳入 `CachedResolver`，則以位址為單位快取），且沒有查詢預算，因此請只在前方已有限制查詢量的機制時使用，例如 CDN 或代理伺服器的速率限制。

[設定](configuration.md#the-stages)列出了每項規則的選項。

## 過濾器 {#filters}

**過濾器**會統計每個用戶端的行為，並對超過限制的用戶端發出驗證挑戰：

- `FrequencyFilter`：每秒、每分鐘、每小時與每天的請求數（預設值 `None` 會關閉該項限制）。
- `CookieFilter`：由 JavaScript 設定的 Cookie；請參閱 [JavaScript Cookie](javascript-cookie.md)。
- `RefererFilter`：沒有 `Referer` 的請求。
- `MultiSessionFilter`：每個用戶端的不同 Session 數量。請為中介軟體提供一個 `session_id` 函式；請參閱[中介軟體與框架](middleware.md#sessions)。
- `SessionLimitFilter`：同時在線的訪客數。超過上限的訪客不會收到驗證挑戰，而是進入排隊（503）。訪客是以 Session 計算，因此捨棄 Session Cookie 的機器人每次請求都會佔用一個新名額：請將頻率過濾器放在它前面。

一個用戶端是指一個 IPv4 位址或一個 IPv6 網段（預設為 `/64`，由 `ipv6_prefix` 設定）。計數存放在計數器儲存中，所有 worker 都必須共用：可以是 `SqlCounterStore`，或建立在您自己快取之上的 `CacheCounterStore`。請參閱[儲存](storage.md#counter-stores)。

## 封鎖 {#bans}

- **暫時封鎖。** 為 `Firewall` 提供一個 `TemporaryBans` 後，被某個階段（通常是過濾器）發出驗證挑戰的訪客會被封鎖其 `seconds`（一小時），並在每次請求時看到驗證碼，直到通過驗證或封鎖結束為止。若未提供，驗證挑戰只會持續到觸發限制的那個時間窗結束為止。
- **升級封鎖（Escalation）**（除非您為 `RuleListRule` 提供 `Escalation`，否則為關閉）。已遭封鎖的訪客若持續在短時間內連續送出請求，將會被永久封鎖：`attempts`（10）次請求，每次與前一次間隔不超過 `within`（5）秒；暫停超過 `reset_after`（1,800）秒則重新計算。來自已封鎖訪客的每一筆請求都會耗費一次資料庫寫入。請謹慎使用：永久封鎖不會過期，而真人也可能觸發它（不斷重新載入驗證頁面的人、每個畫面會發出多個請求的單頁應用程式、共用同一個 IP 的眾多使用者，或會多次抓取同一個連結的社群媒體爬蟲）。驗證碼的作答不會計入：中介軟體接收驗證表單時不會對其進行檢測。
- **手動封鎖**透過 `BanIp` 建立，並透過 `UnbanIp` 解除；請參閱[封鎖、允許與清理](actions.md)。驗證碼無法解除手動封鎖。
- **階段請求的封鎖。** [誘捕陷阱](honeypot.md)與[掃描器探測](scanner-probes.md)會透過您提供給 `Firewall` 的 `RequestedBans` 自行封鎖用戶端，預設為期一天；[您自訂的階段](extending.md#asking-for-a-ban)也能這麼做。

```python
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
        # ...
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

封鎖紀錄由 `RuleListRule` 讀取。若管線中沒有它，暫時封鎖仍會被儲存，但不會有任何階段據此採取行動，因此也請一併拿掉 `TemporaryBans`。永久封鎖可以推送至[邊緣防火牆](edge-firewalls.md)與 [fail2ban](fail2ban.md)。

## 延伸閱讀 {#see-also}

- [規則元件](rule-components.md)：排序與開關各個階段，並以資料建構您自己的階段。
- [設定](configuration.md)：規則、過濾器與封鎖的所有選項。
- [已知限制](known-limitations.md)。
