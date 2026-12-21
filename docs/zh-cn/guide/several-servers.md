# 在多台服务器上运行

[全部文档](README.md)

只要共享下文所述的状态，Shieldon 在单台服务器上与在负载均衡器后的多台应用服务器、虚拟机或容器上的运行方式完全一致；在每台服务器上，无论你运行多少个 Worker 进程和线程也是如此。本页列出各项状态的存储位置、必须共享的内容、未共享时会出现的问题，以及如何在多台服务器间运行定时任务和配置可信代理。

## 简要说明 {#in-short}

在负载均衡器后方，每台服务器（以及同一台服务器上的每个 Worker 进程）都必须共享同一个用于规则、日志和设置的数据库、同一个计数器存储，以及相同的验证码密钥。否则它们会各自独立计数，客户端只要将请求分散到它们之间，就能绕过限制。定时任务（清理、边缘同步）只需在一台服务器上运行。

## 各项状态的存储位置 {#what-state-lives-where}

| 状态 | 存储位置 | 共享方式 |
|---|---|---|
| 规则（封禁、白名单、临时封禁及其升级尝试次数） | 数据库，`shieldon_rules`（`SqlRuleRepository`） | 数据库 |
| 日志（如果你写入了日志） | 数据库，`shieldon_logs`（`SqlLogRepository`） | 数据库 |
| 运行时设置、检查管道顺序及开关 | 数据库，`shieldon_settings`（`SqlSettingsRepository`） | 数据库；每个进程在构建其阶段时读取 |
| 边缘同步状态（上次运行、已持有的条目） | 数据库，`shieldon_edge_syncs`、`shieldon_edge_entries` | 数据库 |
| 过滤器计数器（频率、Cookie、Referer、多会话）、封禁前的探测计数、会话上限池、已使用的验证码令牌、滑块的失败次数限制、可信爬虫的查询配额及记住的结果、告警限流 | 计数器存储（`SqlCounterStore` 或 `CacheCounterStore`） | 计数器存储 |
| rDNS 规则的 DNS 解析结果 | 你传给 `CachedResolver` 的缓存 | 无需共享：单机缓存最多只是重新查询一次 |
| Session ID（多会话和会话上限过滤器依此计数） | 访客的 Session Cookie，由你的 `session_id` 函数读取 | 框架的 Session 签名密钥，每台服务器相同 |
| 验证码令牌 | 访客的表单，使用驱动的 `secret` 签名 | 每台服务器使用相同的密钥 |
| 滑块背景图的缩放副本 | `cache_directory`，位于每台服务器自己的磁盘上 | 无需共享：每台服务器各自解码一次图片 |
| 蜜罐陷阱文件 | 你传给 `TrapFile` 的文件，随应用代码一起提交 | 代码部署：每台服务器获得相同的文件 |
| 边缘网段（如有刷新） | 你传给 `EdgeRanges.load()` 的目录 | 在每台服务器上刷新，或将该目录放在共享存储上 |

图形验证码、工作量证明和滑块验证码都不在 Session 中保存任何内容：它们的令牌针对访客的 IP 签名，并在计数器存储中标记为已使用，因此只有当每台服务器拥有相同的 `secret` 和相同的计数器存储时，一台服务器签发的令牌才会被另一台服务器接受。reCAPTCHA 和 Turnstile 则交由服务商校验。

每次显示质询页面时，生成验证码都会消耗 CPU：图形验证码和滑块验证码用纯 Python 绘制 PNG，每张只需几毫秒；工作量证明在服务器端没有任何开销，计算开销在浏览器端。

## 必须共享的项目 {#what-must-be-shared}

- **同一个数据库**：供所有服务器使用。每次部署运行一次 `SqlSchema(db).create()`。
- **同一个计数器存储**：基于同一数据库的 `SqlCounterStore`（原子操作），或基于所有服务器都能访问的缓存（如 Redis）的 `CacheCounterStore`（先读后写，因此并发竞争的请求可能丢失计数）。进程内存储（`InMemoryCounterStore`）只在单个 Worker 进程中计数：有四个 Worker 时，客户端可获得四倍的限额。
- **相同的验证码密钥**：所有服务器一致，Session 过滤器还需要相同的 Session 签名密钥。Session 过滤器根据访客 Cookie 中的 Session ID 计数，从不依赖 Session 中保存的内容，因此它们需要的是共享的计数器存储和同一个签名密钥，而不是共享的 Session 后端或粘性会话（Sticky Sessions）。

## 未共享时会发生什么 {#what-breaks-when-it-is-not}

- **每个进程或每台服务器各有一个计数器存储。** 它们各自独立计数。攻击者只要将请求分散到 N 个 Worker 上，就能在触发过滤器前发送 N 倍于限制的请求；在一个 Worker 上用过的验证码令牌在另一个上还能再次通过；而且每个都会单独消耗自己的可信爬虫查询配额。
- **设置只在启动时读取一次。** 通过 `UpdateSettings` 保存的变更会立即到达做出该变更的进程（通过 `SettingsUpdated`），其他进程则要等到下一次构建其阶段时才会生效；请参阅[无需重启即可应用变更](configuration.md#applying-changes-without-a-restart)。
- **同时运行两个边缘同步。** 同步最终仍会收敛，但部分提供商会拒绝并发修改（Cloudflare 同一时间只允许一个批量操作；AWS WAF 和 Azure 会校验锁令牌）。请只在一台服务器上运行，或自行加锁。
- **每台服务器使用不同的验证码密钥。** 在一台服务器上签名的令牌会被另一台服务器拒绝，访客会看到“the check failed”。

## 定时调度 {#scheduling}

通过 cron、systemd 定时器或任务队列的调度器，在一台服务器上运行定时任务：

| 任务 | 频率 |
|---|---|
| `PruneExpired(...)(log_days=30)` 和 `counters.prune()` | 每天。请参阅[清理](actions.md#the-clean-up)。 |
| 边缘同步（`EdgeSync.run()` 或 `SyncEdge`） | 每隔几分钟。请参阅[边缘防火墙](edge-firewalls.md#setting-it-up)。 |
| `alerts.flush()`（配合限流） | 每个限流时间窗口至少一次。请参阅[告警](alerts.md#how-alerts-are-sent)。 |
| 刷新边缘网段（`EdgeRanges.write()`） | 每周，在每台服务器上运行，或写入共享存储。 |

## 负载均衡器与边缘节点后的可信代理 {#trusted-proxies-behind-a-load-balancer-and-an-edge}

客户端的地址必须在每一跳中得以保留：

- **仅使用负载均衡器。** 将其地址或子网列入 `VisitorFactory(trusted_proxies=[...])`。
- **在负载均衡器前方还有边缘节点（Cloudflare、CloudFront、Google、Azure Front Door）。** 使用 `VisitorFactory.for_edge(edge, proxies=[...])`，并将负载均衡器的子网列入 `proxies`：Shieldon 随后会同时信任边缘的网段和你的负载均衡器，并从右向左越过这两层读取 `X-Forwarded-For`。请参阅[边缘防火墙](edge-firewalls.md#the-real-client-ip-behind-an-edge)。
- 同样需要为应用的其余部分配置框架的代理处理，并确保服务器只能通过负载均衡器访问，否则客户端可以直接连接并在请求头中填写任意地址。
- 将服务器、负载均衡器以及 NAT 网关的地址列入 IP 白名单和边缘同步的 `never_block`，以免它们被封禁或推送到边缘。

## 另请参阅 {#see-also}

- [安装](installation.md)。
- [存储](storage.md)。
