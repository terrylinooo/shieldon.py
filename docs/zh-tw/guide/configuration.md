# 設定

[所有文件](README.md)

Shieldon for Python 是透過程式碼進行設定的：您以各自的選項建構各個階段，再交給 `Firewall`。部分選項也能在執行期間變更，這些值會儲存在資料庫中，並疊加在您的靜態設定之上。本頁列出每個階段的選項與預設值、執行期設定及如何在不重新啟動的情況下套用它們，以及訪客會看到的頁面。

## 各個階段 {#the-stages}

每個選項都是建構函式的引數。下表列出每個階段需要的物件，以及其選項與預設值：

| 階段 | 需要 | 選項（預設值） |
|---|---|---|
| `IpRule` | | `allow=()`、`deny=()`、`deny_all=False`。位址與 CIDR 網段，支援 IPv4 與 IPv6。 |
| `RuleListRule` | 規則儲存庫、時鐘 | `escalation=None`：傳入 `Escalation(attempts=10, within=5, reset_after=1800)` 會將反覆的暫時封鎖轉為永久封鎖。 |
| `TrustedBotRule` | 解析器、計數器儲存區、時鐘 | `bots=None`（`TrustedBot.defaults()`：Google、Bing、Yahoo、Yandex、Facebook、Twitter）、`deny_impostors=True`、`lookups_per_client=10` 與 `lookups_total=100`（每分鐘；設為 `None` 表示不設整體上限）、`remember_verified=3600`、`remember_impostors=300`、`ipv6_prefix=64`。 |
| `HoneypotRule` | 陷阱檔案或陷阱集合 | `ban_seconds=86400`（設為 `None` 表示永久）、`crawlers=()`、`ban_cross_site=False`。請參閱[誘捕陷阱](honeypot.md)。 |
| `ProbeRule` | 探測目錄 | `ban_seconds=86400`、`ban_after=3`、`ban_window=600`、`crawlers=()`、`ban_cross_site=False`、`routes=None`。請參閱[掃描器探測](scanner-probes.md)。 |
| `UserAgentRule` | | `deny=()`（純文字片段，不區分大小寫）、`deny_empty=False`。 |
| `HeaderRule` | | `deny=None`（標頭名稱對應到片段）、`require=()`（必須送出的標頭，例如 `Accept-Language`）。 |
| `RdnsRule` | 解析器 | `deny=()`（網域）、`require_hostname=False`、`require_forward_match=False`。未設定任何選項時，它不會進行任何查詢。 |
| `FrequencyFilter` | 計數器儲存區、時鐘 | `per_second`、`per_minute`、`per_hour`、`per_day`，預設皆為 `None`（關閉）；`ipv6_prefix=64`。 |
| `CookieFilter` | 計數器儲存區、時鐘 | `name="ssjd"`、`value="1"`、`limit=5`、`window=3600`、`ipv6_prefix=64`。請參閱 [JavaScript Cookie](javascript-cookie.md)。 |
| `RefererFilter` | 計數器儲存區、時鐘 | `limit=10`、`window=3600`、`ipv6_prefix=64`。 |
| `MultiSessionFilter` | 計數器儲存區 | `limit=5`、`window=3600`、`ipv6_prefix=64`。 |
| `SessionLimitFilter` | 計數器儲存區 | `limit=1000` 位同時在線訪客、`period=300`（自最後一次請求起算的秒數）、`ipv6_prefix=64`。 |

除了管線之外，`Firewall` 還接受以下引數：

| 引數 | 作用 |
|---|---|
| `events` | 事件分派器，用於日誌與[警示通知](alerts.md)。`EventDispatcher` 是一個最精簡的實作。 |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`：封鎖收到驗證挑戰的訪客，直到其通過驗證碼為止。請參閱[封鎖](how-it-works.md#bans)。 |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`：儲存誘捕陷阱、掃描器探測與您自訂階段所要求的封鎖。若未提供 `counters`，會在第一次請求時就封鎖，而不會等到 `ban_after`。 |
| `clock` | 事件時間所使用的時鐘；預設為 `SystemClock`。 |

以下是完整的管線，依照 Shieldon 各階段合理的順序排列，並使用 PHP 套件的預設限制：

```python
from shieldon.dns.system_resolver import SystemResolver
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        TrustedBotRule(SystemResolver(), counters, clock),
        HoneypotRule(TrapFile("/var/lib/myapp/shieldon-honeypot.json")),
        ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
        UserAgentRule(deny=["Ahrefs", "MJ12bot", "SemrushBot", "DotBot"]),
        HeaderRule(require=["Accept"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
        CookieFilter(counters, clock),
        RefererFilter(counters, clock),
        MultiSessionFilter(counters),
        SessionLimitFilter(counters, limit=1000),
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

不需要的階段直接省略即可：不在清單中的階段不會耗費任何資源。每個建構函式都會檢查自己的選項，遇到不合適的值時會引發 `ValueError`（或 `TypeError`），因此打錯字會讓處理程序在啟動時就停止，而不會悄悄削弱防火牆。

## 執行期設定 {#run-time-settings}

`SettingsSchema.defaults()` 列出了可在執行期間變更的設定，以及每項設定接受的值。其鍵名沿用 PHP 套件的設定：

| 鍵名 | 內容 |
|---|---|
| `rules.ip.allow`、`rules.ip.deny`、`rules.ip.deny_all` | IP 規則的名單。 |
| `rules.user_agent.*`、`rules.header.require`、`rules.rdns.*`、`rules.trusted_bots.deny_impostors` | 其他規則的選項。 |
| `filters.frequency.per_second` ... `per_day`、`filters.cookie.*`、`filters.referer.*`、`filters.multi_session.*`、`filters.session_limit.*` | 各個過濾器的限制與時間窗。 |
| `bans.temporary_seconds`、`bans.escalation.*` | 暫時封鎖的時長與升級封鎖。 |
| `honeypot.*`、`probes.*` | 誘捕陷阱與掃描器探測的封鎖、群組、模式與例外。 |
| `captcha.driver`、`pages.show_reason`、`pages.contact_url`、`logs.retention_days`、`notifications.events` | 驗證碼驅動程式的名稱、頁面的選項、日誌保留天數，以及警示通知的事件。 |
| `pipeline.order`、`pipeline.enabled`、`pipeline.disabled` | 各階段的順序與開關；請參閱[規則元件](rule-components.md)。 |
| `edge.*` | [邊緣防火牆](edge-firewalls.md)，包含其憑證。 |

Shieldon 負責儲存並檢查這些值；您的程式碼則在建構各個階段時讀取它們（見下文），因此您從未讀取的鍵名不會改變任何事。任何指定類別、連線或檔案的設定都刻意維持靜態：設定絕不能載入程式碼。已儲存的值存放在 `SettingsRepository` 中，例如 `SqlSettingsRepository`。

`Settings.resolve()` 會提供目前生效的設定：也就是您的靜態設定（巢狀 dict）再疊加上已儲存的值，每一項都經過型別轉換與檢查。來自環境變數的字串會依其型別讀取（"60" 讀作 60，"false" 讀作 False）；不合適的值會引發 `InvalidSetting`（一種 `ValueError`，其 `key` 會指出是哪一項設定），而不會被略過，因此打錯字絕不會在無人察覺的情況下削弱防火牆。

```python
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
static = {"filters": {"frequency": {"per_second": 5, "per_minute": 60}}}

settings = Settings.resolve(static, store.all(), schema)
per_minute = settings.nullable_integer("filters.frequency.per_minute")
```

請根據目前生效的設定建構您的階段，如此一來，在執行期間做出的變更就會從下一筆請求開始生效，作法如下。

### 變更設定 {#changing-a-setting}

`UpdateSettings` 負責變更設定。它只接受結構描述（schema）中的鍵名，每一項都會經過型別轉換，且結果會在寫入任何資料之前先疊加到靜態設定上進行解析，因此會讓下一筆請求出錯的值會在這裡就被拒絕：

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` 會在寫入任何資料之前，以即將生效的設定與變更的鍵名來呼叫；引發 `ValueError` 即可拒絕這次變更（例如您沒有對應金鑰的驗證碼驅動程式）。
- 為它提供事件分派器（`events=`），它就會在每次變更後分派 `SettingsUpdated`。
- 使用 `schema.with_settings(...)` 加入您自己的設定；請參閱[擴充功能](extending.md#your-own-settings)。

### 不重新啟動即套用變更 {#applying-changes-without-a-restart}

中介軟體可以接受一個函式來取代 `Guard`，並在每筆請求時呼叫它一次（ASGI 版本會在 worker 執行緒中呼叫）。請在該函式中根據目前生效的設定建構 Guard，保存起來，並在設定變更時捨棄它。`SettingsUpdated` 只會在做出變更的那個處理程序中分派，因此需要以時間限制讓其他 worker 跟上：

```python
import threading
import time

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard


def build_guard(settings: Settings) -> Guard:
    """Your stages and Guard, from the settings in force."""
    pipeline = InspectionPipeline(
        [
            IpRule(allow=settings.strings("rules.ip.allow"), deny=settings.strings("rules.ip.deny")),
            RuleListRule(rules, clock),
            FrequencyFilter(
                counters,
                clock,
                per_second=settings.nullable_integer("filters.frequency.per_second"),
                per_minute=settings.nullable_integer("filters.frequency.per_minute"),
            ),
        ]
    )
    firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock))
    captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)

    return Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))


class CurrentGuard:
    """The Guard built from the settings in force, built again when they change."""

    def __init__(self, seconds: float = 30.0) -> None:
        self._seconds = seconds
        self._lock = threading.Lock()
        self._guard: Guard | None = None
        self._built = 0.0

    def __call__(self) -> Guard:
        with self._lock:
            if self._guard is None or time.monotonic() - self._built > self._seconds:
                self._guard = build_guard(Settings.resolve(static, store.all(), schema))
                self._built = time.monotonic()

            return self._guard

    def forget(self, event: SettingsUpdated) -> None:
        with self._lock:
            self._guard = None


current_guard = CurrentGuard()
events = EventDispatcher({SettingsUpdated: [current_guard.forget]})
update = UpdateSettings(store, schema, static, events)

app = AsgiMiddleware(app, current_guard)  # or WsgiMiddleware
```

請將各種儲存區（資料庫連線、計數器儲存區）放在 `build_guard()` 之外並共用它們：只有各個階段與其限制需要重新建構。

### 憑證 {#credentials}

邊緣服務供應商的憑證（`edge.providers.cloudflare.api_token`……）也可以儲存起來，如此不必重新部署就能設定邊緣防火牆。它們會以密封（sealed）形式儲存，絕不以明文存放：請為 `UpdateSettings` 提供一個 `SecretBox`（`secrets=`），也就是一個以您自己的認證加密實作 `seal(secret) -> str` 與 `open(sealed) -> str` 的物件，否則它會拒絕這些憑證。標準函式庫沒有提供認證加密，因此 Shieldon 不內建 `SecretBox`：請在您的應用程式中，以您信任的函式庫撰寫一個，例如 [cryptography](https://cryptography.io/) 的 `Fernet` 或 `AESGCM`，並將金鑰存放在資料庫之外。`settings.secret(key, box)` 會重新開啟密封的值並回傳一個 `Secret`，其 `repr()` 絕不會顯示實際的值；無法開啟的已儲存密鑰（金鑰已變更，或內容遭到竄改）會引發 `UnreadableSecret`，其中只會指出設定名稱，絕不會顯示值。

## 訪客看到的頁面 {#the-pages-visitors-see}

`Guard` 會以 `DefaultPages` 繪製封鎖頁面（403 或 503）與驗證挑戰頁面（403，答錯後為 422）：這些是不使用任何外部資源的純英文頁面。有兩個引數可以變更它們：

- `pages`：一個具有 `blocked(verdict)` 與 `challenge(form, styles, options)` 方法的物件，每個方法都回傳完整的 HTML 文件，讓您以網站自己的風格與語言繪製頁面。`styles` 是驗證碼的樣式表（滑塊拼圖有一份），用於放進 `<head>` 中帶有 `options.nonce` 的 `<style>`。`DefaultPages(show_reason=True)` 會在封鎖頁面上加上原因代碼，例如 `minutely_limit`。
- `form_options`：一個接收訪客與其上一次作答是否失敗的函式，回傳驗證碼的 `FormOptions`：包括語言（`FormOptions("zh-TW")`）、依驅動程式區分的文字（`"image.label"`、`"pow.working"`、`"noscript"`……），以及您的 Content-Security-Policy nonce，驅動程式會將它加在其 `<script>` 與 `<style>` 上。

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages


class SitePages:
    def blocked(self, verdict: Verdict) -> str:
        return "<!doctype html><title>Blocked</title><p>Your request was blocked.</p>"

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        nonce = f' nonce="{options.nonce}"' if options.nonce else ""
        style = f"<style{nonce}>{styles}</style>" if styles else ""
        return f"<!doctype html><title>Check</title>{style}<h1>One moment</h1>{form}"


def form_options(visitor: Visitor, retry: bool) -> FormOptions:
    language = "zh-TW" if (visitor.header("Accept-Language") or "").startswith("zh") else "en"
    return FormOptions(language, nonce=None, retry=retry)


guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=SitePages(), form_options=form_options)
debug_guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=DefaultPages(show_reason=True))
```

## 延伸閱讀 {#see-also}

- [安裝](installation.md)。
- [封鎖、允許與清理](actions.md)：變更規則與設定的動作。
- [擴充功能](extending.md#your-own-settings)：您自己的設定。
