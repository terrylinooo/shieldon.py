# 边缘防火墙

[全部文档](README.md)

Shieldon 负责判定哪些客户端应当封禁；边缘防火墙（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF）则可以在这些客户端到达服务器之前就将其拦截。本页介绍哪些封禁会被推送、哪些绝不推送，如何配置同步，各提供商的配置方式与限额，以及如何在边缘节点之后读取客户端的真实地址。

- [推送内容](#what-is-pushed)
- [永不推送的内容](#what-is-never-pushed)
- [同步工作原理](#how-the-sync-works)
- [配置方式](#setting-it-up)
- [提供商](#providers)
- [边缘节点后的真实客户端 IP](#the-real-client-ip-behind-an-edge)

## 推送内容 {#what-is-pushed}

- **永久封禁与手动封禁**：所有手动封禁（无论是否带有过期时间）、从临时封禁升级而来的永久封禁，以及由某个阶段请求的永久封禁（[蜜罐](honeypot.md)和[扫描器探测](scanner-probes.md)在 `ban_seconds=None` 时的封禁）。由某个阶段请求的带有过期时间的封禁不会被推送：否则会导致边缘列表频繁变动，还可能把手动封禁挤出数量上限。
- **临时封禁保留在应用层处理。** 防火墙会对这类访客发起质询，完成验证码即可解除封禁；而在边缘被直接丢弃的客户端永远无法做到这一点。
- **优先推送手动封禁，其次是最新的封禁，直至达到上限**（`max_entries`，默认 1,000），从而确保自动封禁绝不会挤掉手动封禁。超出上限的较早封禁仍由应用防火墙处理，它依然会拒绝这些客户端。请将该上限保持在提供商的限额之内（参见各[提供商](#providers)）。

`DesiredBlocklist.pushes(rule)` 就是判断依据：它会告诉你某条已存储的规则是否会被同步推送。

## 永不推送的内容 {#what-is-never-pushed}

如果某个条目与以下任意地址存在重叠，则绝不会被推送：

- 特殊用途网段：私有地址、回环地址、链路本地地址、CGNAT、文档专用地址、基准测试地址、组播地址及保留地址空间；
- `never_block`：你列出的地址和网段，例如服务器自身的地址、负载均衡器以及办公室的地址；
- `allowed`：你的 `IpRule` 所使用的 IP 白名单；
- 经 `TrustedBotRule` 验证的爬虫（当你把它的 `is_verified` 作为 `is_trusted_bot` 传入时）。

## 同步工作原理 {#how-the-sync-works}

每次运行都会读取提供商的列表，与应有的封禁进行比对并应用差异（先执行移除），因此已解除和已过期的封禁会从列表中移除，而某次失败的运行、提供商的故障或人工修改也会在下一次运行时被修正。Shieldon 会移除一切不是由它写入的条目，因此**请为 Shieldon 分配一个专用的列表**，并由一条 WAF 规则进行拦截。无需任何云厂商 SDK：与所有提供商的通信都通过标准库的 HTTP 客户端完成，AWS 请求使用 Signature Version 4 签名，Google 服务账号密钥则由内置的 RSA 签名器处理。此过程没有任何操作运行在请求路径上，因此边缘的故障绝不会拖慢你的网站。

## 配置方式 {#setting-it-up}

在一台服务器上通过 cron 运行同步（例如每五分钟一次），并使用与应用相同的规则存储：

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()` 会为每组完整的配置构建一个提供商，配置为空或缺失的则略过。已设置但格式有误的提供商会被略过并报告（以一个指明出错配置键的 `InvalidEdgeSetting`，交给它的 `report` 可调用对象或 `shieldon.edge` 日志记录器），其他提供商仍会正常同步。各提供商的配置键列在[提供商](#providers)一节中。
- `run()` 绝不会因某个提供商而抛出异常：每个结果都会说明发生了哪些变更（`added`、`removed`、`held`、`excluded`、`over_cap`），失败时还会说明原因（`error`），其中的凭据已脱敏；`summary()` 输出一行摘要。
- 每个列表同一时间只运行一个同步：如果两台服务器可能同时运行，请自行持有一把锁。
- 若要让封禁比下一次运行更早到达边缘，可在封禁之后也运行一次同步，放在线程或任务队列中执行，绝不要在请求中执行。

### 保存每次运行的记录 {#keeping-each-run}

`SyncEdge` 运行同一个 `EdgeSync`，并把每次运行记录保存到 `EdgeStateRepository`（`SqlEdgeStateRepository`）中，供你自己的健康检查或管理页面使用；它会派发 `EdgeSynced`：

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

试运行（dry run）不会做任何更改，也不会记录任何内容。运行时设置 `edge.drivers`、`edge.max_entries`、`edge.never_block`、`edge.dry_run`、`edge.skip_trusted_bots` 和 `edge.providers.<provider>.<field>`（即下文中的字段，凭据会加密保存；参见[配置](configuration.md#credentials)）保存的是相同的选项，供你在允许管理员修改时使用。

## 提供商 {#providers}

提供商名称分别为 `cloudflare`、`aws`、`google` 和 `azure`。以下各节分别列出最小权限的配置步骤、`EdgeProviders.from_settings()` 读取的配置项，以及控制 `max_entries` 时需要遵守的限额。

### Cloudflare {#cloudflare}

一个账号级别的 **IP list**，配合每个需要拦截客户端的域名（Zone）上的一条 **WAF custom rule** 使用。

1. 在账号下创建一个 IP 类型的自定义列表（Manage Account > Configurations > Lists），例如 `shieldon_bans`。请勿将其用于其他用途：同步会移除所有不是由它写入的条目。
2. 为该域名添加一条 WAF 自定义规则，表达式为 `ip.src in $shieldon_bans`，动作为 Block（参见 [using lists in expressions](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)）。
3. 为该账号创建一个仅具有 **Account Filter Lists Edit** 这一项权限的 API 令牌。
4. 配置 `cloudflare_api_token`、`cloudflare_account_id` 和 `cloudflare_list_id`（两个 ID 均为 32 位十六进制字符；列表 ID 可在控制台中该列表的 URL 里找到）。

限额说明（[custom lists](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)）：

- IP 列表支持 /8 到 /32 的 IPv4 地址和网段，以及 /12 到 /128 的 IPv6 地址和网段；更宽的网段会被拒绝。
- 所有自定义列表的总条目数上限：Free、Pro 和 Business 套餐为 10,000，Enterprise 套餐为 500,000；Free 套餐仅允许一个自定义列表。请将 `max_entries` 设为低于套餐上限减去其他列表已占用的条目数。
- 每 12 小时最多 1,000,000 次条目变更，以及最多 30,000 次修改条目的 API 请求。每个批次对应一次请求；使用默认批次大小 1,000 且每五分钟运行一次时，远不会触及这两项限制。

### AWS WAF {#aws-waf}

两个 **IP sets**，一个 `IPV4`、一个 `IPV6`（每个 IP set 只能存放一种地址版本），分别由 Web ACL 中一条 Block 规则里的 IP set 引用语句引用。一个提供商会同时管理这两个集合；如果只提供其中一个，另一版本的封禁会被视为不支持而跳过。

1. 在 Web ACL 所在的区域创建两个空的 IP set（对于 CloudFront，作用域为 `CLOUDFRONT`，位于 `us-east-1`），例如 `shieldon-v4`（IPv4）和 `shieldon-v6`（IPv6）。请勿将它们用于其他用途。
2. 在 Web ACL 中添加规则：针对每个集合使用“IP set”匹配，动作为 Block（或用一条包含 OR 语句的规则同时匹配两个集合）。
3. 为同步创建一个 IAM 身份，仅授予以下策略（两个 ARN 可在各自 IP set 的页面找到）：

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   当 `aws_scope` 为 `CLOUDFRONT` 时，集合为全局资源，其 ARN 格式为 `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`。
4. 配置 `aws_access_key_id`、`aws_secret_access_key`、`aws_region`、`aws_ipv4_set_name` 与 `aws_ipv4_set_id`、`aws_ipv6_set_name` 与 `aws_ipv6_set_id`，以及 `aws_scope`（默认为 `REGIONAL`，或设为 `CLOUDFRONT`）。如果使用临时凭据，还需配置 `aws_session_token`；临时凭据会过期，因此运行同步的程序必须负责刷新它们。

支持商业区及 GovCloud（`us-gov-*`）区域；中国区（`cn-*`）和隔离区（`*-iso*-*`）会被视为 `aws_region` 配置错误而拒绝。地址以 CIDR 表示法发送（`192.0.2.44/32`）。

限额说明（[AWS WAF quotas](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)）：每个 IP set 最多容纳 10,000 个 CIDR 格式的地址（固定值；提供商会拒绝写入更多条目，因此请将 `max_entries` 控制在每个版本 10,000 以内）；默认每个账号每个区域最多 100 个 IP set；每个账号每个区域对 Update 操作限制每秒 1 次调用、对 Get 操作限制每秒 5 次调用，使用 10,000 的批次大小可让一次运行稳妥地保持在限制之内。

### Google Cloud Armor {#google-cloud-armor}

Cloud Armor 的单条安全策略规则只能容纳 10 个网段，因此封禁会写入 Network Security 的 **address groups**，并由一条拒绝规则引用。地址组在创建时就固定为 IPv4 或 IPv6，容量也同样固定，因此提供商会维护两个地址组，每个版本一个（也可以省略其中一个）。地址组需要 **Cloud Armor Enterprise**，且仅适用于全局后端安全策略。

1. 启用 Network Security API（`networksecurity.googleapis.com`）。
2. 创建地址组，例如：

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. 在后端安全策略中添加一条拒绝规则，表达式为 `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`。
4. 创建一个服务账号并为其生成 JSON 密钥，然后在项目级别为它授予一个自定义角色，仅包含 `networksecurity.addressGroups.get`、`networksecurity.addressGroups.update` 和 `networksecurity.operations.get` 权限。预定义的 Compute Network Admin 角色同样可用，但授予的权限多得多。
5. 配置 `google_credentials`（JSON 密钥内容本身，或存放该密钥的文件路径，且仅限运行同步的用户可读）、`google_ipv4_group` 和/或 `google_ipv6_group`，以及可选的 `google_project_id`（默认取自密钥中的 `project_id`）和 `google_location`（`global`）。

限额说明（[quotas](https://docs.cloud.google.com/armor/quotas)）：每个地址组最多容纳创建时设定的容量，上限为 150,000 个 IPv4 或 50,000 个 IPv6 网段；单次调用最多修改 50,000 个 IPv4 或 20,000 个 IPv6 网段。请将 `max_entries` 保持在地址组容量之内；超出时 Google 会拒绝修改，同步结果中也会注明。

### Azure WAF {#azure-waf}

在 **Front Door** 或 **Application Gateway** 的 WAF 策略中使用带有 `IPMatch` 条件的自定义规则。提供商会管理名为 `{prefix}1`、`{prefix}2`、……（默认为 `ShieldonBans1`、……）的规则，其优先级从 `azure_first_priority` 开始递增（默认 90 到 99），策略中的其他规则和设置则按读取时的原样保留。每条规则最多容纳 600 个网段，因此封禁会按需拆分到多条规则中，最多不超过 `azure_max_rules` 条（默认 10 条）。

1. 创建（或选择）关联到 Front Door 终结点或 Application Gateway 的 WAF 策略。请确保优先级 `azure_first_priority` 到 `azure_first_priority + azure_max_rules - 1` 空闲：只要其中任一优先级被其他规则占用，同步就会拒绝运行。
2. 在 Entra ID 中注册一个应用，为其创建客户端密钥，并仅在该策略上为其服务主体授予一个包含以下权限的自定义角色：
   - Front Door：`Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read` 与 `/write`；
   - Application Gateway：`Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read` 与 `/write`。
3. 配置 `azure_tenant_id`、`azure_client_id`、`azure_client_secret`、`azure_subscription_id`、`azure_resource_group`、`azure_policy_name`、`azure_policy_type`（默认为 `front_door`，或设为 `application_gateway`），以及可选的 `azure_rule_prefix`、`azure_first_priority`、`azure_max_rules`、`azure_values_per_rule`、`azure_match_variable` 和 `azure_ipv6`（见下文）。

规则所比对的地址：

- Front Door 提供 `SocketAddr`（连接到 Front Door 的地址）和 `RemoteAddr`（原始客户端地址，通常来自客户端可以自行写入的 `X-Forwarded-For`）。提供商默认使用 `SocketAddr`，这是被封禁的客户端无法更改的地址。`azure_match_variable` 必须与 Shieldon 读取客户端 IP 的请求头保持一致：使用 `SocketAddr` 时，应读取 `X-Azure-SocketIP`（即 `VisitorFactory.for_edge(TrustedEdge.AZURE)` 读取的请求头），绝不要读取 `X-Azure-ClientIP`，否则 Shieldon 封禁的是客户端自己写入的地址，而边缘规则比对的却是另一个地址。仅当 Front Door 前面还有一层可信代理、且 Shieldon 读取的是它转发的地址时，才应设为 `RemoteAddr`。
- Application Gateway 规则比对的是连接的地址 `RemoteAddr`，且其 `IPMatch` 仅支持 IPv4；IPv6 封禁会被视为不支持而跳过。
- Front Door 的参考文档并未说明 `IPMatch` 是否支持 IPv6，因此除非设置了 `azure_ipv6`，否则 IPv6 封禁在这里同样会被跳过；请先在你的策略上测试后再设置，因为一次被拒绝的写入也会导致 IPv4 封禁无法写入。

限额说明：两者每个策略均最多 100 条自定义规则，与你自己的规则共享；Front Door 每条自定义规则最多 600 个 IP 网段，Application Gateway 每个匹配条件最多 540 个（在 CRS 3.2 或 DRS 下为 600 个）。`azure_values_per_rule` 在 Front Door 上默认为 600，在 Application Gateway 上默认为 540（最高 600），且 Application Gateway 的优先级范围为 1 到 100。提供商会拒绝写入超过 `azure_max_rules` x `azure_values_per_rule` 个条目（默认 6,000 或 5,400）；请将 `max_entries` 控制在此范围以内。

## 边缘节点后的真实客户端 IP {#the-real-client-ip-behind-an-edge}

在边缘节点之后，连接来自边缘节点本身：所有封禁都会落在边缘节点的地址上。请使用 `VisitorFactory.for_edge()` 构建访客，并将其传给中间件。这样，只有当连接来自该边缘公开发布的网段（或你列出的 `proxies`，例如位于边缘与服务器之间的自有负载均衡器）时，Shieldon 才会从边缘的请求头中读取客户端地址，并从右向左遍历 `X-Forwarded-For`。同一时间只能使用一个边缘，因为不同边缘发送的请求头不同。

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| 边缘 | 请求头 | 信任的网段 |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Cloudflare 的 IP 网段 |
| `TrustedEdge.AWS` | `X-Forwarded-For` | CloudFront 面向源站的服务器（`CLOUDFRONT_ORIGIN_FACING`） |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`（扣除负载均衡器自身的地址） | `130.211.0.0/22`、`35.191.0.0/16`、`2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | `AzureFrontDoor.Backend` 服务标签 |

- Google 的负载均衡器会在 `X-Forwarded-For` 末尾追加 `client, load-balancer`，因此工厂会在每个来自 Google 网段的跳点之后跳过一个条目，且仅在这种情况下跳过。
- `X-Azure-SocketIP` 是 Front Door 的 `SocketAddr` 规则所比对的地址；客户端可以写入的 `X-Azure-ClientIP` 绝不会被读取。
- AWS Application Load Balancer 没有公开发布的网段：请将其子网添加到 `proxies` 中。如果同时位于 CloudFront 和 ALB 之后，工厂会同时信任两者。
- 这些网段随 Shieldon 一同发布，并附带其发布日期，处理请求时绝不会去拉取。如需使用更新的网段，可以用每周执行的任务拉取 Cloudflare 或 AWS 的列表（`EdgeRanges.SOURCES`），用 `EdgeRanges.parse(edge, body)` 解析，再用 `EdgeRanges.write(edge, ranges, updated, source, directory)` 保存；Azure 的服务标签文件每周都会变动，需要手动下载（`EdgeRanges.AZURE_DOWNLOAD`）。`EdgeRanges.load(edge, directory)` 会优先使用该文件，而不是内置数据。Google 仅以文字描述的方式记录其网段，因此会随 Shieldon 版本更新而更新。

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

边缘的请求头只作用于 Shieldon 自身的 `Visitor`：应用的其余部分还需要配置框架自身的代理处理（Werkzeug 的 `ProxyFix`、Django 的 `SECURE_PROXY_SSL_HEADER`、Uvicorn 的 `--forwarded-allow-ips`）。如果边缘与应用之间还有负载均衡器，请参阅[在多台服务器上运行](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge)。

## 另请参阅 {#see-also}

- [fail2ban](fail2ban.md)：在没有边缘节点、由访客直接访问的单台服务器上进行封禁。
- [封禁、放行与清理](actions.md)：会被推送的封禁。
