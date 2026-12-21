# JavaScript Cookie

[所有文件](README.md)

`CookieFilter` 會對不執行 JavaScript 的用戶端發出驗證挑戰。本頁說明如何開啟此過濾器、設定 Cookie 的指令碼、哪些請求會夾帶它（AJAX、單頁應用程式、其他主機、API 用戶端），以及此過濾器無法攔截哪些對象。

## 開啟方式 {#turning-it-on}

1. 將 `CookieFilter` 加入管線中，放在頻率過濾器之後：

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. 在防火牆保護的每個頁面 `<head>` 中輸出它的指令碼，並置於您自己的指令碼之前。`cookie_filter.script(nonce)` 會回傳這段指令碼；若您傳入 Content-Security-Policy 的 nonce，指令碼也會帶上它：

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   這是一段內嵌指令碼，會設定一個有效期限為 30 天的 Cookie：

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   在範本中請以不跳脫的方式輸出這個字串（Jinja 與 Django 使用 `{{ cookie_script|safe }}`，Flask 使用 `Markup(...)`）。

之後瀏覽器向同一主機發出的每個請求（包括來自該頁面的 `fetch` 與 XHR 呼叫）都會夾帶這個 Cookie，因此能順利通過。未夾帶該 Cookie 的請求會依用戶端個別計算次數：在 `window` 秒（1 小時）內允許 `limit` 次（5 次）請求通過，因為初次造訪時尚未取得 Cookie；下一次請求則會觸發驗證，且該用戶端會像其他被要求驗證的訪客一樣遭到封鎖。

## AJAX 與 API {#ajax-and-apis}

真正重要的是用戶端是否有執行該指令碼，而非請求是否為 AJAX：

| 請求類型 | 是否夾帶 Cookie？ |
|---|---|
| 來自有輸出該指令碼之頁面的 `fetch` / XHR / htmx | 是，僅限同一主機。 |
| 在同一主機上、HTML 非由您的 Python 應用程式渲染的單頁應用程式 | 僅在該應用程式自行設定 Cookie 時才有（見下方說明）。 |
| 位於其他主機的前端（`app.example.com` 呼叫 `api.example.com`） | 否：Cookie 僅針對頁面所在主機設定。 |
| curl、行動應用程式、Webhook、其他伺服器、API 用戶端 | 否。 |

未夾帶 Cookie 的用戶端在超過 `limit` 次請求後會觸發驗證，而 API 用戶端無法完成這種驗證。因此請將這類用戶端使用的路由排除在防火牆的中介軟體之外：只包覆網站中提供頁面的部分，並將 API 掛載在它旁邊（請參閱[掛載點](middleware.md#mount-points)）。由於各個階段會套用到中介軟體經手的每個請求，因此無法僅針對部分路由關閉此過濾器。

## 非由您的應用程式渲染的前端 {#a-front-end-not-rendered-by-your-app}

並非由您的 Python 應用程式渲染的前端，可以在發出第一個請求之前，使用您提供給過濾器的 `name` 與 `value` 自行設定相同的 Cookie：

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## 無法攔截的對象 {#what-it-does-not-stop}

此 Cookie 不包含任何機密資訊，且因為由 JavaScript 寫入而無法設為 `HttpOnly`。手動設定該 Cookie 的機器人就能通過：此過濾器僅用於篩除完全不執行指令碼的用戶端，而頻率過濾器仍會對所有人進行計數。

## 延伸閱讀 {#see-also}

- [運作原理](how-it-works.md#filters)：其他過濾器。
- [驗證碼驅動程式](captcha.md)：被要求驗證的用戶端會看到的畫面。
