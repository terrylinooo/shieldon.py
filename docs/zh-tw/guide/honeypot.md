# 誘捕陷阱

[所有文件](README.md)

掃描器會從網站的腳本中擷取 API 端點並逐一嘗試。誘捕陷阱刻意讓它們找到一些端點：這些誘餌網址看起來像付款、訂單與帳號端點，藏在您建置後的 JavaScript 中，而真人永遠不會請求它們。本頁說明當誘餌被請求時會發生什麼事、哪些請求只會被拒絕而不會遭到封鎖、如何設定陷阱，以及如何讓陷阱持續發揮作用。

![誘捕陷阱：TrapGenerator 將誘餌路徑寫入 shieldon-honeypot.json；您的前端建置流程將它們寫入建置後的 JavaScript；請求誘餌的掃描器會抵達中介軟體並遭到拒絕與封鎖，而跨站的瀏覽器請求預設只會被拒絕、不會遭到封鎖。](../../images/honeypot.svg)

## 陷阱的作用 {#what-a-trap-does}

對陷阱發出的請求（無論使用何種方法）都會被拒絕，該位址也會被封鎖 `ban_seconds` 秒（預設為一天；設為 `None` 則為永久封鎖，同時會推送至[邊緣防火牆](edge-firewalls.md)；會過期的封鎖則留在應用程式內）。其原因為 `honeypot`，並會以 `honeypot_ban` 發出[警示](alerts.md)。此階段只會要求封鎖：請為 `Firewall` 提供 `RequestedBans` 來儲存封鎖。

## 不會觸發封鎖的請求 {#hits-that-do-not-ban}

部分命中陷阱的請求只會被拒絕而不會遭到封鎖，避免有人利用誘捕陷阱對付您自己的訪客：

- 並非由網站自身腳本發出的瀏覽器請求：只有 `Sec-Fetch-Site` 為 `same-origin`（或 `none`）、`Sec-Fetch-Dest` 為 `empty`、`Sec-Fetch-Mode` 為 `cors`（或 `same-origin`），且沒有 `Sec-Purpose` 的請求才會遭到封鎖。其他網站上指向陷阱的 `<img>`、指向陷阱的連結，以及您的使用者所張貼 HTML 中的 `<a ping>` 或 `<link rel=prefetch>`，都不會讓任何人遭到封鎖。完全沒有這些標頭的請求（掃描器、腳本、命令列用戶端）會遭到封鎖，除非它送出了 `Sec-Purpose`（預先擷取或預先轉譯）。

  這些標頭只是用戶端的一面之詞：每筆請求都送出 `Sec-Fetch-Site: cross-site` 的掃描器就能逃過封鎖。它對陷阱發出的每筆請求仍會被拒絕，但其位址不會在網站其他部分遭到封鎖。若仍要封鎖它，請傳入 `ban_cross_site=True`：如此一來，宣稱 `Sec-Fetch-Site: cross-site` 或 `same-site` 的請求無論其他標頭為何都會遭到封鎖。代價是預設設定所防範的攻擊：您的訪客開啟的任何頁面，都可以把陷阱放進 `<img>`，讓他們遭到封鎖。陷阱藏在您的腳本中，因此頁面必須讀取您的打包檔才能找到陷阱；請參閱[封鎖為其他網站發出的請求](cross-site-bans.md)。
- 內部位址（loopback、私有位址、CGNAT）。位於 `VisitorFactory` 未信任的代理伺服器後方時，所有用戶端看起來都像是該代理伺服器；封鎖它就等於封鎖所有人。請先信任您的代理伺服器；請參閱[安裝指南](installation.md#behind-a-cdn-or-a-load-balancer)。

## 設定方式 {#setting-it-up}

1. 建立一次陷阱檔案，並與應用程式一起提交：

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   這會寫入像 `/api/v2/payments/paypal/capture/8f3a1c` 或 `/billing/invoices/2210984/pdf` 這樣的路徑，每個路徑各有一個名稱（`paymentsPaypalCapture`）。`allowed` 用來決定某個路徑是否可以使用：拒絕您的應用程式實際提供的路徑，產生器就會改產生另一個。

2. 將這些路徑放進您建置後的 JavaScript 中，放在掃描器會搜尋、但沒有任何頁面會呼叫的地方。這個檔案是純 JSON；請在建置流程中讀取它，並寫出一個供打包檔匯入的模組，例如端點對照表：

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   請在頁面會載入的腳本中匯入它（並且引用它，讓打包工具保留這段程式碼），使其成為任何讀取該腳本的掃描器都會誤認為端點的字串。這段程式碼永遠不會被呼叫：它不會發出任何請求。

3. 將 `HoneypotRule` 放在管線中 IP 規則與已儲存的規則下方，並為 `Firewall` 提供 `RequestedBans`：

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. 連同陷阱檔案一起部署。中介軟體會看到每一筆請求，因此無論您的路由為何，對陷阱的請求都會抵達此階段；不需要新增任何路由。在[多台伺服器](several-servers.md)上，這個檔案會像程式碼一樣隨每次部署一起發佈。

## 管理陷阱 {#managing-the-traps}

每個行程只保留一個 `TrapFile`：它只會讀取檔案一次，並在檔案內容不變的期間持續沿用讀到的內容，因此每筆請求只需一次 `stat()`。`traps.problem()` 會說明檔案無法使用的原因（不存在、無法讀取、不是有效的陷阱集合）；`traps.load()` 絕不會引發例外，而沒有陷阱時，此階段會放行所有人。

若要輪換陷阱，請寫入新的檔案、重新建置前端，並將兩者一起部署。此階段會在下一筆請求時讀取新檔案。請求在比對陷阱時不分大小寫與方法，並會去掉查詢字串與結尾的 `/`。

## 在順序中的位置 {#where-it-sits-in-the-order}

請將 `HoneypotRule` 放在 IP 規則、已儲存的規則與受信任的爬蟲下方（否則[順序檢查](rule-components.md#the-order-check)會發出警告）：被允許的位址以及受信任的爬蟲（它們會執行腳本，並可能跟隨找到的網址）會略過此階段。

宣稱自己是爬蟲 User-Agent（您所傳入的 `crawlers` 之一）、但受信任的爬蟲階段無法驗證其身分（查詢額度已用完或 DNS 查詢失敗）的用戶端，最多會被封鎖 10 分鐘；若上方沒有該階段，就沒有任何機制會檢查這項宣稱，因此請將 `crawlers` 留空，讓它像其他人一樣遭到封鎖。已經處於暫時封鎖中的訪客在請求陷阱時，會像在任何頁面一樣看到驗證挑戰頁面：封鎖會排在暫時封鎖之後處理。在讓您自己的監控服務與安全掃描器存取網站之前，請先允許它們。

## 延伸閱讀 {#see-also}

- [掃描器探測](scanner-probes.md)：另一個會因訪客不會請求的網址而執行封鎖的階段。
- [封鎖為其他網站發出的請求](cross-site-bans.md)。
