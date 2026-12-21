# BAN、許可、クリーンアップ

[すべてのドキュメント](README.md)

管理者が行う操作（アドレスの BAN、BAN の解除、アドレスの許可、期限切れデータの削除）は*アクション*と呼ばれます。アクションは、ストアを渡して一度構築し、リクエストの値を渡して呼び出す小さなクラスです。アクションは変更ごとにイベントをディスパッチするため、[アラート](alerts.md)、ログ、[エッジ同期](edge-firewalls.md)がそれに追従します。このページでは、BAN と許可、保存済みルールとログの読み取り、そしてクリーンアップについて説明します。PHP 版パッケージは同じ機能を管理パネル、Artisan コマンド、REST API で提供していますが、こちらでは独自の管理ビュー、スクリプト、シェルから呼び出します。

## BAN と許可 {#bans-and-allows}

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

- BAN はそのアドレスに設定されていた既存のルール（許可も含む）を置き換えます。逆に、許可も BAN を置き換えます。`UnbanIp` は許可には影響せず、`RevokeAllow` は BAN には影響しません。
- いずれのアクションも、無効なアドレスや、1 秒から 100 年の範囲外の期間（永久にする場合は省略します）に対しては `ValueError` を送出します。
- 手動の BAN はチャレンジではなく拒否となるため、CAPTCHA で解除することはできません。有効期限の有無にかかわらず、[エッジファイアウォール](edge-firewalls.md)に反映されます。
- `UnbanIp` の後も、フィルターはそれまでのカウントに基づいてそのアドレスにチャレンジを課す場合があります。`ResetCounters` を使うとそれらのカウントがリセットされます。
- `KeepOffEdge(update)(["198.51.100.7"])` はアドレスを `edge.never_block` に追加します。これにより、ファイアウォール自体は BAN を続けたまま、次回のエッジ同期ですべてのプロバイダーからそのアドレスが削除されます。
- `ArrangePipeline` はステージの新しい順序を保存します。[ルールコンポーネント](rule-components.md#changing-the-order-at-run-time)を参照してください。

## 保存済みルール {#the-stored-rules}

ルールリポジトリは保持している内容を一覧表示できるため、独自の管理ページに利用できます。

```python
from shieldon.enums.rule_type import RuleType

for rule in rules.list(RuleType.DENY, limit=50):
    print(rule.ip, rule.reason.value, rule.expires_at)

print(rules.count(RuleType.TEMPORARY_DENY), "temporary bans")
print(rules.find("203.0.113.7"))  # the rule of one address, or None
```

## ブロックされたリクエストのログ記録 {#logging-blocked-requests}

Shieldon 自体はログを書き込みません。`Firewall` はブロックしたリクエストごとに `VisitorBlocked` をディスパッチし、その記録先はあなたが決めます。PHP 版パッケージと同じログを同じテーブルに残すには、`SqlLogRepository` に `LogEntry` を追加します。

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

リスナーはリクエストの処理中に実行されます。攻撃を受けている間は、ブロックされたリクエストごとに 1 回の書き込みが発生します。これをリクエストの処理経路から外すには、代わりに独自のキューやスレッドにイベントを渡してください。

## クリーンアップ {#the-clean-up}

クリーンアップは 1 台のサーバーでスケジュール実行し、決してリクエストの処理経路では実行しないでください。

```python
from shieldon.actions.prune_expired import PruneExpired

pruned = PruneExpired(rules, logs, clock, events)(log_days=30)
print(pruned.rules, pruned.logs)  # what was deleted
counters.prune()  # SqlCounterStore: expired counters
```

`log_days=None` にするとすべてのログエントリが保持されます。それ以外の場合は 1〜36,500 の値を指定します。実行すると `ExpiredPruned` がディスパッチされます。複数サーバーで運用する場合は、1 台でのみ実行するか、独自のロックで囲んでください。詳しくは[複数サーバーでの運用](several-servers.md)を参照してください。

## イベント {#events}

すべてのアクションは、渡されたディスパッチャーを通じてイベントをディスパッチします。

| イベント | 発生タイミング |
|---|---|
| `VisitorBlocked` | ファイアウォールがリクエストをブロックしたとき（許可以外のすべての判定）。 |
| `IpBanned` | アドレスが BAN されたとき。`BanIp` によるもの（`manual` が true）、一時的な BAN、またはステージが要求した BAN のいずれか。 |
| `BanEscalated` | 一時的な BAN が永久 BAN になったとき（[エスカレーション](how-it-works.md#bans)）。 |
| `IpUnbanned`、`IpAllowed`、`AllowRevoked` | `UnbanIp`、`AllowIp`、`RevokeAllow`。 |
| `CaptchaPassed` | 訪問者が CAPTCHA を解いたとき（`ban_lifted` は BAN が解除されたかどうかを示します）。 |
| `CountersReset` | `ResetCounters`。 |
| `ExpiredPruned` | `PruneExpired`。 |
| `SettingsUpdated` | `UpdateSettings` が設定を保存または破棄したとき。 |
| `EdgeSynced` | `SyncEdge` が実行されたとき。 |

`shieldon.dispatch.event_dispatcher.EventDispatcher` はイベントクラスからリスナーへのマップを受け取り、リスナーを順番に実行します。代わりに、フレームワークのシグナルへのアダプターなど、`dispatch(event)` を持つ任意のオブジェクトを使うこともできます。

## 関連項目 {#see-also}

- [アラート](alerts.md)：BAN アラートを送信するリスナーについて。
- [fail2ban](fail2ban.md)：永久 BAN をログに書き込むリスナーについて。
- [ストレージ](storage.md)。
