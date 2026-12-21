# 設定

[すべてのドキュメント](README.md)

Shieldon for Python の設定はコードで行います。オプションを指定してステージを構築し、それを `Firewall` に渡します。一部のオプションは実行時に変更することもでき、データベースに保存されて静的な設定の上に重ねて適用されます。このページでは、各ステージのオプションとデフォルト値、実行時設定とそれを再起動なしで適用する方法、そして訪問者に表示されるページについて説明します。

## ステージ {#the-stages}

すべてのオプションはコンストラクターの引数です。次の表は、各ステージに必要なものと、オプションおよびそのデフォルト値を示しています：

| ステージ | 必要なもの | オプション（デフォルト値） |
|---|---|---|
| `IpRule` | | `allow=()`、`deny=()`、`deny_all=False`。アドレスと CIDR 範囲（IPv4 と IPv6）。 |
| `RuleListRule` | ルールリポジトリ、クロック | `escalation=None`：`Escalation(attempts=10, within=5, reset_after=1800)` を指定すると、繰り返される一時的な BAN を永久 BAN にします。 |
| `TrustedBotRule` | リゾルバー、カウンターストア、クロック | `bots=None`（`TrustedBot.defaults()`：Google、Bing、Yahoo、Yandex、Facebook、Twitter）、`deny_impostors=True`、`lookups_per_client=10` と `lookups_total=100`（1 分あたり。`None` で全体の上限なし）、`remember_verified=3600`、`remember_impostors=300`、`ipv6_prefix=64`。 |
| `HoneypotRule` | トラップファイルまたはトラップセット | `ban_seconds=86400`（`None` で永久）、`crawlers=()`、`ban_cross_site=False`。[ハニーポット](honeypot.md)を参照してください。 |
| `ProbeRule` | プローブカタログ | `ban_seconds=86400`、`ban_after=3`、`ban_window=600`、`crawlers=()`、`ban_cross_site=False`、`routes=None`。[スキャナープローブ](scanner-probes.md)を参照してください。 |
| `UserAgentRule` | | `deny=()`（プレーンテキストの断片、大文字と小文字を区別しない）、`deny_empty=False`。 |
| `HeaderRule` | | `deny=None`（ヘッダー名と断片の対応）、`require=()`（`Accept-Language` など、送信が必須のヘッダー）。 |
| `RdnsRule` | リゾルバー | `deny=()`（ドメイン）、`require_hostname=False`、`require_forward_match=False`。どのオプションも設定しなければ、何も照会しません。 |
| `FrequencyFilter` | カウンターストア、クロック | `per_second`、`per_minute`、`per_hour`、`per_day`。いずれもデフォルトは `None`（オフ）。`ipv6_prefix=64`。 |
| `CookieFilter` | カウンターストア、クロック | `name="ssjd"`、`value="1"`、`limit=5`、`window=3600`、`ipv6_prefix=64`。[JavaScript Cookie](javascript-cookie.md) を参照してください。 |
| `RefererFilter` | カウンターストア、クロック | `limit=10`、`window=3600`、`ipv6_prefix=64`。 |
| `MultiSessionFilter` | カウンターストア | `limit=5`、`window=3600`、`ipv6_prefix=64`。 |
| `SessionLimitFilter` | カウンターストア | `limit=1000`（オンラインの訪問者数）、`period=300`（最後のリクエストからの秒数）、`ipv6_prefix=64`。 |

そして、`Firewall` がパイプライン以外に受け取る引数は次のとおりです：

| 引数 | 役割 |
|---|---|
| `events` | ログと[アラート](alerts.md)のためのイベントディスパッチャー。`EventDispatcher` は最小限の実装です。 |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`：チャレンジを受けた訪問者を、CAPTCHA を解くまで BAN します。[BAN](how-it-works.md#bans) を参照してください。 |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`：ハニーポット、スキャナープローブ、独自のステージが要求する BAN を保存します。`counters` を渡さない場合は、`ban_after` を待たずに最初のリクエストで BAN します。 |
| `clock` | イベントの時刻に使うクロック。デフォルトは `SystemClock` です。 |

Shieldon のステージが意味をなす順序で、PHP パッケージのデフォルトの上限を使ったパイプライン全体の例です：

```python
from shieldon.dns.system_resolver import SystemResolver
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        TrustedBotRule(SystemResolver(), counters, clock),
        HoneypotRule(TrapFile("/var/lib/myapp/shieldon-honeypot.json")),
        ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
        UserAgentRule(deny=["Ahrefs", "MJ12bot", "SemrushBot", "DotBot"]),
        HeaderRule(require=["Accept"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
        CookieFilter(counters, clock),
        RefererFilter(counters, clock),
        MultiSessionFilter(counters),
        SessionLimitFilter(counters, limit=1000),
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

不要なステージは省いてください。リストにないステージにはコストがかかりません。各コンストラクターはオプションをチェックし、適合しないものには `ValueError`（または `TypeError`）を送出します。そのため、タイプミスがあればファイアウォールが知らないうちに弱まるのではなく、起動時にプロセスが停止します。

## 実行時設定 {#run-time-settings}

`SettingsSchema.defaults()` は、実行時に変更できる設定と、それぞれが受け付ける値を列挙します。キーは PHP パッケージの設定に準じています：

| キー | 内容 |
|---|---|
| `rules.ip.allow`、`rules.ip.deny`、`rules.ip.deny_all` | IP ルールのリスト。 |
| `rules.user_agent.*`、`rules.header.require`、`rules.rdns.*`、`rules.trusted_bots.deny_impostors` | その他のルールのオプション。 |
| `filters.frequency.per_second` ... `per_day`、`filters.cookie.*`、`filters.referer.*`、`filters.multi_session.*`、`filters.session_limit.*` | フィルターの上限とウィンドウ。 |
| `bans.temporary_seconds`、`bans.escalation.*` | 一時的な BAN の長さとエスカレーション。 |
| `honeypot.*`、`probes.*` | ハニーポットとスキャナープローブの BAN、グループ、パターン、例外。 |
| `captcha.driver`、`pages.show_reason`、`pages.contact_url`、`logs.retention_days`、`notifications.events` | CAPTCHA ドライバー名、ページのオプション、ログの保持期間、アラートのイベント。 |
| `pipeline.order`、`pipeline.enabled`、`pipeline.disabled` | ステージの順序とスイッチ。[ルールコンポーネント](rule-components.md)を参照してください。 |
| `edge.*` | [エッジファイアウォール](edge-firewalls.md)（認証情報を含む）。 |

Shieldon はこれらの値を保存してチェックします。値を読み取るのはステージを構築するあなたのコード（後述）なので、読み取らないキーは何も変えません。クラス、接続、ファイルを指定するものは意図的に静的なままにしています。設定がコードを読み込むことがあってはならないからです。保存された値は `SqlSettingsRepository` などの `SettingsRepository` に格納されます。

`Settings.resolve()` は、現在有効な設定を返します。静的な設定（ネストした dict）に保存された値を重ね、それぞれの型を付けてチェックしたものです。環境変数からの文字列はその型として読み取られます（"60" は 60、"false" は False）。適合しない値はスキップされるのではなく `InvalidSetting`（`key` で設定を示す `ValueError`）を送出するため、タイプミスによってファイアウォールが気づかないうちに弱まることはありません。

```python
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
static = {"filters": {"frequency": {"per_second": 5, "per_minute": 60}}}

settings = Settings.resolve(static, store.all(), schema)
per_minute = settings.nullable_integer("filters.frequency.per_minute")
```

ステージは現在有効な設定から構築してください。そうすれば、実行時に行った変更が次のリクエストから適用されます（後述）。

### 設定の変更 {#changing-a-setting}

設定の変更には `UpdateSettings` を使います。受け付けるのはスキーマにあるキーだけで、それぞれに型が付けられます。何かを書き込む前に、結果は静的な設定の上で解決されるため、次のリクエストを壊してしまうような値はここで拒否されます：

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=` は、何かを書き込む前に、有効になるはずの設定と変更されたキーを引数に呼び出されます。拒否するには `ValueError` を送出します（たとえば、キーを持っていない CAPTCHA ドライバーが指定された場合など）。
- イベントディスパッチャー（`events=`）を渡すと、変更のたびに `SettingsUpdated` をディスパッチします。
- 独自の設定は `schema.with_settings(...)` で追加できます。[拡張](extending.md#your-own-settings)を参照してください。

### 再起動なしで変更を適用する {#applying-changes-without-a-restart}

ミドルウェアは `Guard` の代わりに関数を受け取ることができ、リクエストごとに一度それを呼び出します（ASGI 版はワーカースレッド内で呼び出します）。その関数の中で現在有効な設定から Guard を構築して保持し、設定が変更されたら破棄します。`SettingsUpdated` は変更を行ったプロセスでのみディスパッチされるため、他のワーカーには時間制限によって追従させます：

```python
import threading
import time

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard


def build_guard(settings: Settings) -> Guard:
    """Your stages and Guard, from the settings in force."""
    pipeline = InspectionPipeline(
        [
            IpRule(allow=settings.strings("rules.ip.allow"), deny=settings.strings("rules.ip.deny")),
            RuleListRule(rules, clock),
            FrequencyFilter(
                counters,
                clock,
                per_second=settings.nullable_integer("filters.frequency.per_second"),
                per_minute=settings.nullable_integer("filters.frequency.per_minute"),
            ),
        ]
    )
    firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock))
    captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)

    return Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))


class CurrentGuard:
    """The Guard built from the settings in force, built again when they change."""

    def __init__(self, seconds: float = 30.0) -> None:
        self._seconds = seconds
        self._lock = threading.Lock()
        self._guard: Guard | None = None
        self._built = 0.0

    def __call__(self) -> Guard:
        with self._lock:
            if self._guard is None or time.monotonic() - self._built > self._seconds:
                self._guard = build_guard(Settings.resolve(static, store.all(), schema))
                self._built = time.monotonic()

            return self._guard

    def forget(self, event: SettingsUpdated) -> None:
        with self._lock:
            self._guard = None


current_guard = CurrentGuard()
events = EventDispatcher({SettingsUpdated: [current_guard.forget]})
update = UpdateSettings(store, schema, static, events)

app = AsgiMiddleware(app, current_guard)  # or WsgiMiddleware
```

ストア（データベース接続、カウンターストア）は `build_guard()` の外に置いて共有してください。再構築が必要なのはステージとその上限だけです。

### 認証情報 {#credentials}

エッジプロバイダーの認証情報（`edge.providers.cloudflare.api_token` など）も保存できるため、デプロイなしでエッジを設定できます。認証情報は平文ではなく、必ず封印（暗号化）された状態で保存されます。`UpdateSettings` に `SecretBox`（`secrets=`）、つまり独自の認証付き暗号の上に `seal(secret) -> str` と `open(sealed) -> str` を実装したオブジェクトを渡してください。渡さない場合、認証情報は拒否されます。標準ライブラリには認証付き暗号がないため、Shieldon は `SecretBox` を同梱していません。[cryptography](https://cryptography.io/) の `Fernet` や `AESGCM` など、信頼できるライブラリを使ってアプリケーション内で実装し、鍵はデータベースの外に保管してください。`settings.secret(key, box)` は保存された値を再び開いて `Secret` を返します。`Secret` の `repr()` が値を表示することはありません。開けない保存済みシークレット（鍵が変わった、または改ざんされた場合）は `UnreadableSecret` を送出します。このとき設定名は示されますが、値が示されることはありません。

## 訪問者に表示されるページ {#the-pages-visitors-see}

`Guard` は、ブロックページ（403 または 503）とチャレンジページ（403、誤答後は 422）を `DefaultPages` で描画します。これは外部リソースを使わないシンプルな英語のページです。次の 2 つの引数でページを変更できます：

- `pages`：`blocked(verdict)` と `challenge(form, styles, options)` を持つオブジェクトで、それぞれが完全な HTML ドキュメントを返します。サイトのスタイルと言語でページを描画するために使います。`styles` は CAPTCHA のスタイルシート（スライダーにはあります）で、`options.nonce` を付けて `<head>` 内の `<style>` に入れます。`DefaultPages(show_reason=True)` は、ブロックページに `minutely_limit` などの理由コードを追加します。
- `form_options`：訪問者と、その直前の回答が失敗したかどうかを受け取り、CAPTCHA の `FormOptions` を返す関数です。言語（`FormOptions("zh-TW")`）、ドライバーごとのテキスト（`"image.label"`、`"pow.working"`、`"noscript"` など）、そして Content-Security-Policy の nonce を指定します。nonce はドライバーが `<script>` と `<style>` に付与します。

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages


class SitePages:
    def blocked(self, verdict: Verdict) -> str:
        return "<!doctype html><title>Blocked</title><p>Your request was blocked.</p>"

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        nonce = f' nonce="{options.nonce}"' if options.nonce else ""
        style = f"<style{nonce}>{styles}</style>" if styles else ""
        return f"<!doctype html><title>Check</title>{style}<h1>One moment</h1>{form}"


def form_options(visitor: Visitor, retry: bool) -> FormOptions:
    language = "zh-TW" if (visitor.header("Accept-Language") or "").startswith("zh") else "en"
    return FormOptions(language, nonce=None, retry=retry)


guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=SitePages(), form_options=form_options)
debug_guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=DefaultPages(show_reason=True))
```

## 関連項目 {#see-also}

- [インストール](installation.md)。
- [BAN、許可、クリーンアップ](actions.md)：ルールと設定を変更するアクション。
- [拡張](extending.md#your-own-settings)：独自の設定。
