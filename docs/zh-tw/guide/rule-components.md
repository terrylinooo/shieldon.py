# 規則元件

[所有文件](README.md)

在 PHP 套件中，管理面板的「規則元件」頁面可以調整檢測階段的順序、切換開關，並且免寫程式碼建立新元件。Python 移植版沒有管理面板，但提供了該頁面所依賴的每一個部件，因此您可以為自己的管理員提供相同的功能，或是直接保留在程式碼中。本頁說明順序的來源、判斷順序是否合理的順序檢查、在執行期間變更順序、以資料建立的元件，以及針對管線試跑單筆請求的模擬執行功能。關於各階段本身的說明，請參閱[運作原理](how-it-works.md)。

## 順序的來源 {#where-the-order-comes-from}

最簡單的管線就是您傳給 `InspectionPipeline` 的清單：各階段依照該順序執行，而您沒有列入的階段不會消耗任何資源。若要不經部署就能變更順序，請改用 `PipelineLayout` 描述管線：包含您設定的階段、Shieldon 內建的階段（`BuiltinStages.CLASSES`）以及您的元件，再加上儲存在三個執行期間設定中、覆蓋於其上的變更：

- `pipeline.order`：順序，僅在與預設不同時才會儲存。
- `pipeline.enabled` 與 `pipeline.disabled`：相對於預設狀態被開啟或關閉的階段。從未切換過的階段會持續跟隨組態設定。

每次您排列配置時，這些設定都會與組態設定合併：

- 若尚未儲存任何變更，已設定的階段會依其順序執行。組態設定未列出的 Shieldon 內建階段也會列出（狀態為關閉），排在預設順序中其前一個內建階段之後；元件則排在第一個過濾器之前，狀態為關閉。
- 已儲存的順序會被保留。之後才新增的階段（加入組態設定的類別、新的元件）會被安插在預設順序中其前一個階段之後；已不存在的階段會被略過，並列在 `layout.unknown` 中。
- 位於 `pipeline.disabled` 中的階段為關閉，位於 `pipeline.enabled` 中者為開啟，其餘階段則在組態設定有列出時開啟。

```python
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
settings = Settings.resolve({}, store.all(), schema)

# How each stage is built when it is switched on.
factories = {
    IpRule: lambda: IpRule(allow=config.IP_ALLOW),
    RuleListRule: lambda: RuleListRule(rules, clock),
    ProbeRule: lambda: ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
    UserAgentRule: lambda: UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
    FrequencyFilter: lambda: FrequencyFilter(counters, clock, per_second=5, per_minute=60),
}


def entry(stage_class: type) -> PipelineEntry:
    return PipelineEntry(stage_class.describe(), StageSource.BUILTIN, True, stage_class)


layout = PipelineLayout.arrange(
    [entry(stage_class) for stage_class in factories],  # configured, in this order
    [entry(stage_class) for stage_class in BuiltinStages.CLASSES],
    [],  # components, below
    settings.get("pipeline.order"),
    settings.strings("pipeline.enabled"),
    settings.strings("pipeline.disabled"),
)


def build(entry: PipelineEntry):
    if entry.component is not None:
        return ComponentStage(entry.component)
    return factories[entry.stage_class]()


pipeline = InspectionPipeline([build(entry) for entry in layout.enabled()])
```

只有處於開啟狀態的階段才會被建構，因此關閉的階段永遠不會執行其建構子，就算其選項設定有誤也不會影響請求。`layout.entries` 會列出每個階段（無論開啟或關閉）及其描述（名稱、判定對象、每次請求的成本），這正是您自己的管理頁面要顯示的內容。若是您自己的階段，請將其 `PipelineEntry` 的來源設為 `StageSource.APP`。

## 順序檢查 {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` 會依序審查處於開啟狀態的階段並回傳檢查結果；`finding.is_error()` 會指出哪些必須拒絕。只有明確宣告自身行為的階段（[`DescribedStage`](extending.md#describing-your-stage)）才會納入審查。

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

部分規則根據階段所宣告的行為套用於所有階段：

| 檢查結果 | 層級 | 原因 |
|---|---|---|
| 可允許請求的階段排在過濾器下方 | Shieldon 內建階段為錯誤，元件或應用程式階段為警告 | 該階段放行的訪客會先被計數，並可能先被要求通過驗證挑戰。元件有時可能是刻意如此（先計數所有人，再讓某個 API 略過 Cookie 檢查）。 |
| 會拒絕或發出驗證挑戰（非過濾器，且無法允許請求）的階段排在過濾器下方 | 警告 | 請求會先被計數，而過濾器可能會搶先對它發出驗證挑戰或予以封鎖。 |
| 無法允許請求的 DNS 查詢排在較低成本、會拒絕請求的階段之前 | 警告 | 原本低成本階段就能直接拒絕的請求，卻要先花一次 DNS 查詢。 |
| 所有階段皆為關閉 | 警告 | 所有請求都會被直接放行。 |

其他規則則依據階段 ID，保護管理員對 Shieldon 內建階段的預期：

| 檢查結果 | 層級 | 原因 |
|---|---|---|
| 已儲存的規則（`rule_list`）排在會攔截請求的階段（非過濾器）下方，IP 規則與可允許請求的階段（見下一列）除外 | 錯誤 | 以 `AllowIp` 允許的位址仍可能被攔截。 |
| IP 規則以外、可允許請求的階段排在已儲存的規則上方 | 受信任的爬蟲為錯誤，元件或應用程式階段為警告 | 它放行的對象會略過手動封鎖與暫時封鎖。 |
| IP 規則（`ip`）排在已儲存的規則以外、會攔截請求的階段下方 | 錯誤 | 其允許名單不再具有優先權。 |
| 已儲存的規則排在 IP 規則上方 | 警告 | 封鎖會優先於 IP 允許名單。 |
| 可允許請求的元件或應用程式階段排在 IP 規則上方 | 警告 | 它放行的對象會略過 IP 拒絕名單。 |
| 會攔截請求（非過濾器）且無法允許請求的階段（IP 規則、已儲存的規則與會要求封鎖的階段除外）排在受信任的爬蟲上方 | 警告 | 它所比對到的真正搜尋引擎會在驗證身分之前就被攔截。 |
| 會要求封鎖的階段（蜜罐陷阱、掃描探測）排在 IP 規則與已儲存的規則以外、可允許請求的階段上方 | 警告 | 原本會被該階段放行的對象（例如受信任的爬蟲）反而會遭到封鎖。 |
| 線上人數限制的上方沒有頻率過濾器 | 警告 | 丟棄 Cookie 的機器人每次請求都會占用一個名額。 |
| 暫時封鎖開啟時，已儲存的規則卻是關閉的 | 警告 | 封鎖會被儲存，卻沒有任何階段依此處理。 |

因此，請將[蜜罐陷阱](honeypot.md#where-it-sits-in-the-order)與[掃描探測](scanner-probes.md#hits-that-do-not-ban)放在 IP 規則、已儲存的規則與受信任的爬蟲下方。

會放寬防火牆的警告（排在已儲存的規則或 IP 規則上方、可允許請求的元件或應用程式階段；暫時封鎖開啟時已儲存的規則卻是關閉的；所有階段皆為關閉）會透過 `finding.problem.needs_confirmation()` 指出：您自己的管理頁面在儲存這類變更前，應如同 PHP 面板一樣要求再次輸入密碼。

## 在執行期間變更順序 {#changing-the-order-at-run-time}

`ArrangePipeline` 會儲存新的順序與開關狀態：先執行審查，若順序含有錯誤就會引發 `PipelineRefused`（其 `findings` 會說明原因），且不會儲存任何內容；否則只會透過 [`UpdateSettings`](configuration.md#changing-a-setting) 寫入與組態設定不同的部分，讓每台伺服器從下一筆請求開始讀取：

```python
from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.pipeline_refused import PipelineRefused

update = UpdateSettings(store, schema, {})
order = layout.ids()  # every stage id, once, in the new order
# Every stage to switch off: those off now, and the user agent rule.
disabled = [entry.id() for entry in layout.entries if not entry.enabled] + ["user_agent"]

try:
    layout, warnings = ArrangePipeline(update)(layout, order, disabled, temporary_bans=True)
except PipelineRefused as refused:
    print([finding.problem.value for finding in refused.findings])
```

`order` 會列出每個階段各一次，`disabled` 則列出變更後處於關閉狀態的每個階段；未列入其中的階段會被開啟。

`layout.reset()` 會回傳沒有任何儲存變更的配置，`layout.to_settings()` 則會針對您自己的配置，回傳要儲存的值以及要清除的鍵。兩個人同時儲存時，各自都可能單獨通過檢查；如果您的管理頁面允許這種情況，請在變更前後自行加上鎖定。

## 以資料建立的元件 {#components-built-from-data}

元件是以資料而非程式碼建立的階段：包含名稱、用途、1 到 20 個條件、請求必須符合全部條件或任一條件，然後允許、拒絕請求或發出驗證挑戰。`ComponentStage` 會在管線中元件自己的位置以 `component:<id>` 的身分執行它。條件可以讀取路徑（等於、開頭為、符合樣式）、HTTP 方法、標頭（有送出、等於、包含）、User-Agent（包含、等於）或位址（位於某個 IPv4 或 IPv6 範圍內），並且可以反向判斷。

```python
import json

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator

admin = Component(
    1,
    "Admin area",
    "Challenges the admin area from outside the office.",
    ComponentMatch.ALL,
    ComponentAction.CHALLENGE,
    [
        Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin"),
        Condition(ConditionField.IP, ConditionOperator.IN_RANGE, "203.0.113.0/24", negate=True),
    ],
)

# The same component, as stored: to_dict() and from_dict() are JSON-safe.
stored = json.dumps(admin.to_dict())
admin = Component.from_dict(json.loads(stored), id=1)

pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), ComponentStage(admin)]
)
```

`Component.from_dict()` 會檢查所有內容，遇到不符合格式的資料（例如手動編輯過的資料列）時會引發 `InvalidComponent`（一個 `ValueError`，其 `field` 會指出哪裡有問題）。若要讓元件納入配置，請為每個元件提供 `PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)`；新元件一開始處於關閉狀態。請將元件保存在您自己實作 `ComponentRepository` 介面的儲存區中（最多 100 個，即 `Component.MAX_COMPONENTS`）。

### 路徑的比對方式 {#how-a-path-is-matched}

- 請求的路徑會以兩種方式讀取，兩者都只解碼一次：一種是路由器比對時的形式（`Visitor.router_path`：先去掉結尾的 `/` 再解碼，因此開頭的 `//`、`.`、`..` 與經過編碼的 `/` 都會保留），另一種是解析後的形式（`Visitor.normalized_path`），上述部分都會被收合。因此 `/%61dmin` 與 `/admin/` 無論哪種讀法都是 `/admin`，而 `/x/../admin`、`//admin` 與 `/admin%2F` 對路由器而言是其他路由，解析後則是 `/admin`。由於允許請求需要兩種讀法都符合，這樣的做法偏向安全的一方。「開頭為」絕不會把空的路徑區段視為位於該路徑之下，因此 `/webhooks//x` 不算在 `/webhooks` 之下。
- 會拒絕請求或發出驗證挑戰的元件，只要任一種讀法符合其條件即算比對成功，因此 `/x/../admin` 仍會被針對 `/admin` 的拒絕條件攔截；會允許請求的元件則必須兩種讀法都符合才算比對成功，因此 `/x/../webhooks` 或 `/webhooks/../admin` 無法借用為 `/webhooks` 撰寫的允許條件。反向判斷的路徑條件也遵循相同規則。
- 條件中的路徑應以解析後的形式撰寫（已解碼，不含 `//`、`.`、`..` 或結尾的 `/`）。
- 「等於」會比較整個路徑；「開頭為」會在路徑區段的邊界停止，因此 `/webhooks` 會符合 `/webhooks` 與 `/webhooks/github`，但不符合 `/webhooksevil`；樣式中的 `*` 代表任意長度的字元（包含 `/`）。
- 方法為 `GET` 時也會符合 `HEAD`，因為每個框架都會把 `HEAD` 當成 `GET` 來回應。

這裡不使用正規表示式，因此任何條件都不可能變得很慢；一個樣式最多只能有 8 個 `*`。被元件攔截的請求，其原因為 `custom_rule`，詳細資訊則是元件的名稱。元件無法讀取查詢字串或請求內容（`Visitor` 兩者都不保存）。對於條件無法表達的需求，請撰寫[您自己的階段](extending.md#your-own-stage)。

## 試跑一筆請求 {#try-a-request}

`PipelineTrial` 會讓一筆範例請求通過某個配置，並告訴您哪個階段會做出判定以及原因。只有在記憶體中檢查的階段會執行（IP、User-Agent 與標頭規則、蜜罐陷阱、掃描探測、元件，以及宣告自己屬於此類的自訂階段）：已儲存的規則、受信任的爬蟲、反向 DNS 規則與過濾器都會略過，因此試跑不會計數、不會儲存，也不會進行任何查詢。

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## 延伸閱讀 {#see-also}

- [運作原理](how-it-works.md)：各階段及其判定結果。
- [擴充功能](extending.md)：您自己的階段，它們同樣會納入配置與順序檢查。
- [組態設定](configuration.md#run-time-settings)：配置所讀取的設定。
