# 工作原理

[全部文档](README.md)

本页说明 Shieldon 如何处理请求：包括其使用的术语、防御层级、每个请求都会经过的检查管道、可能得出的裁决、做出裁决的规则与过滤器，以及随之而来的封禁。各部分的完整细节请参阅本页链接的相关页面。

## 术语 {#terms}

| 术语 | 含义 |
|---|---|
| Stage（阶段） | 检查管道中的一个步骤：一条规则或一个过滤器。 |
| Rule（规则） | 根据请求本身的特征（地址、User-Agent、请求头、路径）做出判断的阶段。 |
| Filter（过滤器） | 根据客户端一段时间内的行为（其计数）做出判断的阶段。 |
| Component（组件） | 由数据（条件与动作）而非代码构建的阶段；请参阅[规则组件](rule-components.md)。 |
| Verdict（裁决） | 阶段做出的决定：allow（允许）、deny（拒绝）、challenge（质询）或 queue（排队）。 |
| Blocked（已拦截） | 获得 allow 以外任何裁决的请求。 |
| Trusted crawler（可信爬虫） | 经过 DNS 验证的搜索引擎爬虫（Google、Bing 等）。 |
| Temporary ban（临时封禁） | 当某个阶段（通常是过滤器）对访客发起质询时开始的封禁；一段时间后结束，或在访客完成验证码后解除。 |
| Permanent ban（永久封禁） | 不会自行结束、且验证码无法解除的封禁：升级封禁、未设置过期时间的手动封禁，或未设置过期时间的阶段请求封禁。这些封禁（以及带过期时间的手动封禁）可以推送至[边缘防火墙](edge-firewalls.md)。 |
| Manual ban（手动封禁） | 由你的代码通过 `BanIp` 创建的封禁，可设置或不设置过期时间。验证码无法解除此类封禁。 |
| Stage-requested ban（阶段请求封禁） | 某个阶段在拒绝请求时要求执行的封禁，例如蜜罐触发的封禁：默认持续一天，也可不设过期时间。 |

## 防御层级 {#layers}

![Shieldon 的防御层级：请求首先经过边缘封禁列表（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF），已封禁的客户端在此被丢弃；随后经过可选的运行 fail2ban 的服务器层；再进入 Python 应用的 ASGI 或 WSGI 中间件与检查管道，返回 allow、deny 403、challenge 验证码或 queue 503；会过期的封禁保留在应用内，而永久封禁（通过升级触发，默认关闭）和手动封禁会被推送至边缘，并可写入日志供 fail2ban 读取。](../../images/layers.svg)

Shieldon 采用多层防御。从外到内，一个请求依次经过：

- **边缘层（Edge）**。位于服务器前端的 Cloudflare、AWS WAF、Google Cloud Armor 或 Azure WAF。永久封禁可以推送到这里，使被封禁的客户端在消耗任何服务器资源之前就被丢弃。在边缘网络之后，Shieldon 会从边缘服务商的请求头中读取客户端的真实地址。请参阅[边缘防火墙](edge-firewalls.md)。
- **服务器层（Server，可选）**。位于边缘层与应用之间的 fail2ban。Shieldon 本身绝不会修改服务器自身的防火墙，但你可以自行编写几行代码，将每个永久封禁写入 fail2ban 读取的日志，让服务器防火墙在 Python 运行之前就丢弃该客户端。这适用于访客直接访问的单台服务器；在边缘网络之后，服务器只能看到边缘节点的地址。请参阅 [fail2ban](fail2ban.md)。
- **应用层（Application）**。中间件运行在你的代码之前。其中的规则根据请求的特征做出判断，过滤器根据客户端的行为做出判断；可疑的客户端会收到验证码并被临时封禁，而持续恶意访问的客户端可能被永久封禁。

## 检查管道 {#the-inspection-pipeline}

![请求在检查管道中的流转过程：各阶段按顺序执行，先是 IP 规则与已存储的规则，然后是可信爬虫、蜜罐、扫描器探测和其他规则，最后是各个过滤器；首个返回裁决的阶段决定结果；allow 让请求进入应用，deny 返回 403，challenge 显示验证码并开始临时封禁，queue 返回 503；没有任何阶段做出裁决的请求会被放行。](../../images/pipeline.svg)

每个请求都会被转换为一个 `Visitor`（IP、User-Agent、请求头、会话、请求方法、路径），由 `VisitorFactory` 根据 WSGI environ 或 ASGI scope 构建。`Firewall` 让它依次经过 `InspectionPipeline`：即你列出的各个阶段，按顺序执行。首个返回裁决的阶段决定结果；通过所有阶段的访客会被放行。

Shieldon 内置阶段的合理顺序（`BuiltinStages.CLASSES`），也就是 PHP 包的默认顺序：

| 阶段 | PHP 包默认是否开启 | 判断依据 |
|---|---|---|
| `IpRule` | 是 | IP 允许列表与拒绝列表。 |
| `RuleListRule` | 是 | 数据库中存储的允许记录与封禁记录。 |
| `TrustedBotRule` | 是 | 可信爬虫：经过 DNS 验证的搜索引擎。 |
| `HoneypotRule` | 是（在陷阱文件生成之前不执行任何操作） | 对[诱饵 URL](honeypot.md) 的请求。 |
| `ProbeRule` | 是 | [漏洞扫描器](scanner-probes.md)试探的路径。 |
| `UserAgentRule` | 是 | User-Agent。 |
| `HeaderRule` | 是（其列表初始为空） | 请求头。 |
| `RdnsRule` | 否 | 客户端的反向 DNS 名称。 |
| `FrequencyFilter` | 是 | 客户端发送了多少请求。 |
| `CookieFilter` | 否 | 客户端是否运行了 [JavaScript Cookie](javascript-cookie.md) 脚本。 |
| `RefererFilter` | 否 | 不带 `Referer` 的请求。 |
| `MultiSessionFilter` | 否 | 每个客户端的会话数。 |
| `SessionLimitFilter` | 否 | 同时在线的访客数。 |

在 Python 中，管道只包含你列出的阶段。请将规则放在过滤器之前：已允许的 IP 或可信爬虫在其对应规则命中后，会跳过之后的所有阶段。`OrderJudge` 会检查顺序并指出发现的错误；请参阅[规则组件](rule-components.md#the-order-check)。没有任何阶段做出裁决的请求会得到 `Verdict.undecided_allow()`，即允许：请用 `verdict.is_allowed()` 判断裁决，绝不要将它与 `Verdict.allow()` 进行比较。

## 裁决 {#verdicts}

| 裁决 | 访客从中间件得到的响应 |
|---|---|
| allow | 你的应用程序。 |
| deny | 403 页面。 |
| challenge | 带有[验证码](captcha.md)的 403 页面。完成验证即可解除该访客的临时封禁、将其计数重新开始，并跳转回其原本请求的页面。 |
| queue | 提示站点繁忙的 503 页面（达到在线人数上限）。 |

当拦截有结束时间时，403 页面同样会附带 `Retry-After`，这是刻意为之：临时封禁会结束，而这正是客户端本就会读取、用于表示“稍后再来”的响应头。对于刚刚触发过滤器的访客，其值为临时封禁的时长，而不是过滤器的统计时间窗口。

除非你传入 `DefaultPages(show_reason=True)`，否则内部原因代码（例如 `minutely_limit`）绝不会显示：这对技术支持很有用，但也会让爬虫知道它触碰了哪一项限制。请参阅[配置](configuration.md#the-pages-visitors-see)。

## 规则 {#rules}

**规则**根据请求本身的特征进行判断：

- `IpRule`：IPv4 与 IPv6 地址及 CIDR 网段。允许列表优先；`deny_all=True` 会拒绝所有未被允许的地址。
- `RuleListRule`：数据库中存储的允许与封禁记录（手动允许与封禁、临时封禁、各阶段请求的封禁）。传入一个 `Escalation` 即可将临时封禁升级为永久封禁（见下文）。
- `TrustedBotRule`：通过反向和正向 DNS 验证 Google、Bing、Yahoo、Yandex、Facebook、Twitter 以及你自行添加的爬虫。可信爬虫会被放行；冒用其 User-Agent 的冒充者会被拒绝。每个地址的验证结果都会被记住，新地址在单客户端与全局的查询预算内进行验证，因此大量伪造爬虫的洪水请求无法让所有工作进程都卡在 DNS 查询上。
- `HoneypotRule`：封禁请求诱饵 URL 的客户端；请参阅[蜜罐](honeypot.md)。
- `ProbeRule`：拒绝漏洞扫描器试探的路径，例如 `/.env` 或 `/wp-login.php`，并封禁持续试探的客户端；请参阅[扫描器探测](scanner-probes.md)。
- `UserAgentRule`：要拒绝的 User-Agent 片段，并可选择拒绝空的 User-Agent。
- `HeaderRule`：要拒绝的请求头值，以及每个浏览器都会发送、请求必须携带的请求头。
- `RdnsRule`：拒绝你所列域名下的主机名，并可选择拒绝没有主机名或主机名无法反向解析回来的客户端。它在每次请求时都会查询 DNS（如果传入 `CachedResolver`，则按地址缓存），且没有查询预算，因此只应在有其他机制加以限制的情况下使用，例如 CDN 或代理的速率限制。

[配置](configuration.md#the-stages)列出了每条规则的选项。

## 过滤器 {#filters}

**过滤器**统计每个客户端的行为，并对超出限制的客户端发起质询：

- `FrequencyFilter`：每秒、每分钟、每小时和每天的请求数（默认值 `None` 表示关闭该项限制）。
- `CookieFilter`：由 JavaScript 设置的 Cookie；请参阅 [JavaScript Cookie](javascript-cookie.md)。
- `RefererFilter`：不带 `Referer` 的请求。
- `MultiSessionFilter`：每个客户端的不同会话数。需要为中间件提供一个 `session_id` 函数；请参阅[中间件与框架](middleware.md#sessions)。
- `SessionLimitFilter`：同时在线的访客数。超出限制的访客不会收到质询，而是进入排队（返回 503）。访客按会话计数，因此丢弃会话 Cookie 的机器人每次请求都会占用一个新名额：请将频率过滤器放在它前面。

客户端指一个 IPv4 地址或一个 IPv6 网段（默认为 `/64`，由 `ipv6_prefix` 设置）。计数保存在计数器存储中，所有工作进程都必须共享它：`SqlCounterStore`，或基于你自己缓存的 `CacheCounterStore`。请参阅[存储](storage.md#counter-stores)。

## 封禁 {#bans}

- **临时封禁**。为 `Firewall` 提供一个 `TemporaryBans`，被某个阶段（通常是过滤器）质询的访客就会被封禁 `seconds`（一小时），并在每次请求时都看到验证码，直到完成验证或封禁结束。如果不提供，质询只会持续到触发它的统计时间窗口结束为止。
- **升级封禁**（除非为 `RuleListRule` 提供 `Escalation`，否则关闭）。持续快速发送请求的已封禁访客会被永久封禁：发送 `attempts`（10）个请求，且每个请求与上一个的间隔不超过 `within`（5）秒；停顿超过 `reset_after`（1,800）秒则重新计数。已封禁访客的每个请求都会产生一次数据库写入。请谨慎使用：永久封禁永不过期，而正常用户也会触发它（有人反复刷新质询页面、每个视图会发出多个请求的单页应用、许多用户共用同一个 IP、会多次抓取同一链接的社交媒体爬虫）。提交验证码答案的请求不计入：中间件接收质询表单时不会对其进行检查。
- **手动封禁**通过 `BanIp` 创建，通过 `UnbanIp` 解除；请参阅[封禁、允许与清理](actions.md)。验证码无法解除此类封禁。
- **阶段请求的封禁**。[蜜罐](honeypot.md)和[扫描器探测](scanner-probes.md)会通过你提供给 `Firewall` 的 `RequestedBans` 自行封禁客户端，默认封禁一天；[你自己的阶段](extending.md#asking-for-a-ban)也可以这样做。

```python
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
        # ...
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

封禁由 `RuleListRule` 读取。如果管道中没有它，临时封禁虽然仍会被存储，却不会产生任何作用，因此这种情况下也不要使用 `TemporaryBans`。永久封禁可以推送至[边缘防火墙](edge-firewalls.md)和 [fail2ban](fail2ban.md)。

## 另请参阅 {#see-also}

- [规则组件](rule-components.md)：为阶段排序、开关阶段，以及基于数据构建自己的阶段。
- [配置](configuration.md)：规则、过滤器和封禁的全部选项。
- [已知限制](known-limitations.md)。
