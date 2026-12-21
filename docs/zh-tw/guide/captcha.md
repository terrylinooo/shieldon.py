# 驗證碼驅動程式

[所有文件](README.md)

被要求驗證的訪客會看到一個帶有驗證碼（CAPTCHA）的頁面。完成驗證即可解除其暫時封鎖並重新計算過濾器次數，讓下一個請求順利通過。本頁比較各種驅動程式、說明自託管驅動程式如何保存權杖，並詳細介紹工作量證明與滑塊拼圖：各自證明了什麼、無法攔截哪些對象，以及成本為何。

## 選擇驅動程式 {#choosing-a-driver}

將被要求驗證的訪客要完成的驅動程式交給 `Guard`，並搭配負責檢查答案的 `ResolveChallenge`：

| 驅動程式 | 訪客操作方式 | 第三方服務 |
|---|---|---|
| `ImageCaptcha` | 輸入圖片中的字元。 | 無。 |
| `ProofOfWorkCaptcha` | 無需操作：瀏覽器會運算片刻並自行提交表單。 | 無。 |
| `SliderCaptcha` | 將拼圖塊拖曳至圖片的缺口中（或使用方向鍵移動）。 | 無。 |
| `ReCaptcha`、`ReCaptchaV3` | 勾選 Google 的核取方塊，或無需操作（v3 在背景評分）。 | Google。 |
| `Turnstile` | 通常無需操作；由 Cloudflare 判定。 | Cloudflare。 |

```python
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

secret = config.CAPTCHA_SECRET  # at least 16 bytes: secrets.token_urlsafe(32)

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")

# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
poster = UrllibFormPoster(UrllibClient(timeout=5))
captcha = ReCaptcha(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY)
captcha = ReCaptchaV3(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY, min_score=0.5)
captcha = Turnstile(poster, config.TURNSTILE_SITE_KEY, config.TURNSTILE_SECRET_KEY)

guard = Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
```

- 圖片與滑塊驅動程式使用標準函式庫中的小型 PNG 編碼器繪製圖片，不需要安裝任何東西。
- 使用 `ReCaptchaV3` 時，分數低於 `min_score`（0.5）的訪客沒有備用拼圖可解，會持續看到「檢查失敗」直到封鎖過期為止，因此請勿在訪客必須能存取的頁面上單獨依賴它。
- 您的 Content-Security-Policy 必須允許驗證服務供應商的指令碼；請在 `Guard(form_options=...)` 回傳的 `FormOptions` 中傳入您的 nonce（請參閱[設定](configuration.md#the-pages-visitors-see)）。
- 若要新增自訂驅動程式，請參閱[擴充功能](extending.md#your-own-captcha)。

## 驗證表單 {#the-challenge-form}

中介層的表單會 POST 至 `/shieldon/challenge`（位於應用程式掛載點之下；可用 `Guard(challenge_path=...)` 變更），並以 `return` 欄位帶上要返回的頁面，驗證通過後便重新導向該頁面。中介層會自行回應這個 POST 而不對它進行檢查，與 PHP 套件的驗證路由相同，因此作答永遠不會計入訪客的次數（無論是過濾器或封鎖升級），也不會被記錄為遭阻擋的造訪。它不需要 Session 或 CSRF Token：它只會對發出請求的 IP 生效，而且只在驗證碼解出之後才會生效。

每次作答都會花費伺服器一次檢查；自託管驅動程式的權杖僅供單次嘗試，而滑塊的錯誤次數上限（見下方）會在答錯幾次後擋住用戶端。PHP 套件將驗證路由限制為每分鐘 10 次作答；中介層無法這麼做，因此若要限制用戶端作答的頻率，請在您的代理伺服器中對驗證路徑的 POST 請求設定頻率限制（例如 nginx 的 `limit_req`）。

## 自託管權杖 {#self-hosted-tokens}

三種自託管驅動程式都不會保留 Session：表單會夾帶一個綁定訪客 IP 的權杖，僅供單次嘗試並在計數器儲存區中核銷。該權杖使用您提供給驅動程式的 `secret` 簽章，長度至少 16 位元組，並保存在伺服器上。在多台伺服器上執行時，每台伺服器都需要相同的金鑰與相同的計數器儲存區；請參閱[在多台伺服器上執行](several-servers.md)。

## 工作量證明 {#proof-of-work}

工作量證明（`ProofOfWorkCaptcha`）的設計理念與 [ALTCHA](https://altcha.org/) 相同：頁面會公開一組隨機鹽值（salt）與秘密數字的 SHA-256 雜湊值，瀏覽器中的指令碼會不斷嘗試數字直到找出該秘密數字，接著提交表單；伺服器端只需計算一次雜湊即可驗證答案。此指令碼直接內嵌在頁面中，即使在 HTTP 頁面上也能運作；不會載入外部檔案、設定 Cookie 或進行任何追蹤。

- 這個機制證明的是用戶端有執行 JavaScript，消耗 CPU 並非重點。腳本化破解工具（以原生程式碼執行相同搜尋）每個權杖只需花費幾毫秒，而一旦解出就能解除驗證並重置過濾器計數，因此這類用戶端只會受到作答頻率限制的約束；封鎖升級機制也攔不到它。若要阻擋爬蟲，請使用 `ImageCaptcha`、`Turnstile` 或 `ReCaptcha`。
- `max_number` 設定難度，即瀏覽器最多嘗試的數字個數（1,000 到 10,000,000）。在預設值 250,000 下的最壞情況：桌面版 Chrome 約需 0.3 秒，中階手機約 1 到 1.5 秒，舊款低階手機約 3 秒；平均時間約為一半。將 `max_number` 加倍，每項時間都會加倍。
- 若有啟用 Content-Security-Policy，請在 `FormOptions` 中傳入其 nonce，否則指令碼會遭到封鎖。圖片驗證碼則不需要指令碼。
- 嘗試失敗一次後，它會等待訪客按下按鈕，不再自動送出表單。

## 滑塊拼圖 {#slider-puzzle}

滑塊拼圖（`SliderCaptcha`）採用與 [rc-slider-captcha](https://github.com/caijf/rc-slider-captcha) 相同的互動方式：圖片中會裁切出一個拼圖形狀的缺口，訪客可使用滑鼠、手指或觸控筆將拼圖塊拖曳進缺口，或使用方向鍵移動再按 Enter 或按鈕。放開後會鎖定控制柄，並在片刻後送出表單；在伺服器完成檢查前，畫面上不會呈現任何看似通過的狀態。

### 無法攔截的對象 {#what-it-does-not-stop}

相較於圖片驗證碼，它的優勢只在於觸控螢幕上的操作體驗，僅此而已：

- **盲目猜測。** 完全不看圖片、隨意提交任何可達範圍內 x 座標的指令碼，每次嘗試的通過比例為 (2 x tolerance + 1) / positions：在預設值下約為 5%。驅動程式會拒絕高於 6% 的設定（`MAX_BLIND_RATE`）。每次通過都會解除驗證並重置計數。
- **找出缺口位置。** 缺口在圖片上清晰可見。每次繪製時缺口的陰影都會改變，使固定倍數比對失效；但範本比對、邊緣偵測或視覺模型仍然能找出它。缺口右側可能會裁切出一個較淡、形狀不同的干擾缺口：這會促使人類辨識形狀，但對機器毫無作用。
- **偽造拖曳軌跡。** 拖曳檢查（至少 `min_duration` 毫秒，預設 300；指標軌跡不能是等速移動的筆直直線）是由訪客的瀏覽器執行的，而且鍵盤作答完全沒有軌跡，因此機器人可以傳送任何能通過的資料。這些檢查只會提高撰寫腳本的成本，僅此而已。

### 錯誤次數上限 {#the-miss-limit}

真正能擋住腳本的是**錯誤次數上限（miss limit）**：當一個用戶端（計算單位與過濾器相同：單一 IPv4 位址，或 `ipv6_prefix` 位元的 IPv6 網段）答錯 `max_misses` 次（3 次）後，就必須等待最多 `miss_window` 秒（600 秒），表單上會顯示需等待幾分鐘。每個答案在送達時、尚未檢查之前就會先消耗一次嘗試機會，因此同時送出的答案也會計入。只有帶有真實權杖的答案才會計入，因此沒有人能藉此鎖住他人的位址。若要防禦爬蟲，請使用 `Turnstile` 或 `ReCaptcha`。

錯誤次數上限的代價是：**同一位址背後的所有人都被視為同一個用戶端。** 位於電信商 NAT 後方、同一間辦公室或學校 /64 網段內的訪客會共用此額度；只要其中一人答錯三次，在那裡被要求驗證的所有訪客最多都得等十分鐘。您可以調高 `max_misses`、縮短 `miss_window`（60 到 86,400）、設定 `max_misses=0` 以關閉此限制，或是針對有大量訪客共用位址的網站改用其他驅動程式。

### 驗證答案 {#checking-an-answer}

只有 x 座標是秘密，而且它永遠不會離開伺服器：權杖只夾帶 x 的 HMAC，伺服器會檢查提交的 x 以及其前後 `tolerance`（4，範圍 1 到 10）像素內的值。無論對錯，每個權杖僅限回答一次。

### 尺寸、圖片與成本 {#size-pictures-and-cost}

圖片大小為 `width` 乘以 `height`（320 × 160；範圍 200 到 640 × 100 到 400 像素），拼圖塊大小為 `piece_size`（50；範圍 30 到 80）。每次呼叫 `form()` 都會以純 Python 繪製兩張 PNG 圖片，並以 `data:` URI 內嵌在頁面中：背景圖（256 色）與拼圖塊。

`backgrounds` 可傳入您自己的 PNG 圖片（最多 1200 萬像素；約為拼圖尺寸的兩倍就很足夠），圖片會裁切成合適的大小。首次使用大型圖片時會進行解碼；縮放至拼圖兩倍大小的副本會保留在處理程序中，若設定了 `cache_directory` 也會存到磁碟上，且僅限擁有者讀取，因此新的 worker 不必再次解碼。該目錄不存在時會自動建立，且網站的執行使用者必須具備寫入權限。

### 樣式與無障礙設計 {#styles-and-accessibility}

- 圖片會隨頁面縮小。它的樣式來自 `styles()`（此驅動程式實作了 `HasStyles`），中介層會將其放入驗證頁面的 `<head>`；若使用自訂頁面，需將其放進頁面的 `<style>` 中。與工作量證明相同，若有 CSP 則需要傳入 nonce。
- 控制柄是一個帶有數值的 `role="slider"`，取得焦點時會朗讀鍵盤操作說明，且每次使用鍵盤移動都會啟用表單的按鈕。無法觀看圖片的訪客無法完成此驗證：請在您的驗證頁面上提供聯絡方式，或改用其他驅動程式。

## 延伸閱讀 {#see-also}

- [運作原理](how-it-works.md#bans)：驗證碼所解除的暫時封鎖。
- [中介層與框架](middleware.md#what-the-middleware-answers)：驗證頁面。
- [擴充功能](extending.md#your-own-captcha)：實作自訂驅動程式。
