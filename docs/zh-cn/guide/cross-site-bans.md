# 封禁发往其他站点的请求

[全部文档](README.md)

[蜜罐](honeypot.md)和[扫描器探测](scanner-probes.md)会封禁请求了网站正常访客绝不会访问的 URL 的客户端。本页说明为什么浏览器为其他站点发起的请求默认会被拒绝但不予封禁、开启连同此类请求一并封禁的开关能拦截什么，以及它带来的代价。

## 风险 {#the-risk}

这两类 URL 都是公开的，因此任何人都可以在网页中嵌入它们：论坛页面上的一句 `<img src="https://your-site/.env">` 就会让每位读者的浏览器从各自的地址向该 URL 发起请求。如果封禁此类请求，任何网页都可以导致你的正常访客被封禁。

## 浏览器发送的请求头 {#what-browsers-send}

浏览器会通过 `Sec-Fetch-Site` 请求头标明请求来源：

| 值 | 请求来源 |
|---|---|
| `same-origin` | 来自你自己的页面。 |
| `none` | 用户在地址栏输入的地址，或书签。 |
| `same-site` | 来自同一站点的其他源（兄弟子域名）。 |
| `cross-site` | 来自任何其他站点。 |

默认情况下，为其他站点或其他源发起的请求（`cross-site` 或 `same-site`）会被拒绝，但不会封禁任何人。这两个阶段各自都有一个开关用于一并封禁此类请求，两者默认均为关闭：

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

运行时设置 `honeypot.ban_cross_site` 和 `probes.ban_cross_site` 保存的是同样的开关；请参阅[配置](configuration.md#run-time-settings)。

## 开关行为 {#the-switch}

- **关闭**（默认）：任何人都无法通过嵌入该 URL 让你的访客遭到封禁。不过该请求头是由客户端自行声明的，因此每次请求都附带 `Sec-Fetch-Site: cross-site` 的扫描器虽然每次都会被拒绝，但永远不会被封禁。
- **开启**：上述扫描器会被封禁；但同时，只要诱导浏览器请求该 URL 的页面（通过图片、链接 ping、预取或被点击的链接）在任何站点上依然存在，访问过该页面的正常访客也会遭到封禁。

该开关只能捕获伪造 `cross-site` 的简单扫描器。如果扫描器发送与地址栏直接输入相同的请求头（`Sec-Fetch-Site: none` 搭配 `Sec-Fetch-Dest: document`），无论开关如何设置，每次请求都会被拒绝，但永远不会被封禁：因为手动粘贴 URL 访问的人发送的也是完全相同的请求头。

## 为什么会有两个开关 {#why-there-are-two-switches}

两个开关分开设置是因为两者的风险代价不同。探测路径人尽皆知，任何网页都能随意嵌入；而蜜罐陷阱隐藏在你的脚本中，其他网页必须先读取你的打包代码才能找到陷阱路径，因此开启蜜罐开关的代价更低。除非这类扫描器对你造成的困扰大于上述风险，否则请保持探测开关处于关闭状态。

过旧而不发送 `Sec-Fetch-*` 请求头的浏览器（2023 年之前的 Safari）无论开关状态如何，都会像扫描器一样被封禁。

## 另请参阅 {#see-also}

- [蜜罐](honeypot.md#hits-that-do-not-ban)：蜜罐拒绝请求但不予封禁的其他情况。
- [扫描器探测](scanner-probes.md#hits-that-do-not-ban)。
