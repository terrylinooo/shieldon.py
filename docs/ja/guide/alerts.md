# アラート

[すべてのドキュメント](README.md)

Shieldon は、アドレスを BAN した際に Slack、Discord、または Telegram で通知できます。送信には標準ライブラリの HTTP クライアントを使用するため、追加パッケージは不要です。このページでは、チャンネルの設定、テスト送信、通知対象イベントの選択、フラッド保護、レスポンス送信後のアラート送信、そして独自のチャンネルについて説明します。

## チャンネルの設定 {#setting-up-the-channels}

Webhook URL とボットトークンは設定ファイルまたは環境変数に保存し、そこからチャンネルを構築します。`AlertChannels.from_settings()` は、設定が空または存在しないチャンネルを除外します。

```python
import os

from shieldon.alerts.alert_channels import AlertChannels
from shieldon.alerts.urllib_webhook_poster import UrllibWebhookPoster
from shieldon.http_client.urllib_client import UrllibClient

# A short timeout: the request that caused the ban waits for the channels.
poster = UrllibWebhookPoster(UrllibClient(timeout=3))

channels = AlertChannels.from_settings(
    poster,
    {
        "slack_webhook_url": os.environ.get("SHIELDON_SLACK_WEBHOOK_URL"),
        "discord_webhook_url": os.environ.get("SHIELDON_DISCORD_WEBHOOK_URL"),
        "telegram_bot_token": os.environ.get("SHIELDON_TELEGRAM_BOT_TOKEN"),
        "telegram_chat_id": os.environ.get("SHIELDON_TELEGRAM_CHAT_ID"),
    },
)
print(channels.names())  # the channels built
```

次に、アラートをファイアウォールのイベントに接続します。

```python
from shieldon.actions.ban_ip import BanIp
from shieldon.alerts.alert_composer import AlertComposer
from shieldon.alerts.alert_throttle import AlertThrottle
from shieldon.alerts.send_ban_alerts import SendBanAlerts
from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.enums.alert_kind import AlertKind
from shieldon.events.visitor_blocked import VisitorBlocked

alerts = SendBanAlerts.throttled(
    channels,
    # One alert per kind every 10 minutes, then "N more bans during this period".
    AlertThrottle(counters, clock, window=600),
    AlertComposer(site="example.com", timezone="Asia/Taipei"),
    kinds=[AlertKind.BAN_ESCALATED, AlertKind.TEMPORARY_BAN, AlertKind.MANUAL_BAN],
)


def log_blocked(event: VisitorBlocked) -> None:
    print("Shieldon blocked", event.visitor.ip)


events = EventDispatcher(alerts.listeners(), {VisitorBlocked: [log_blocked]})

firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))
ban = BanIp(rules, clock, events)  # manual bans alert too
```

チャンネルを確認するには、テストメッセージを送信します。`channels.send()` は各チャンネルの失敗内容を返し、配信された場合は `None` を返します。失敗内容には、サービスからの応答や、どの設定が不正な形式であるかが示されます。

```python
from datetime import UTC, datetime

from shieldon.alerts.alert_log import AlertLog

for name, failure in channels.send(AlertComposer().test(datetime.now(UTC))).items():
    print(name, "sent" if failure is None else AlertLog.describe(failure))
```

## イベント {#events}

`kinds` には、アラートを送信するイベントを列挙します。`AlertKind` のメンバー、またはその値を指定できます。

| 種類 | 発生タイミング |
|---|---|
| `ban_escalated` | 一時的な BAN が永久 BAN になったとき（[エスカレーション](how-it-works.md#bans)）。 |
| `temporary_ban` | チャレンジを受けた訪問者が一時的に BAN されたとき。トラフィックの多いサイトでは頻繁に発生します。 |
| `manual_ban` | `BanIp` がアドレスを BAN したとき。 |
| `honeypot_ban` | クライアントが[おとり URL](honeypot.md) をリクエストして BAN されたとき。 |
| `probe_ban` | クライアントが[スキャナーが試みるパス](scanner-probes.md)の探索を繰り返して BAN されたとき。公開サイトであればどこでも頻繁に発生します。 |
| `stage_ban` | [独自のステージ](extending.md#asking-for-a-ban)が訪問者を拒否し、BAN を要求したとき。 |

デフォルトは `ban_escalated` のみです。管理者に変更を許可する場合は、実行時設定 `notifications.events` が同じリストを保持します。

## アラート送信の仕組み {#how-alerts-are-sent}

- **リクエスト処理中の送信。** `SendBanAlerts` は BAN の原因となったリクエストの中で実行されますが、そのリクエストに例外を送出することはありません。失敗したチャンネルがあっても他のチャンネルは止まらず、失敗は `report` コーラブル `(exception, channel) -> None`（デフォルトは `shieldon.alerts` ロガー）に渡されます。例外そのものではなく、URL やトークンを決して含まない `AlertLog.describe(exception)` をログに記録してください。リトライは行われません。
- **フラッド保護。** `AlertThrottle` を使うと、1 つのウィンドウ（デフォルトは 10 分間）につき各種類のアラートが 1 件だけ送信されます。その後の BAN はカウントされ、ウィンドウが終了すると件数をまとめたサマリーが 1 件送信されます（「example.com: 37 more temporary bans during this period」）。サマリーは後続のウィンドウの最初のアラートとともに送信されます。BAN が続かない場合でも送信するには、同じ構成（同じストア、`window`、`scope`、`kinds`）で構築した `alerts` について、スケジュールされたジョブから少なくともウィンドウごとに 1 回 `alerts.flush()` を呼び出してください。ウィンドウは最初の BAN 発生時刻ではなく時計の時刻（10:00、10:10、...）に従います。カウントはカウンターストアに保存されるため、それを共有するすべてのワーカーとサーバーで制限が共有されます。
- **待ち時間。** スロットルを使うと、1 件の BAN で送信されるメッセージはチャンネルあたり最大 2 件になるため、BAN の原因となったリクエストの待ち時間は最悪でも約 2 x チャンネル数 x クライアントのタイムアウトです。タイムアウトを短くするか、レスポンス送信後にアラートを送信してください（後述）。
- **シークレット。** Webhook URL とボットトークンは、送信クラスが送出または報告する内容にも、その `repr()` にも現れず、pickle 化も拒否されます。送信クラスはこれらを `shieldon.alerts.secret.Secret` に保持しています。
- **起動時の設定検証。** URL、トークン、チャット ID が不正な形式の場合、送信クラスのコンストラクターは `InvalidAlertSetting`（`key` が該当する設定を示す `ValueError`）を送出します。`AlertChannels.from_settings()` はこれを捕捉し、そのチャンネルを除外してエラーを `report` コーラブルに渡し、他のチャンネルはそのまま動作を続けます。`AlertComposer`、`AlertThrottle`、`SendBanAlerts` は範囲外の値に対して意図的にこの例外を送出し、入力ミスが黙って置き換えられることがないようにしています。これらは起動時に一度だけ構築してください。
- **文面。** `AlertComposer` は、サイト名とタイムゾーンを含むメッセージを英語で作成します。他の言語で記述するには `messages=` を渡し（`AlertComposer.MESSAGES` にすべてのキーが列挙されています）、複数形が 3 種類以上ある言語では `plural=` も渡してください。メッセージはどのチャンネルでもプレーンテキストです。

## レスポンス送信後のアラート送信 {#sending-alerts-after-the-response}

訪問者がチャンネルの応答を一切待たずに済むようにするには、`DeferredAlerts` で BAN イベントを保留し、レスポンスの送信後にそのアラートを送信します。

```python
from shieldon.alerts.deferred_alerts import DeferredAlerts

deferred = DeferredAlerts(alerts)
events = EventDispatcher(deferred.listeners(), {VisitorBlocked: [log_blocked]})
firewall = Firewall(pipeline, events, TemporaryBans(rules, clock, seconds=3600))

# After each response, off the request path: a background task in an ASGI
# framework, a thread or your task queue in a WSGI one.
deferred.send()
```

`send()` は、それまでに保留されたすべてのイベントのアラートを 1 回だけ送信します。どのスレッドから呼び出しても構いません。呼び出したワーカーは送信が完了するまで処理中のままになります。

## Telegram {#telegram}

@BotFather でボットを作成してグループまたはチャンネルに追加し（あるいはボットとのチャットを開始し）、チャットの数値 ID（グループやチャンネルの場合は `-100...`）または公開チャンネルの `@name` を使用します。`telegram_api_base` は独自の Bot API サーバーを指定します。Telegram ではメッセージによるメンション通知を無効にできないため、サイト名に `@username` が含まれているとそのメンバーに通知が届きます。Discord では誰にもメンション通知は飛びません。

## その他のチャンネル {#other-channels}

チャンネルは `send(alert)` を持つ任意のオブジェクト（`AlertSender` 契約）です。チャンネルを追加するには、チャンネルを自分で構築します。

```python
from shieldon.alerts.alert import Alert
from shieldon.alerts.slack_webhook_sender import SlackWebhookSender


class LogSender:
    """Writes each alert to the application's log."""

    def send(self, alert: Alert) -> None:
        print(alert.subject, alert.intro, dict(alert.details))


channels = AlertChannels(
    {
        "log": LogSender(),
        "slack": SlackWebhookSender(poster, "https://hooks.slack.com/services/T000/B000/XXXX"),
    }
)
```

それ以外の用途については、すべての BAN でリスン可能なイベントがディスパッチされます。[イベント](actions.md#events)および [fail2ban](fail2ban.md) の例を参照してください。

## 関連項目 {#see-also}

- [BAN、許可、クリーンアップ](actions.md#events)：イベントについて。
- [複数サーバーでの運用](several-servers.md)：スロットルがカウントに使用する共有カウンターストアについて。
