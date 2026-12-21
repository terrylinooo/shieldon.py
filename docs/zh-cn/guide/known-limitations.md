# 已知限制

[全部文档](README.md)

Shieldon for Python 不做的事情，以及在你依赖它之前需要了解的设计权衡。

- **封禁按地址粒度，计数按网段粒度。** 临时封禁与封禁升级针对单个 IP 地址生效，而过滤器则按 `/64` 网段（`ipv6_prefix`）对 IPv6 客户端计数。在同一 `/64` 内轮换地址的客户端由于共享计数，会立即再次触发过滤器，但每个新地址都会得到各自的封禁。如果把封禁也绑定到整个网段，就会同时封禁共用该网段的所有人；而对 `/64` 网段执行永久封禁过于粗暴，不适合作为默认行为。
- **防火墙采用故障关闭（fail-closed）策略。** 如果数据库不可用，经过中间件的请求会直接失败，而不会在未经检查的情况下放行（请参阅[安装](installation.md#create-the-tables)）。
- **核心是同步的。** 存储和 DNS 查询都会阻塞。ASGI 中间件在工作线程中运行防火墙（`asyncio.to_thread`），因此事件循环永远不必等待，但每个请求在接受检查期间都会占用默认执行器中的一个线程。
- **DNS 查询会阻塞 Worker。** 可信爬虫规则和 rDNS 规则在解析器返回结果之前会一直阻塞线程。可信爬虫会对查询次数加以配额控制；请将解析器的超时时间保持在较短水平（例如在 `/etc/resolv.conf` 中设置 `options timeout:1 attempts:1`，或使用本地缓存解析器），并为 `RdnsRule` 提供一个 `CachedResolver`。
- **MySQL 的 upsert 使用了 `VALUES(column)` 语法**，该语法自 MySQL 8.0.20 起已被弃用，但目前仍受支持，因此 MariaDB 与 MySQL 5.7 依然可用。
- **没有管理面板、REST API 或 MCP 服务器。** 这些属于 PHP 包的 Laravel 集成。Python 移植版提供了它们所依赖的操作、查询和检查（`BanIp`、`UpdateSettings`、`ArrangePipeline`、`OrderJudge`、`PipelineTrial`、`Dashboard`），供你构建自己的管理页面。
- **质询表单没有速率限制。** 中间件无法像 PHP 包的路由那样在 `/shieldon/challenge` 前面加上限流；请在你的代理中配置（请参阅[验证码驱动](captcha.md#the-challenge-form)）。
- **组件**无法读取查询字符串（query string）或请求体（`Visitor` 不包含这两者）。
- **Shieldon 绝不会修改服务器自身的防火墙。** 你的 Web 应用不应以 root 身份运行，因此在设计上不会触碰 nftables 和 iptables。如需在 Python 运行之前就丢弃被封禁的客户端，请使用[边缘防火墙](edge-firewalls.md)，或者在访客直接访问的单台服务器上使用 [fail2ban](fail2ban.md)。

## 另请参阅 {#see-also}

- [PORTING.md](../../../PORTING.md)：与 PHP 包之间的每一处刻意差异。
- [CHANGELOG.md](../../../CHANGELOG.md)。
