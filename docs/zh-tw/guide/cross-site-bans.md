# 封鎖為其他網站發出的請求

[所有文件](README.md)

[誘捕陷阱](honeypot.md)與[掃描器探測](scanner-probes.md)會在用戶端請求一個貴站正常訪客不會存取的網址時封鎖該用戶端。本頁說明為何由瀏覽器替其他網站發出的請求預設只會被拒絕而不予封鎖、同時封鎖這類請求的開關會攔截到什麼，以及它的代價為何。

## 風險 {#the-risk}

這兩種網址都是公開的，因此任何人都可以把它放進網頁中：例如論壇上的 `<img src="https://your-site/.env">` 會讓每位讀者的瀏覽器以該讀者的位址發出請求。若封鎖這類請求，任何網頁都能讓您的訪客遭到封鎖。

## 瀏覽器會傳送什麼資訊 {#what-browsers-send}

瀏覽器會在 `Sec-Fetch-Site` 中說明請求的來源：

| 值 | 請求來源 |
|---|---|
| `same-origin` | 來自您自己的網頁。 |
| `none` | 使用者自行輸入網址或開啟書籤。 |
| `same-site` | 來自同一網站的其他來源（同級子網域）。 |
| `cross-site` | 來自任何其他網站。 |

預設情況下，為其他網站或來源發出的請求（`cross-site` 或 `same-site`）會被拒絕，但不會封鎖任何人。每個階段都有一個開關可將這類請求一併封鎖，兩者預設皆為關閉：

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

執行期設定 `honeypot.ban_cross_site` 與 `probes.ban_cross_site` 保存的是同樣的開關，請參閱[設定](configuration.md#run-time-settings)。

## 開關行為 {#the-switch}

- **關閉**（預設）：沒有人能透過嵌入網址讓您的訪客遭到封鎖。不過這個標頭是由用戶端自行宣稱的，因此若掃描器在每次請求都傳送 `Sec-Fetch-Site: cross-site`，每次都會被拒絕，但永遠不會被封鎖。
- **開啟**：上述掃描器會遭到封鎖；不論在哪個網站，只要有網頁讓訪客的瀏覽器請求該網址（圖片、連結 ping、預先擷取、點擊連結），在該網頁仍存在期間，這些訪客也會遭到封鎖。

此開關僅能攔截偽造 `cross-site` 的單純掃描器。若掃描器傳送的標頭與手動輸入網址時相同（`Sec-Fetch-Site: none` 搭配 `Sec-Fetch-Dest: document`），無論開關如何設定，每次都只會被拒絕而永遠不會被封鎖，因為真人貼上網址時傳送的正是相同的標頭。

## 為什麼會有兩個開關 {#why-there-are-two-switches}

這兩個開關分開設定，是因為兩者的風險不同。探測路徑眾所皆知，因此任何網頁都能嵌入；而誘捕陷阱隱藏在您的指令碼中，網頁必須先讀取您的前端打包檔案才能找到它，因此開啟誘捕陷阱的開關代價較低。除非這類掃描器帶給您的困擾大於上述風險，否則請維持探測的開關為關閉。

過於老舊而不傳送 `Sec-Fetch-*` 的瀏覽器（2023 年以前的 Safari），無論開關如何設定，都會像掃描器一樣遭到封鎖。

## 延伸閱讀 {#see-also}

- [誘捕陷阱](honeypot.md#hits-that-do-not-ban)：誘捕陷阱會拒絕但不予封鎖的其他命中情況。
- [掃描器探測](scanner-probes.md#hits-that-do-not-ban)。
