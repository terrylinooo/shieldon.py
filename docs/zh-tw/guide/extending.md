# 擴充功能

[所有文件](README.md)

Shieldon 在幾個明確的擴充點上設計為可自由擴充。本頁介紹如何撰寫自訂檢查階段並為其提供描述、從階段中請求封鎖、新增 CAPTCHA 驅動程式、加入執行階段設定，以及替換儲存區。

## 自訂檢查階段 {#your-own-stage}

階段是任何具有 `inspect(visitor)` 方法、回傳 `Verdict` 或 `None` 的物件（即 `shieldon.inspection.stage.Stage` 契約）。請將它放到管線中適當的位置。若您的階段會依訪客計數，請同時提供 `reset(visitor)` 方法（`Resettable`），讓通過 CAPTCHA 的訪客能將計數歸零。請為判決指定 `Reason.CUSTOM_RULE`，並在詳細說明中寫明觸發了哪條規則：日誌會同時顯示這兩項資訊，而內建的判決原因則保留給內建階段使用。

```python
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class BlockWpLoginProbes:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.path.startswith("/wp-login.php"):
            return Verdict.deny(Reason.CUSTOM_RULE, "probe for WordPress")
        return None


pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BlockWpLoginProbes()]
)
```

回傳 `None` 代表交由下一個階段決定。若所有階段皆未做出決定，管線的判決為 `Verdict.undecided_allow()`，其動作為 `Action.ALLOW`：判斷判決時請使用 `is_allowed()` 或檢查其 `action`，絕不要直接與 `Verdict.allow()` 比較。

階段會在每個請求中、於該請求的執行緒內執行：請保持輕量，任何較慢的操作（資料庫、DNS）都應放在快取之後。遇到無法判斷的請求時，階段不得拋出例外；由於防火牆採用失效關閉設計，拋出例外的階段會讓該請求失敗。

### 描述您的階段 {#describing-your-stage}

若想為階段提供名稱、說明、所屬選項與可能的判決結果，請改為繼承 `DescribedStage`：系統會在不建構該階段的情況下讀取它的類別方法 `describe()`，因此關閉的階段不會帶來任何開銷。其中的 id 是儲存順序時所使用的名稱（須以小寫字母開頭，後接小寫字母、數字、`_`、`.` 與 `-`，最多 64 個字元），發佈後請勿更動；[順序檢查](rule-components.md#the-order-check)會依據階段的類型、判決與成本來評估它。

```python
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription


class BlockCountries(DescribedStage):
    def __init__(self, country_of, blocked: set[str]) -> None:
        self._country_of = country_of  # your GeoIP lookup: an address to a country code
        self._blocked = blocked

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="app.countries",
            name="Countries",
            description="Denies requests from the blocked countries. One GeoIP lookup in memory.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["app.countries."],
            translations={"zh_TW": {"name": "國家"}},
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        country = self._country_of(visitor.ip)
        if country in self._blocked:
            return Verdict.deny(Reason.CUSTOM_RULE, f"country {country}")
        return None


stage = BlockCountries(lambda ip: "XX", {"XX"})
```

`settings` 列出屬於該階段選項的執行階段設定鍵前綴（[自訂設定](#your-own-settings)），方便您自建的管理頁面將它們顯示在該階段旁。`StageCost.MEMORY` 會告訴 `PipelineTrial` 可以拿範例請求來執行該階段；只有當階段僅讀取請求本身、且不保存任何資料時，才應如此宣告。

### 請求封鎖 {#asking-for-a-ban}

階段可以要求防火牆封鎖訪客，就像蜜罐與掃描器探測所做的一樣：回傳 `Verdict.deny(reason, ban=BanRequest.for_seconds(3600))`（或 `BanRequest.for_good()`），並在描述中設定 `bans=True`，讓順序檢查在該階段位於會放行訪客的階段上方時發出警告。`BanRequest.for_seconds(3600).waiting_for(3, 600)` 會等到該位址在 600 秒內發出第三次這類請求才封鎖，次數計入您交給 `RequestedBans` 的計數器儲存區。內部位址絕不會被封鎖，手動封鎖也不會被取代。此類封鎖會以 `stage_ban` 發送[警示](alerts.md)；永久封鎖則會推送至[邊緣防火牆](edge-firewalls.md)。

```python
from shieldon.inspection.ban_request import BanRequest
from shieldon.rules.requested_bans import RequestedBans


class BanXmlRpc:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.normalized_path == "/xmlrpc.php" and visitor.method == "POST":
            ban = BanRequest.for_seconds(3600).waiting_for(3, 600)
            return Verdict.deny(Reason.CUSTOM_RULE, "xmlrpc", ban=ban)
        return None


firewall = Firewall(
    InspectionPipeline([IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BanXmlRpc()]),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

## 自訂 CAPTCHA {#your-own-captcha}

驅動程式是任何具有 `form(visitor, options)` 與 `verify(visitor, input)` 方法的物件：前者回傳要放進驗證表單的欄位 HTML，後者判斷送出的欄位是否通過驗證（即 `CaptchaInterface` 契約）。若表單需要樣式表，請繼承 `HasStyles`（只有一個方法 `styles()`）；中介層會將其放入驗證頁面的 `<head>` 中。像其他驅動程式一樣將它交給 `Guard`：

```python
from collections.abc import Mapping

from shieldon.captcha.form_options import FormOptions


class QuestionCaptcha:
    """A question only a person who read the page could answer."""

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        label = options.text("question.label", "What is the name of this site?")
        return f'<label>{label} <input name="answer" required></label>'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return str(input.get("answer", "")).strip().lower() == "example"


guard = Guard(firewall, captcha=QuestionCaptcha(), resolve=ResolveChallenge(rules, pipeline))
```

實際使用的驅動程式應將答案綁定到訪客並只能使用一次，就像自架的驅動程式透過簽章權杖與計數器儲存區所做的那樣；放進表單的任何內容都必須經過跳脫處理。

## 自訂設定 {#your-own-settings}

將設定加入 schema，即可讓您自己的選項在執行階段編輯，並與 Shieldon 的設定一樣經過檢查：

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

請將此 schema 交給 `Settings.resolve()` 與 `UpdateSettings`；請參閱[執行階段設定](configuration.md#run-time-settings)。

## 其他儲存區 {#other-stores}

每種儲存區都是一個契約（`shieldon.contracts` 中的 `typing.Protocol`），因此自訂儲存區不需要任何基底類別：

| 契約 | Shieldon 內建實作 | 保存內容 |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`、`InMemoryRuleRepository` | 封鎖與允許。 |
| `LogRepository` | `SqlLogRepository`、`InMemoryLogRepository` | 被攔截的請求。 |
| `SettingsRepository` | `SqlSettingsRepository`、`InMemorySettingsRepository` | 執行階段設定。 |
| `EdgeStateRepository` | `SqlEdgeStateRepository`、`InMemoryEdgeStateRepository` | 邊緣同步的執行紀錄。 |
| `CounterStore` | `SqlCounterStore`、`CacheCounterStore`、`InMemoryCounterStore` | 計數器與配額池。 |
| `Cache` | 無：請針對您的快取自行撰寫，參閱[儲存](storage.md#a-cache-of-your-own) | `CacheCounterStore` 與 `CachedResolver` 保存的資料。 |
| `ComponentRepository` | 無 | [元件](rule-components.md#components-built-from-data)。 |
| `HostnameResolver` | `SystemResolver`、`CachedResolver` | DNS 查詢。 |
| `EventDispatcherInterface` | `EventDispatcher` | 事件：任何具有 `dispatch(event)` 方法的物件。 |

測試套件會對 Shieldon 內建的每個儲存區執行相同的契約測試；請從套件的儲存庫取得這些測試，也對您的儲存區執行一遍。

## 延伸閱讀 {#see-also}

- [運作原理](how-it-works.md)：您的階段所加入的管線。
- [規則元件](rule-components.md)：順序檢查與模擬執行。
- [PORTING.md](../../../PORTING.md)：移植版如何追隨 PHP 原始碼。
