# 规则组件

[全部文档](README.md)

在 PHP 版扩展包中，管理面板的“规则组件”页面用于调整各个检查阶段的顺序、控制其开关，以及无需编写代码直接创建新组件。Python 移植版没有管理面板，但提供了该页面所依赖的全部组成部分，因此你可以为自己的管理员提供同样的功能，也可以将其保留在代码中。本页介绍阶段顺序的来源、用于评判顺序的顺序检查、在运行时修改顺序、基于数据构建的组件，以及让请求在检查管道中试运行的功能。各个阶段本身的说明请参阅[工作原理](how-it-works.md)。

## 阶段顺序的来源 {#where-the-order-comes-from}

最简单的检查管道就是你传给 `InspectionPipeline` 的列表：各阶段按该顺序运行，未列出的阶段不产生任何开销。若要在不重新部署的情况下修改顺序，请改用 `PipelineLayout` 描述检查管道：包括你配置的阶段、Shieldon 内置阶段（`BuiltinStages.CLASSES`）以及你的组件，再叠加保存在以下三个运行时设置中的覆盖值：

- `pipeline.order`：顺序，仅当它与默认顺序不同时才会存储。
- `pipeline.enabled` 与 `pipeline.disabled`：相对于默认状态被开启或关闭的阶段。从未切换过开关的阶段继续跟随配置。

每次编排布局时，它们都会与配置合并：

- 如果没有任何存储值，则按配置中的顺序运行所配置的阶段。配置中未列出的 Shieldon 内置阶段也会被列出（处于关闭状态），位置紧随默认顺序中其前一个内置阶段之后；组件位于第一个过滤器之前，同样处于关闭状态。
- 已存储的顺序会被保留。此后新增的阶段（添加到配置中的类、新组件）会被放在默认顺序中其前一个阶段之后；已不存在的阶段会被跳过，并列在 `layout.unknown` 中。
- 位于 `pipeline.disabled` 中的阶段关闭，位于 `pipeline.enabled` 中的阶段开启，其余阶段只要在配置中列出即处于开启状态。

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

只有处于开启状态的阶段才会被构建，因此关闭的阶段永远不会执行其构造函数，其错误的选项也不会影响正常请求。`layout.entries` 列出所有阶段（无论开启与否）及其描述（名称、判断内容、单次请求开销），这正是你自己的管理页面应当展示的内容。对于你自己编写的阶段，请为其 `PipelineEntry` 指定来源 `StageSource.APP`。

## 顺序检查 {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` 会按顺序评判处于开启状态的阶段并返回检查结果；`finding.is_error()` 表示哪些结果必须拒绝。只有明确声明了自身属性的阶段（[`DescribedStage`](extending.md#describing-your-stage)）才会参与评判。

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

以下规则基于阶段声明的行为特性，适用于所有阶段：

| 检查结果 | 级别 | 原因 |
|---|---|---|
| 可以放行的阶段排在过滤器之后 | Shieldon 内置阶段为 error；组件或应用自定义阶段为 warning | 它放行的访客会先被计数，并可能先被质询。组件可能是有意为之（先对所有人计数，再让某个 API 跳过 Cookie 检查）。 |
| 会拒绝或质询（非过滤器且不能放行）的阶段排在过滤器之后 | warning | 请求会先被计数，过滤器可能抢先对其发起质询或封禁。 |
| 不能放行的 DNS 查询排在更轻量的拒绝阶段之前 | warning | 本可由轻量阶段直接拒绝的请求却消耗了一次 DNS 查询。 |
| 所有阶段均处于关闭状态 | warning | 所有请求都会被放行。 |

另一类规则按阶段 ID 保护管理员对 Shieldon 内置阶段的预期：

| 检查结果 | 级别 | 原因 |
|---|---|---|
| 已存储规则（`rule_list`）排在除 IP 规则及可放行阶段（见下一行）之外的其他拦截阶段（非过滤器）之后 | error | 通过 `AllowIp` 允许的地址仍可能被拦截。 |
| 除 IP 规则外，可放行的阶段排在已存储规则之前 | 可信爬虫为 error；组件或应用自定义阶段为 warning | 被它放行的请求会绕过手动封禁和临时封禁。 |
| IP 规则（`ip`）排在除已存储规则之外的其他拦截阶段之后 | error | 其允许列表将不再优先生效。 |
| 已存储规则排在 IP 规则之前 | warning | 封禁会优先于 IP 允许列表生效。 |
| 可放行的组件或应用自定义阶段排在 IP 规则之前 | warning | 被它放行的请求会跳过 IP 拒绝列表。 |
| 除 IP 规则、已存储规则及请求封禁的阶段外，会拦截（非过滤器）且不能放行的阶段排在可信爬虫之前 | warning | 它命中的真实搜索引擎在经过验证之前就会被拦截。 |
| 请求封禁的阶段（蜜罐、扫描器探测）排在除 IP 规则和已存储规则之外的可放行阶段之前 | warning | 原本会被该阶段放行的对象（如可信爬虫）反而会被封禁。 |
| 在线人数限制运行时，前面没有频率过滤器 | warning | 丢弃 Cookie 的机器人每次请求都会占用一个在线名额。 |
| 临时封禁开启时关闭了已存储规则 | warning | 封禁记录虽被保存，却没有任何阶段据此执行拦截。 |

因此，请将[蜜罐](honeypot.md#where-it-sits-in-the-order)和[扫描器探测](scanner-probes.md#hits-that-do-not-ban)保留在 IP 规则、已存储规则和可信爬虫之后。

会放宽防火墙限制的警告（可放行的组件或应用阶段排在已存储规则或 IP 规则之前、临时封禁开启时关闭了已存储规则、所有阶段均关闭）会通过 `finding.problem.needs_confirmation()` 标明：你自己的管理页面在保存这类修改之前，应像 PHP 版面板那样要求再次输入密码。

## 在运行时修改顺序 {#changing-the-order-at-run-time}

`ArrangePipeline` 用于存储新的顺序和开关状态：首先运行顺序检查，包含 error 的顺序会抛出 `PipelineRefused`（其 `findings` 说明原因），且不会存储任何内容；否则只把与配置不同的部分通过 [`UpdateSettings`](configuration.md#changing-a-setting) 写入，因此每台服务器都会从下一次请求开始读取到新值：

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

`order` 需要列出每个阶段各一次，`disabled` 则列出之后处于关闭状态的所有阶段；未列入其中的阶段都会被开启。

`layout.reset()` 返回没有任何存储值时的布局，`layout.to_settings()` 则针对你自己的布局返回需要存储的值和需要清除的键。两个人同时保存时，各自都可能单独通过检查；如果你的管理页面允许这种情况，请在修改操作外自行加锁。

## 基于数据构建的组件 {#components-built-from-data}

组件是由数据而非代码构建的阶段：包括名称、用途、1 到 20 个条件、请求需满足全部条件还是任一条件，以及随后对请求执行放行、拒绝或质询。`ComponentStage` 会在检查管道中它所在的位置以 `component:<id>` 的身份运行它。条件可以读取路径（等于、以……开头、匹配通配模式）、请求方法、请求头（已发送、等于、包含）、User-Agent（包含、等于）或地址（位于某个 IPv4 或 IPv6 网段内），并且可以取反。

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

`Component.from_dict()` 会校验所有内容，遇到不符合要求的数据（例如被手动编辑过的记录）时抛出 `InvalidComponent`（一个 `ValueError`，其 `field` 指明出错的字段）。若要让组件参与布局，请为每个组件提供 `PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)`；新组件初始处于关闭状态。请将组件保存在你自己实现的、遵循 `ComponentRepository` 约定的存储中（最多 100 个，即 `Component.MAX_COMPONENTS`）。

### 路径匹配规则 {#how-a-path-is-matched}

- 请求路径会以两种形式读取，两者都只解码一次：一种与路由器的匹配方式相同（`Visitor.router_path`：先去掉末尾的 `/` 再解码，因此开头的 `//`、`.`、`..` 以及编码后的 `/` 都会保留），另一种是解析后的形式（`Visitor.normalized_path`），上述片段会被折叠消除。因此 `/%61dmin` 和 `/admin/` 无论哪种形式都是 `/admin`；而 `/x/../admin`、`//admin` 和 `/admin%2F` 在路由器看来是其他路由，解析后则都是 `/admin`。由于放行需要两种形式都满足条件，这种做法偏向安全。“以……开头”绝不会把空片段视为该路径之下，因此 `/webhooks//x` 不属于 `/webhooks` 之下。
- 拒绝或质询的组件只要在任一种形式下满足条件就会命中，因此针对 `/admin` 的拒绝规则依然会拦截 `/x/../admin`；放行的组件则必须在两种形式下都满足条件才会命中，因此 `/x/../webhooks` 或 `/webhooks/../admin` 无法借用为 `/webhooks` 编写的放行规则。取反的路径条件也遵循同样的规则。
- 条件中的路径应以解析后的形式书写（已解码，不含 `//`、`.`、`..`，也不以 `/` 结尾）。
- “等于”比较完整路径；“以……开头”按路径段边界匹配，因此 `/webhooks` 会匹配 `/webhooks` 和 `/webhooks/github`，但不会匹配 `/webhooksevil`；通配模式中的 `*` 代表任意长度的字符序列，包括 `/`。
- 方法为 `GET` 的条件同时也会匹配 `HEAD`，因为所有框架都会像处理 `GET` 一样响应它。

组件不支持正则表达式，因此条件无法被构造得很慢；每个通配模式最多包含 8 个 `*`。被组件拦截的请求会以 `custom_rule` 为原因，并以组件名称作为详情。组件无法读取查询字符串或请求体（`Visitor` 不保存这两项数据）。如果所需逻辑无法用条件表达，请编写[自定义阶段](extending.md#your-own-stage)。

## 试运行请求 {#try-a-request}

`PipelineTrial` 会让一个示例请求在某个布局中运行，并说明最终由哪个阶段作出判定以及原因。只有在内存中完成检查的阶段才会运行（IP、User-Agent 和请求头规则、蜜罐、扫描器探测、组件，以及声明了这一点的自定义阶段）：已存储规则、可信爬虫、反向 DNS 规则和过滤器都会被跳过，因此试运行不会计数、不会写入存储，也不会发起任何查询。

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## 延伸阅读 {#see-also}

- [工作原理](how-it-works.md)：各阶段及其判定结果。
- [扩展开发](extending.md)：自定义阶段，它们同样会参与布局和顺序检查。
- [配置](configuration.md#run-time-settings)：布局所读取的设置。
