# 蜜罐

[全部文档](README.md)

漏洞扫描器会从网站脚本中提取 API 接口并逐一试探。蜜罐正是为它们准备的诱饵：在构建生成的 JavaScript 中埋入看似支付、订单或账号操作接口的诱饵 URL，正常用户绝不会访问这些地址。本页介绍诱饵被请求时的处理方式、哪些请求只会被拒绝而不会触发封禁、如何部署陷阱，以及如何让陷阱持续有效。

![蜜罐工作原理：TrapGenerator 将诱饵路径写入 shieldon-honeypot.json；你的前端构建流程将其写入构建后的 JavaScript；请求诱饵的扫描器到达中间件后会被拒绝并封禁，而默认情况下浏览器发起的跨站请求会被拒绝，但不会被封禁。](../../images/honeypot.svg)

## 诱饵触发后的处理 {#what-a-trap-does}

任何对诱饵的请求（无论使用何种 HTTP 方法）都会被拒绝，且请求源地址会被封禁 `ban_seconds` 秒（默认为一天；设为 `None` 表示永久封禁，同时会推送至[边缘防火墙](edge-firewalls.md)；带过期时间的封禁则保留在应用内）。该请求会以 `honeypot` 为原因记录，并以 `honeypot_ban` 触发[告警通知](alerts.md)。该阶段只负责请求封禁：需要为 `Firewall` 提供一个 `RequestedBans` 来存储封禁。

## 不触发封禁的命中 {#hits-that-do-not-ban}

部分命中只会拒绝请求而不会封禁地址，以防有人利用蜜罐陷害你的正常访客：

- 非本站脚本发起的浏览器请求：只有同时满足 `Sec-Fetch-Site` 为 `same-origin`（或 `none`）、`Sec-Fetch-Dest` 为 `empty`、`Sec-Fetch-Mode` 为 `cors`（或 `same-origin`）且不包含 `Sec-Purpose` 的请求才会被封禁。其他站点上指向诱饵的 `<img>`、指向诱饵的链接，以及用户发布的 HTML 中的 `<a ping>` 或 `<link rel=prefetch>` 都不会导致任何人被封禁。完全不发送这些请求头的请求（扫描器、脚本、命令行客户端）会被封禁，除非它带有 `Sec-Purpose`（预取或预渲染）。

  这些请求头由客户端自行声明：如果扫描器在每次请求中都带上 `Sec-Fetch-Site: cross-site`，便可以避开封禁。它对诱饵的每次请求依然会被拒绝，但其地址不会在站点其余部分被封禁。如果仍要封禁这类请求，请传入 `ban_cross_site=True`：这样一来，只要请求声明了 `Sec-Fetch-Site: cross-site` 或 `same-site`，无论其他请求头如何都会被封禁。代价正是默认设置所防范的攻击：你的访客打开的任意网页都可以在 `<img>` 中放入一个诱饵，让他们遭到封禁。诱饵隐藏在你的脚本中，因此攻击页面必须先读取你的前端资源包才能找到它；请参阅[封禁跨站发起的请求](cross-site-bans.md)。
- 内网地址（回环地址、私有网段、CGNAT）。在 `VisitorFactory` 不信任的代理之后，所有客户端看起来都像是代理本身；若封禁它，就等于封禁所有人。请先配置好可信代理；详见[安装](installation.md#behind-a-cdn-or-a-load-balancer)。

## 配置步骤 {#setting-it-up}

1. 生成一次诱饵文件，并随应用一同提交：

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   这会写入类似 `/api/v2/payments/paypal/capture/8f3a1c` 或 `/billing/invoices/2210984/pdf` 的路径，每个路径都附带一个名称（`paymentsPaypalCapture`）。`allowed` 决定某个路径能否使用：拒绝你的应用已在使用的路径，生成器就会另外生成一个。

2. 把这些路径放进构建后的 JavaScript 中，放在扫描器会去查找、但任何页面都不会调用的位置。诱饵文件是纯 JSON；在构建过程中读取它，并写出一个供前端资源包导入的模块，例如一份接口映射表：

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   在页面会加载的某个脚本中导入它（并引用它，以免打包工具将其移除），让它以字符串的形式出现，任何读取该脚本的扫描器都会把它们当作接口。这段代码永远不会被调用：它不会发起任何请求。

3. 将 `HoneypotRule` 放入检查管道，位于 IP 规则和已存储规则之后，并为 `Firewall` 提供一个 `RequestedBans`：

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. 连同诱饵文件一起部署。中间件会看到每一个请求，因此无论你的路由如何，对诱饵的请求都会到达该阶段；无需添加任何路由。在[多台服务器](several-servers.md)上运行时，诱饵文件应像代码一样随每次部署一起发布。

## 管理诱饵 {#managing-the-traps}

每个进程保留一个 `TrapFile` 即可：它只读取一次文件，只要文件不变就一直沿用读取结果，因此每次请求只需一次 `stat()`。`traps.problem()` 会说明文件为何无法使用（缺失、无法读取、不是有效的诱饵集合）；`traps.load()` 从不抛出异常，没有诱饵时该阶段会放行所有人。

如需轮换诱饵，请写入新文件，重新构建前端，并将两者一同部署。该阶段会在下一次请求时读取新文件。请求与诱饵的匹配不区分字母大小写和请求方法，并会忽略查询字符串和末尾的 `/`。

## 在检查顺序中的位置 {#where-it-sits-in-the-order}

请将 `HoneypotRule` 放在 IP 规则、已存储规则和可信爬虫之后（否则[顺序检查](rule-components.md#the-order-check)会发出警告）：这样允许的地址以及可信爬虫（它们会渲染脚本，并可能跟随其中发现的 URL）都会跳过它。

如果某个客户端声称自己是爬虫（使用你传入的 `crawlers` 之一的 User-Agent），但可信爬虫阶段未能完成验证（查询预算已耗尽或 DNS 故障），它最多只会被封禁 10 分钟；如果前面没有该阶段，就没有任何机制校验这一声明，因此请将 `crawlers` 留空，让它像其他客户端一样被封禁。已处于临时封禁中的访客访问诱饵时，会像访问其他页面一样收到质询页面：因为该封禁判断位于临时封禁之后。在用你自己的监控工具和安全扫描器扫描站点之前，请先将它们加入允许列表。

## 延伸阅读 {#see-also}

- [扫描器探测](scanner-probes.md)：另一个针对访客绝不会请求的 URL 执行封禁的阶段。
- [封禁跨站发起的请求](cross-site-bans.md)。
