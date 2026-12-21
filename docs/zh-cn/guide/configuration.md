# 配置

[全部文档](README.md)

Shieldon for Python 通过代码进行配置：你使用各自的选项构建阶段，然后将它们交给 `Firewall`。部分选项也可以在运行时修改，存储在数据库中，并叠加在你的静态配置之上。本页列出每个阶段的选项与默认值、运行时设置以及如何在不重启的情况下使其生效，还有访客看到的页面。

## 各阶段 {#the-stages}

每个选项都是构造函数的参数。下表列出每个阶段所需的依赖，以及它的选项和默认值：

| 阶段 | 依赖 | 选项（默认值） |
|---|---|---|
| `IpRule` | | `allow=()`、`deny=()`、`deny_all=False`。地址与 CIDR 网段，支持 IPv4 和 IPv6。 |
| `RuleListRule` | 规则仓库、时钟 | `escalation=None`：传入 `Escalation(attempts=10, within=5, reset_after=1800)` 可将反复出现的临时封禁升级为永久封禁。 |
| `TrustedBotRule` | 解析器、计数器存储、时钟 | `bots=None`（`TrustedBot.defaults()`：Google、Bing、Yahoo、Yandex、Facebook、Twitter）、`deny_impostors=True`、`lookups_per_client=10` 和 `lookups_total=100`（每分钟；`None` 表示不设全局限制）、`remember_verified=3600`、`remember_impostors=300`、`ipv6_prefix=64`。 |
| `HoneypotRule` | 陷阱文件或陷阱集合 | `ban_seconds=86400`（`None` 表示永久）、`crawlers=()`、`ban_cross_site=False`。请参阅[蜜罐](honeypot.md)。 |
| `ProbeRule` | 探测目录 | `ban_seconds=86400`、`ban_after=3`、`ban_window=600`、`crawlers=()`、`ban_cross_site=False`、`routes=None`。请参阅[扫描器探测](scanner-probes.md)。 |
| `UserAgentRule` | | `deny=()`（纯文本片段，不区分大小写）、`deny_empty=False`。 |
| `HeaderRule` | | `deny=None`（请求头名称映射到片段）、`require=()`（必须发送的请求头，例如 `Accept-Language`）。 |
| `RdnsRule` | 解析器 | `deny=()`（域名）、`require_hostname=False`、`require_forward_match=False`。未设置任何选项时不会进行任何查询。 |
| `FrequencyFilter` | 计数器存储、时钟 | `per_second`、`per_minute`、`per_hour`、`per_day`，默认均为 `None`（关闭）；`ipv6_prefix=64`。 |
| `CookieFilter` | 计数器存储、时钟 | `name="ssjd"`、`value="1"`、`limit=5`、`window=3600`、`ipv6_prefix=64`。请参阅 [JavaScript Cookie](javascript-cookie.md)。 |
| `RefererFilter` | 计数器存储、时钟 | `limit=10`、`window=3600`、`ipv6_prefix=64`。 |
| `MultiSessionFilter` | 计数器存储 | `limit=5`、`window=3600`、`ipv6_prefix=64`。 |
| `SessionLimitFilter` | 计数器存储 | `limit=1000` 个在线访客，`period=300`（访客最后一次请求后的秒数），`ipv6_prefix=64`。 |

除管道之外，`Firewall` 还接受以下参数：

| 参数 | 作用 |
|---|---|
| `events` | 事件分发器，用于日志和[告警通知](alerts.md)。`EventDispatcher` 是一个最简实现。 |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`：封禁被质询的访客，直到其完成验证码。请参阅[封禁](how-it-works.md#bans)。 |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`：存储蜜罐、扫描器探测以及你自己的阶段所请求的封禁。不传入 `counters` 时，会在第一次请求时就封禁，而不是等到达到 `ban_after`。 |
| `clock` | 用于事件时间的时钟；默认为 `SystemClock`。 |

完整的管道，按 Shieldon 各阶段的合理顺序排列，并使用 PHP 包的默认限制：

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

去掉你不需要的阶段即可：不在列表中的阶段不会产生任何开销。每个构造函数都会检查其选项，遇到不合适的值时抛出 `ValueError`（或 `TypeError`），因此拼写错误会让进程在启动时就停止，而不是悄无声息地削弱防火墙。

## 运行时设置 {#run-time-settings}

`SettingsSchema.defaults()` 列出了可以在运行时修改的设置，以及每项设置接受的值。它们的键名沿用 PHP 包的配置：

| 键 | 内容 |
|---|---|
| `rules.ip.allow`、`rules.ip.deny`、`rules.ip.deny_all` | IP 规则的列表。 |
| `rules.user_agent.*`、`rules.header.require`、`rules.rdns.*`、`rules.trusted_bots.deny_impostors` | 其他规则的选项。 |
| `filters.frequency.per_second` ... `per_day`、`filters.cookie.*`、`filters.referer.*`、`filters.multi_session.*`、`filters.session_limit.*` | 各过滤器的限制与统计时间窗口。 |
| `bans.temporary_seconds`、`bans.escalation.*` | 临时封禁的时长与升级封禁。 |
| `honeypot.*`、`probes.*` | 蜜罐和扫描器探测的封禁、分组、模式与例外。 |
| `captcha.driver`、`pages.show_reason`、`pages.contact_url`、`logs.retention_days`、`notifications.events` | 验证码驱动的名称、页面选项、日志保留期限以及告警事件。 |
| `pipeline.order`、`pipeline.enabled`、`pipeline.disabled` | 阶段的顺序及其开关；请参阅[规则组件](rule-components.md)。 |
| `edge.*` | [边缘防火墙](edge-firewalls.md)，包括其凭据。 |

Shieldon 负责存储和检查这些值；你的代码在构建阶段时读取它们（见下文），因此你从不读取的键不会产生任何效果。凡是指定类、连接或文件的内容都刻意保持静态：设置绝不能加载代码。存储的值保存在 `SettingsRepository` 中，例如 `SqlSettingsRepository`。

`Settings.resolve()` 给出当前生效的设置：在你的静态配置（嵌套的 dict）之上叠加存储的值，每个值都经过类型转换和检查。来自环境变量的字符串会按其类型读取（"60" 读作 60，"false" 读作 False）；不合适的值会抛出 `InvalidSetting`（一个 `ValueError`，其 `key` 指明对应的设置），而不是被跳过，因此拼写错误绝不会在不知不觉中削弱防火墙。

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

请根据当前生效的设置构建阶段，这样运行时所做的修改会从下一个请求起生效，如下所示。

### 修改设置 {#changing-a-setting}

`UpdateSettings` 用于修改设置。它只接受 schema 中定义的键，每个值都会进行类型转换，并且在写入任何内容之前，结果会先叠加到静态配置上进行解析，因此会导致下一个请求出错的值会在这里被拒绝：

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` 会在写入任何内容之前被调用，传入即将生效的设置和被修改的键；抛出 `ValueError` 即可拒绝这些修改（例如，你没有某个验证码驱动所需的密钥）。
- 为它提供一个事件分发器（`events=`），它会在每次修改后分发 `SettingsUpdated`。
- 使用 `schema.with_settings(...)` 添加你自己的设置；请参阅[扩展开发](extending.md#your-own-settings)。

### 无需重启即可应用修改 {#applying-changes-without-a-restart}

中间件可以接受一个函数来代替 `Guard`，并在每次请求时调用它一次（ASGI 中间件会在工作线程中调用）。在该函数中根据当前生效的设置构建 Guard 并保留它，在设置变更时将其丢弃。`SettingsUpdated` 只会在做出修改的进程中分发，因此需要用时间限制让其他工作进程跟上：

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

请将各个存储（数据库连接、计数器存储）放在 `build_guard()` 之外并共享它们：只有阶段及其限制需要重新构建。

### 凭据 {#credentials}

边缘服务商的凭据（`edge.providers.cloudflare.api_token` 等）也可以存储，这样无需重新部署即可设置边缘防火墙。它们以密封（加密）形式存储，绝不以明文保存：你需要为 `UpdateSettings` 提供一个 `SecretBox`（`secrets=`），即一个基于你自己的认证加密实现、提供 `seal(secret) -> str` 和 `open(sealed) -> str` 的对象，否则它会拒绝这些凭据。标准库没有提供认证加密，因此 Shieldon 不附带 `SecretBox`：请在你的应用中基于你信任的库自行编写一个，例如 [cryptography](https://cryptography.io/) 的 `Fernet` 或 `AESGCM`，并将密钥保存在数据库之外。`settings.secret(key, box)` 会重新打开一个凭据并返回一个 `Secret`，其 `repr()` 永远不会显示该值；无法打开的已存储凭据（密钥已更换，或内容遭到篡改）会抛出 `UnreadableSecret`，其中会指明对应的设置，但绝不会包含该值。

## 访客看到的页面 {#the-pages-visitors-see}

`Guard` 使用 `DefaultPages` 绘制拦截页面（403 或 503）和质询页面（403，答错后为 422）：这些是不依赖任何外部资源的纯英文页面。有两个参数可以改变它们：

- `pages`：一个提供 `blocked(verdict)` 和 `challenge(form, styles, options)` 方法的对象，每个方法都返回一个完整的 HTML 文档，用于以你网站的风格和语言绘制页面。`styles` 是验证码的样式表（滑块拼图有样式表），用于放在 `<head>` 中的 `<style>` 里，配合 `options.nonce` 使用。`DefaultPages(show_reason=True)` 会在拦截页面中加入原因代码，例如 `minutely_limit`。
- `form_options`：一个接收访客以及其上次答案是否错误的函数，返回验证码的 `FormOptions`：语言（`FormOptions("zh-TW")`）、按驱动划分的文本（`"image.label"`、`"pow.working"`、`"noscript"` 等），以及你的 Content-Security-Policy nonce，各驱动会把它加到自己的 `<script>` 和 `<style>` 上。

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

## 另请参阅 {#see-also}

- [安装](installation.md)。
- [封禁、放行与清理](actions.md)：修改规则和设置的操作。
- [扩展开发](extending.md#your-own-settings)：自定义设置。
