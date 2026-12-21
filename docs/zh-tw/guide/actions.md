# 封鎖、允許與清理

[所有文件](README.md)

管理員所做的事情（封鎖位址、解除封鎖、允許位址、清除已過期的資料）都是一個*動作（action）*：一個小型類別，您只需搭配它的儲存區建立一次，再以請求的值呼叫它即可。每項變更都會由動作派發一個事件，讓[警示](alerts.md)、日誌與[邊緣同步](edge-firewalls.md)隨之更新。本頁說明封鎖與允許、讀取已儲存的規則與日誌，以及清理作業。PHP 套件透過其管理面板、Artisan 指令與 REST API 提供相同的功能；在這裡，您可以從自己的管理畫面、腳本或 shell 中呼叫它們。

## 封鎖與允許 {#bans-and-allows}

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

- 封鎖會取代該位址原有的任何規則（包括允許規則），反之亦然。`UnbanIp` 不會動到允許規則，`RevokeAllow` 也不會動到封鎖規則。
- 若位址無效，或持續時間不在一秒到一百年之間（永久封鎖請省略此參數），每個動作都會引發 `ValueError`。
- 手動封鎖會直接拒絕，而不是要求驗證：驗證碼無法解除它。無論是否設有到期時間，手動封鎖都會推送至[邊緣防火牆](edge-firewalls.md)。
- 執行 `UnbanIp` 之後，過濾器仍可能根據已累計的次數要求該位址進行驗證；`ResetCounters` 會讓這些計數重新開始。
- `KeepOffEdge(update)(["198.51.100.7"])` 會將位址加入 `edge.never_block`，讓下一次邊緣同步將它們從所有供應商上移除，而防火牆仍會繼續封鎖它們。
- `ArrangePipeline` 會儲存各階段的新順序；請參閱[規則元件](rule-components.md#changing-the-order-at-run-time)。

## 已儲存的規則 {#the-stored-rules}

規則儲存庫可以列出其中保存的內容，供您打造自己的管理頁面：

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## 記錄遭阻擋的請求 {#logging-blocked-requests}

Shieldon 本身不會寫入任何日誌：`Firewall` 會為每個遭阻擋的請求派發 `VisitorBlocked`，由您決定要將它送往何處。若要保留與 PHP 套件相同的日誌（使用同一張資料表），請將 `LogEntry` 附加到 `SqlLogRepository`：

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

監聽器會在請求處理期間執行。遭受攻擊時，每個遭阻擋的請求就會產生一次寫入；若要讓它不佔用請求路徑，請改將事件交給您自己的佇列或執行緒處理。

## 清理作業 {#the-clean-up}

請在單一伺服器上排程執行，絕不要放在請求路徑上：

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` 會保留所有日誌項目；否則其值為 1 到 36,500。它會派發 `ExpiredPruned`。若有多台伺服器，請只在其中一台上執行，或自行在它外圍加上鎖；請參閱[在多台伺服器上執行](several-servers.md)。

## 事件 {#events}

每個動作都會透過您提供的派發器派發其事件：

| 事件 | 時機 |
|---|---|
| `VisitorBlocked` | 防火牆阻擋了一個請求（允許以外的任何判定）。 |
| `IpBanned` | 某個位址遭到封鎖：由 `BanIp`（`manual` 為 true）、暫時封鎖，或由某個階段要求的封鎖。 |
| `BanEscalated` | 暫時封鎖升級為永久封鎖（[升級封鎖](how-it-works.md#bans)）。 |
| `IpUnbanned`、`IpAllowed`、`AllowRevoked` | `UnbanIp`、`AllowIp`、`RevokeAllow`。 |
| `CaptchaPassed` | 訪客解出了驗證碼（`ban_lifted` 表示是否解除了封鎖）。 |
| `CountersReset` | `ResetCounters`。 |
| `ExpiredPruned` | `PruneExpired`。 |
| `SettingsUpdated` | `UpdateSettings` 儲存或清除了設定。 |
| `EdgeSynced` | `SyncEdge` 已執行。 |

`shieldon.dispatch.event_dispatcher.EventDispatcher` 接受由事件類別對應到監聽器的對照表，並依序執行它們。任何具備 `dispatch(event)` 的物件也都可以代替它，例如連接到您框架訊號機制的轉接器。

## 延伸閱讀 {#see-also}

- [警示](alerts.md)：傳送封鎖警示的監聽器。
- [fail2ban](fail2ban.md)：將永久封鎖寫入日誌的監聽器。
- [儲存區](storage.md)。
