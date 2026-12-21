# 封禁、放行与清理

[全部文档](README.md)

管理员执行的操作（封禁某个地址、解除封禁、放行某个地址、清理已过期的数据）都是一个*动作*（action）：一个只需用其存储构建一次、再传入请求中的值进行调用的小型类。每次变更时，动作都会派发一个事件，因此[告警通知](alerts.md)、日志和[边缘同步](edge-firewalls.md)都会随之响应。本页介绍封禁与放行、读取已存储的规则与日志，以及清理工作。PHP 版扩展包通过其管理面板、Artisan 命令和 REST API 提供相同的功能；在这里，你可以在自己的管理视图、脚本或 shell 中调用它们。

## 封禁与放行 {#bans-and-allows}

```python
from shieldon.actions.allow_ip import AllowIp
from shieldon.actions.ban_ip import BanIp
from shieldon.actions.reset_counters import ResetCounters
from shieldon.actions.revoke_allow import RevokeAllow
from shieldon.actions.unban_ip import UnbanIp
from shieldon.dispatch.event_dispatcher import EventDispatcher

events = EventDispatcher()  # or the one your alerts listen to

BanIp(rules, clock, events)("203.0.113.7")  # for good
BanIp(rules, clock, events)("203.0.113.8", 86400)  # for a day
UnbanIp(rules, events)("203.0.113.8")  # the lifted ban, or None
AllowIp(rules, clock, events)("198.51.100.7")  # skips every later stage
RevokeAllow(rules, events)("198.51.100.7")  # the revoked allow, or None
ResetCounters(pipeline, events)("192.0.2.10")  # the filters start counting over
```

- 封禁会替换该地址原有的任何规则（包括放行规则），反之亦然。`UnbanIp` 不会影响放行规则，`RevokeAllow` 也不会影响封禁规则。
- 当地址无效，或时长不在一秒到一百年之间时（永久封禁请省略时长），每个动作都会抛出 `ValueError`。
- 手动封禁会被直接拒绝，而不是进行质询：验证码无法解除手动封禁。无论是否设有有效期，它都会被推送到[边缘防火墙](edge-firewalls.md)。
- 执行 `UnbanIp` 后，过滤器仍可能因先前的计数而对该地址发起质询；`ResetCounters` 会将这些计数清零重新开始。
- `KeepOffEdge(update)(["198.51.100.7"])` 会将地址加入 `edge.never_block`，这样下一次边缘同步会将它们从所有服务商处移除，而防火墙仍会继续封禁它们。
- `ArrangePipeline` 用于保存新的阶段顺序；请参阅[规则组件](rule-components.md#changing-the-order-at-run-time)。

## 已存储的规则 {#the-stored-rules}

规则仓库可以列出其中保存的内容，便于你构建自己的管理页面：

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## 记录被拦截的请求 {#logging-blocked-requests}

Shieldon 本身不会写入任何日志：`Firewall` 会为每个被拦截的请求派发 `VisitorBlocked` 事件，由你决定将它记录到哪里。如果要像 PHP 版扩展包那样保存日志，并写入同一张数据表，请将 `LogEntry` 追加到 `SqlLogRepository`：

```python
from shieldon.events.visitor_blocked import VisitorBlocked
from shieldon.logs.log_entry import LogEntry
from shieldon.logs.log_query import LogQuery
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

logs = SqlLogRepository(db)


def log_blocked(event: VisitorBlocked) -> None:
    logs.append(LogEntry.from_verdict(event.visitor, event.verdict, event.occurred_at))


events = EventDispatcher({VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

for entry in logs.query(LogQuery(ip="203.0.113.7", limit=20)):
    print(entry.occurred_at, entry.action.value, entry.reason, entry.path)
```

该监听器在请求处理期间运行。遭受攻击时，这意味着每个被拦截的请求都要执行一次写入；如果要让它脱离请求路径，请改为将事件交给你自己的队列或线程处理。

## 清理 {#the-clean-up}

请在一台服务器上定时执行清理，绝不要放在请求路径中：

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` 会保留所有日志记录；否则取值范围为 1 到 36,500。它会派发 `ExpiredPruned` 事件。如果有多台服务器，请只在其中一台上运行，或者自行在外层加锁；请参阅[在多台服务器上运行](several-servers.md)。

## 事件 {#events}

每个动作都会通过你传入的事件派发器派发其事件：

| 事件 | 触发时机 |
|---|---|
| `VisitorBlocked` | 防火墙拦截了一个请求（除 allow 以外的任何裁决）。 |
| `IpBanned` | 某个地址被封禁：由 `BanIp` 封禁（`manual` 为 true）、临时封禁，或由某个阶段请求的封禁。 |
| `BanEscalated` | 临时封禁升级为永久封禁（[封禁升级](how-it-works.md#bans)）。 |
| `IpUnbanned`、`IpAllowed`、`AllowRevoked` | `UnbanIp`、`AllowIp`、`RevokeAllow`。 |
| `CaptchaPassed` | 访客完成了验证码验证（`ban_lifted` 表示是否解除了封禁）。 |
| `CountersReset` | `ResetCounters`。 |
| `ExpiredPruned` | `PruneExpired`。 |
| `SettingsUpdated` | `UpdateSettings` 保存或清除了设置。 |
| `EdgeSynced` | `SyncEdge` 已运行。 |

`shieldon.dispatch.event_dispatcher.EventDispatcher` 接受从事件类到监听器的映射，并按顺序运行这些监听器。也可以改用任何具有 `dispatch(event)` 方法的对象，例如对接你所用框架信号机制的适配器。

## 另请参阅 {#see-also}

- [告警通知](alerts.md)：发送封禁告警的监听器。
- [fail2ban](fail2ban.md)：将永久封禁写入日志的监听器。
- [存储](storage.md)。
