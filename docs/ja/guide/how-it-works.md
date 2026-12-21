# 動作の仕組み

[すべてのドキュメント](README.md)

このページでは、Shieldon がリクエストに対して何を行うかを説明します。使用する用語、防御するレイヤー、すべてのリクエストが通過する検査パイプライン、下される可能性のある判定、判定を下すルールとフィルター、そしてその後に続く BAN について解説します。各要素の詳細は、ここからリンクしているページで説明しています。

## 用語 {#terms}

| 用語 | 意味 |
|---|---|
| ステージ（Stage） | 検査パイプラインの 1 ステップ。ルールまたはフィルターを指します。 |
| ルール（Rule） | リクエストの見た目（アドレス、ユーザーエージェント、ヘッダー、パス）から判定するステージ。 |
| フィルター（Filter） | クライアントの経時的な振る舞い（カウント）から判定するステージ。 |
| コンポーネント（Component） | コードではなくデータ（条件とアクション）から構築したステージ。[ルールコンポーネント](rule-components.md)を参照してください。 |
| 判定（Verdict） | ステージが下す決定：allow、deny、challenge、または queue。 |
| ブロック（Blocked） | allow 以外の判定を受けたリクエスト。 |
| 信頼されたクローラー（Trusted crawler） | DNS によって検証された検索エンジンクローラー（Google、Bing など）。 |
| 一時的な BAN（Temporary ban） | ステージ（通常はフィルター）が訪問者にチャレンジを出したときに開始される BAN。一定時間が経過するか、訪問者が CAPTCHA を解くと解除されます。 |
| 永久 BAN（Permanent ban） | 自然に解除されることはなく、CAPTCHA でも解除できない BAN。エスカレーションによる BAN、有効期限なしの手動 BAN、または有効期限なしのステージ要求 BAN が該当します。これらと有効期限付きの手動 BAN は、[エッジファイアウォール](edge-firewalls.md)へプッシュできます。 |
| 手動 BAN（Manual ban） | コードから `BanIp` で作成した BAN（有効期限の有無を問わない）。CAPTCHA では解除できません。 |
| ステージ要求 BAN（Stage-requested ban） | ハニーポットのように、拒否時にステージ自身が要求する BAN。デフォルトでは 1 日間、または無期限。 |

## レイヤー {#layers}

![Shieldon のレイヤー：リクエストは最初にエッジのブロックリスト（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF）を通過して BAN 済みクライアントが落とされ、次に任意の fail2ban を実行するサーバーレイヤー、続いて Python アプリの ASGI または WSGI ミドルウェアと検査パイプラインに到達して allow、deny 403、challenge CAPTCHA、または queue 503 を返します。期限付きの BAN はアプリ内に留まり、永久 BAN（エスカレーションによるもの、デフォルト無効）と手動 BAN はエッジへプッシュされ、fail2ban 用のログにも書き出せます。](../../images/layers.svg)

Shieldon は多層で防御します。外側から順に、リクエストは次のレイヤーを通過します：

- **エッジ（Edge）。** サーバーの前段にある Cloudflare、AWS WAF、Google Cloud Armor、または Azure WAF。永久 BAN をここにプッシュできるため、BAN されたクライアントはサーバーに一切コストをかけることなく遮断されます。エッジの背後では、Shieldon はエッジのヘッダーからクライアントの実際のアドレスを読み取ります。[エッジファイアウォール](edge-firewalls.md)を参照してください。
- **サーバー（Server）**（任意）。エッジとアプリの間にある fail2ban。Shieldon 自身がサーバーのファイアウォールを変更することはありませんが、数行のコードを追加するだけで各永久 BAN を fail2ban が読み取るログに書き出し、Python が動き出す前にサーバーのファイアウォールでクライアントを遮断できます。これは訪問者が直接アクセスする単一サーバー構成に適しています（エッジの背後では、サーバーにはエッジのアドレスしか見えません）。[fail2ban](fail2ban.md) を参照してください。
- **アプリケーション（Application）。** ミドルウェアがあなたのコードの前段で動作します。ルールがリクエストの見た目から判定し、フィルターがクライアントの振る舞いから判定します。不審なクライアントには CAPTCHA と一時的な BAN が科され、そのままアクセスを続ける場合は永久 BAN にすることができます。

## 検査パイプライン {#the-inspection-pipeline}

![リクエストが検査パイプラインを通過する流れ：ステージは順番に実行され、最初に IP ルールと保存済みルール、次に信頼されたクローラー、ハニーポット、スキャナープローブ、その他のルール、最後にフィルターが実行されます。最初に判定を返したステージが決定を下します。allow はリクエストをアプリへ通し、deny は 403 を返し、challenge は CAPTCHA を表示して一時的な BAN を開始し、queue は 503 を返します。どのステージも判定を下さなかったリクエストは許可されます。](../../images/pipeline.svg)

各リクエストは、`VisitorFactory` によって WSGI の environ または ASGI の scope から構築される `Visitor`（IP、ユーザーエージェント、ヘッダー、セッション、メソッド、パス）になります。`Firewall` はそれを `InspectionPipeline`、つまり列挙したステージに順番に通します。最初に判定を返したステージが決定を下し、すべてのステージを通過した訪問者は許可されます。

Shieldon 組み込みのステージが意味をなす順序（`BuiltinStages.CLASSES`）と、PHP パッケージのデフォルトの順序は次のとおりです：

| ステージ | PHP パッケージのデフォルトで有効 | 判定基準 |
|---|---|---|
| `IpRule` | はい | IP の許可リストと拒否リスト。 |
| `RuleListRule` | はい | データベースに保存された許可と BAN。 |
| `TrustedBotRule` | はい | 信頼されたクローラー：DNS で検証された検索エンジン。 |
| `HoneypotRule` | はい（トラップファイルが存在するまで何もしない） | [おとり URL](honeypot.md) へのリクエスト。 |
| `ProbeRule` | はい | [脆弱性スキャナー](scanner-probes.md)が試行するパス。 |
| `UserAgentRule` | はい | ユーザーエージェント。 |
| `HeaderRule` | はい（初期状態のリストは空） | リクエストのヘッダー。 |
| `RdnsRule` | いいえ | クライアントの逆引き DNS 名。 |
| `FrequencyFilter` | はい | クライアントが送信したリクエスト数。 |
| `CookieFilter` | いいえ | クライアントが [JavaScript Cookie](javascript-cookie.md) スクリプトを実行したかどうか。 |
| `RefererFilter` | いいえ | `Referer` なしのリクエスト。 |
| `MultiSessionFilter` | いいえ | クライアントあたりのセッション数。 |
| `SessionLimitFilter` | いいえ | 同時にオンラインの訪問者数。 |

Python 版のパイプラインには、列挙したステージだけがそのまま含まれます。ルールはフィルターより前に配置してください。許可された IP や信頼されたクローラーは、自身のルールより後のすべてのステージをスキップします。`OrderJudge` は順序をチェックし、見つけた誤りを指摘します。[ルールコンポーネント](rule-components.md#the-order-check)を参照してください。どのステージも判定を下さなかったリクエストには `Verdict.undecided_allow()`（許可）が返されます。判定は `verdict.is_allowed()` で確認し、`Verdict.allow()` と比較してはいけません。

## 判定 {#verdicts}

| 判定 | ミドルウェアから訪問者に返されるもの |
|---|---|
| allow | あなたのアプリケーション。 |
| deny | 403 ページ。 |
| challenge | [CAPTCHA](captcha.md) を含む 403 ページ。解くと訪問者の一時的な BAN が解除され、カウントがリセットされて、元々リクエストしたページへ戻されます。 |
| queue | サイトが混雑していることを伝える 503 ページ（オンライン数の上限）。 |

ブロックに終了時刻がある場合は、403 ページでも意図的に `Retry-After` を送信します。一時的な BAN には終わりがあり、`Retry-After` はクライアントが「後でまた来てください」という意味ですでに読み取っているヘッダーだからです。フィルターに引っかかったばかりの訪問者に対しては、フィルターの集計ウィンドウではなく、一時的な BAN の長さが返されます。

内部の理由コード（`minutely_limit` など）は、`DefaultPages(show_reason=True)` を渡さない限り表示されません。サポート時には便利ですが、スクレイパーにどの制限に引っかかったかを教えてしまうことになります。[設定](configuration.md#the-pages-visitors-see)を参照してください。

## ルール {#rules}

**ルール**はリクエストの見た目から判定します：

- `IpRule`：IPv4・IPv6 アドレスおよび CIDR 範囲。許可リストが優先され、`deny_all=True` は許可されていない全員を拒否します。
- `RuleListRule`：データベースに保存された許可と BAN（手動の許可・BAN、一時的な BAN、ステージが要求した BAN）。`Escalation` を渡すと、一時的な BAN を永久 BAN に切り替えます（後述）。
- `TrustedBotRule`：Google、Bing、Yahoo、Yandex、Facebook、Twitter、および独自に追加したクローラーを逆引き・正引き DNS で検証します。信頼されたクローラーは許可され、そのユーザーエージェントを騙るなりすましは拒否されます。結果はアドレスごとに記憶され、新しいアドレスの検証はクライアント単位および全体のルックアップ予算内で行われるため、偽クローラーの大量アクセスで全ワーカーが DNS ルックアップに占有されることはありません。
- `HoneypotRule`：おとり URL をリクエストしたクライアントを BAN します。[ハニーポット](honeypot.md)を参照してください。
- `ProbeRule`：`/.env` や `/wp-login.php` など脆弱性スキャナーが試行するパスを拒否し、試行を続けるクライアントを BAN します。[スキャナープローブ](scanner-probes.md)を参照してください。
- `UserAgentRule`：拒否するユーザーエージェントの文字列断片、および任意で空のユーザーエージェントを拒否します。
- `HeaderRule`：拒否するヘッダー値と、すべてのブラウザーが送信するためリクエストに必須とするヘッダーを指定します。
- `RdnsRule`：指定したドメイン配下のホスト名を拒否し、任意でホスト名を持たないクライアントや正引きで元のアドレスに戻らないホスト名のクライアントを拒否します。リクエストごとに DNS を照会し（`CachedResolver` を渡した場合はアドレスごとにキャッシュ）、ルックアップ予算の制限がないため、CDN やプロキシのレート制限など、件数を抑えられるものの背後でのみ使用してください。

各ルールのオプションは[設定](configuration.md#the-stages)に記載しています。

## フィルター {#filters}

**フィルター**は各クライアントの行動をカウントし、上限を超えたクライアントにチャレンジを出します：

- `FrequencyFilter`：秒、分、時間、日ごとのリクエスト数（デフォルトの `None` で個別の上限をオフにします）。
- `CookieFilter`：JavaScript によって設定される Cookie。[JavaScript Cookie](javascript-cookie.md) を参照してください。
- `RefererFilter`：`Referer` なしのリクエスト。
- `MultiSessionFilter`：クライアントあたりの異なるセッション数。ミドルウェアに `session_id` 関数を渡してください。[ミドルウェアとフレームワーク](middleware.md#sessions)を参照してください。
- `SessionLimitFilter`：同時にオンラインの訪問者数。上限を超えた訪問者には、チャレンジではなくキュー（503）が返されます。訪問者はセッション単位でカウントされるため、セッション Cookie を破棄するボットはリクエストごとに新しい枠を取ってしまいます。前段に頻度フィルターを配置したままにしてください。

クライアントは IPv4 アドレスまたは IPv6 ネットワーク（デフォルトは `/64`、`ipv6_prefix`）で識別されます。カウントはカウンターストアに保持され、すべてのワーカーで共有する必要があります。`SqlCounterStore`、または独自のキャッシュ上の `CacheCounterStore` を使用します。[ストレージ](storage.md#counter-stores)を参照してください。

## BAN {#bans}

- **一時的な BAN（Temporary bans）。** `Firewall` に `TemporaryBans` を渡すと、ステージ（通常はフィルター）からチャレンジを受けた訪問者はその `seconds`（1 時間）の間 BAN され、CAPTCHA を解くか BAN が終了するまで、すべてのリクエストで CAPTCHA が表示されます。渡さない場合、チャレンジは制限に達したウィンドウの期間中のみ続きます。
- **エスカレーション（Escalation）**（`RuleListRule` に `Escalation` を渡さない限りオフ）。BAN された訪問者が短時間に連続してリクエストを送り続けると、永久 BAN になります：`attempts`（10）回のリクエストが、それぞれ前回のリクエストから最大 `within`（5）秒以内に行われた場合に発動し、`reset_after`（1,800）秒より長い間隔が空くとカウントがリセットされます。BAN 中の訪問者からのリクエストごとにデータベースへの書き込みが 1 回発生します。有効にする際は注意してください。永久 BAN は期限切れになることがなく、通常の利用者でも引っかかることがあります（チャレンジページをリロードする人、1 画面で複数のリクエストを発行するシングルページアプリ、1 つの共有 IP の背後にいる多数のユーザー、リンクを複数回取得する SNS クローラーなど）。CAPTCHA への回答はカウントされません。ミドルウェアはチャレンジフォームを検査せずに受け付けるためです。
- **手動 BAN（Manual bans）** は `BanIp` で作成し、`UnbanIp` で解除します。[BAN、許可、クリーンアップ](actions.md)を参照してください。CAPTCHA では解除できません。
- **ステージが要求する BAN（Bans a stage asks for）。** [ハニーポット](honeypot.md)と[スキャナープローブ](scanner-probes.md)は、`Firewall` に渡した `RequestedBans` を通じて、独自にクライアントを BAN します（デフォルトで 1 日間）。[独自のステージ](extending.md#asking-for-a-ban)からも同様に BAN を要求できます。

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

BAN は `RuleListRule` によって読み取られます。パイプラインにこれがない場合、一時的な BAN は保存されても何も作用しないため、`TemporaryBans` も渡さないでください。永久 BAN は[エッジファイアウォール](edge-firewalls.md)や [fail2ban](fail2ban.md) へプッシュできます。

## 関連項目 {#see-also}

- [ルールコンポーネント](rule-components.md)：ステージの並び替え、切り替え、データからの独自コンポーネントの構築。
- [設定](configuration.md)：ルール、フィルター、BAN の全オプション。
- [既知の制限事項](known-limitations.md)。
