# 扩展开发

[全部文档](README.md)

Shieldon 在几个明确的位置留出了扩展点。本页介绍如何编写并描述自己的阶段、如何在阶段中请求封禁、添加验证码驱动、添加运行时设置，以及替换各种存储。

## 自定义阶段 {#your-own-stage}

阶段可以是任何具有 `inspect(visitor)` 方法的对象，返回 `Verdict` 或 `None`（即 `shieldon.inspection.stage.Stage` 约定）。将它放在检查管道中合适的位置即可。如果该阶段会按访客计数，请同时为它提供 `reset(visitor)` 方法（`Resettable`），以便访客通过验证码后重新开始计数。请为其裁决指定 `Reason.CUSTOM_RULE`，并在 detail 中说明匹配到了哪条规则：日志会同时显示这两项，而内置原因仅保留给内置阶段使用。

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

返回 `None` 表示交给下一个阶段判断。当所有阶段都没有作出裁决时，检查管道的裁决为 `Verdict.undecided_allow()`，其动作为 `Action.ALLOW`：请使用 `is_allowed()` 或其 `action` 来判断裁决，切勿拿它与 `Verdict.allow()` 比较。

阶段在每个请求中都会运行，且运行在该请求的线程中：请保持其开销低廉，并把任何耗时的操作（数据库、DNS）放在缓存之后。遇到无法判断的请求时，它不得抛出异常；由于防火墙采用故障关闭策略，抛出异常的阶段会导致该请求失败。

### 描述你的阶段 {#describing-your-stage}

如果希望为阶段指定名称、描述、选项以及它会作出的裁决，请改为继承 `DescribedStage`：它的类方法 `describe()` 可以在不构建该阶段的情况下读取，因此关闭的阶段不会带来任何开销。ID 就是已保存的顺序中所使用的名称（以小写字母开头，后接小写字母、数字、`_`、`.` 和 `-`，最多 64 个字符），因此一旦发布请保持不变；[顺序检查](rule-components.md#the-order-check)会根据阶段的类别、裁决和开销来评估它。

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

`settings` 列出属于该阶段选项的运行时设置键前缀（[自定义设置](#your-own-settings)），供你自己的管理页面显示在该阶段旁边。`StageCost.MEMORY` 告诉 `PipelineTrial` 可以在示例请求上运行该阶段；只有当该阶段仅读取请求本身且不保存任何内容时才应如此声明。

### 请求封禁 {#asking-for-a-ban}

阶段可以像蜜罐和扫描器探测那样请求防火墙封禁访客：返回 `Verdict.deny(reason, ban=BanRequest.for_seconds(3600))`（或 `BanRequest.for_good()`），并在描述中设置 `bans=True`，这样当它被排在会放行访客的阶段之上时，顺序检查就会发出警告。`BanRequest.for_seconds(3600).waiting_for(3, 600)` 会等到该地址在 600 秒内发出第三次此类请求才封禁，计数保存在你传给 `RequestedBans` 的计数器存储中。内部地址绝不会被封禁，手动封禁也不会被替换。此类封禁会以 `stage_ban` 发送[告警](alerts.md)；永久封禁则会推送至[边缘防火墙](edge-firewalls.md)。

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

## 自定义验证码 {#your-own-captcha}

驱动可以是任何具有以下两个方法的对象：`form(visitor, options)` 返回要放入质询表单的字段 HTML，`verify(visitor, input)` 判断提交的字段是否通过验证（即 `CaptchaInterface` 约定）。如果其表单需要样式表，请继承 `HasStyles`（只有一个方法 `styles()`）；中间件会将其放入质询页面的 `<head>` 中。像其他驱动一样把它传给 `Guard`：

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

真正的驱动会把答案绑定到访客并且只允许使用一次，就像自托管驱动借助签名令牌和计数器存储所做的那样；放入表单的任何内容都要进行转义。

## 自定义设置 {#your-own-settings}

在 schema 中添加设置，即可让你自己的选项在运行时可编辑，并像 Shieldon 自身的设置一样接受校验：

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

将该 schema 传给 `Settings.resolve()` 和 `UpdateSettings`；请参阅[运行时设置](configuration.md#run-time-settings)。

## 其他存储 {#other-stores}

每种存储都是一个约定（`shieldon.contracts` 中的 `typing.Protocol`），因此你自己的存储无需继承任何基类：

| 约定 | Shieldon 提供的实现 | 保存的内容 |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`、`InMemoryRuleRepository` | 封禁与白名单。 |
| `LogRepository` | `SqlLogRepository`、`InMemoryLogRepository` | 被拦截的请求。 |
| `SettingsRepository` | `SqlSettingsRepository`、`InMemorySettingsRepository` | 运行时设置。 |
| `EdgeStateRepository` | `SqlEdgeStateRepository`、`InMemoryEdgeStateRepository` | 边缘同步的运行记录。 |
| `CounterStore` | `SqlCounterStore`、`CacheCounterStore`、`InMemoryCounterStore` | 计数器与池。 |
| `Cache` | 无：请基于你的缓存自行编写，参见[存储](storage.md#a-cache-of-your-own) | `CacheCounterStore` 和 `CachedResolver` 保存的内容。 |
| `ComponentRepository` | 无 | [组件](rule-components.md#components-built-from-data)。 |
| `HostnameResolver` | `SystemResolver`、`CachedResolver` | DNS 查询。 |
| `EventDispatcherInterface` | `EventDispatcher` | 事件：任何具有 `dispatch(event)` 方法的对象。 |

测试套件会对 Shieldon 自带的每种存储运行相同的约定测试；请在包的代码仓库中对你自己的存储也运行这些测试。

## 另请参阅 {#see-also}

- [工作原理](how-it-works.md)：你的阶段所加入的检查管道。
- [规则组件](rule-components.md)：顺序检查与试运行。
- [PORTING.md](../../../PORTING.md)：移植版如何遵循 PHP 源代码。
