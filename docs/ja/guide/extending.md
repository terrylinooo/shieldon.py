# 拡張

[すべてのドキュメント](README.md)

Shieldon はいくつかの明確な拡張ポイントで拡張できるように作られています。このページでは、独自ステージの作成とその説明の定義、ステージからの BAN 要求、CAPTCHA ドライバーの追加、実行時設定の追加、およびストアの差し替えについて説明します。

## 独自のステージ {#your-own-stage}

ステージとは、`Verdict` または `None` を返す `inspect(visitor)` を持つ任意のオブジェクトです（`shieldon.inspection.stage.Stage` の契約）。パイプライン内の適切な位置に配置してください。訪問者ごとにカウントを行う場合は `reset(visitor)` メソッド（`Resettable`）も持たせ、CAPTCHA を解いたときにカウントがやり直されるようにしてください。判定結果には `Reason.CUSTOM_RULE` を指定し、詳細文にどのルールに一致したかを記載します。ログには両方が表示され、組み込みの理由は組み込みステージ用として保たれます。

```python
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class BlockWpLoginProbes:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.path.startswith("/wp-login.php"):
            return Verdict.deny(Reason.CUSTOM_RULE, "probe for WordPress")
        return None


pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BlockWpLoginProbes()]
)
```

次のステージに判断を委ねる場合は `None` を返します。どのステージも判定を下さなかった場合、パイプラインの結果は `Verdict.undecided_allow()` になり、そのアクションは `Action.ALLOW` です。判定のチェックには `is_allowed()` または `action` を使い、`Verdict.allow()` との比較は決して行わないでください。

ステージはすべてのリクエストで、そのリクエストのスレッド内で実行されます。処理は軽く保ち、遅い処理（データベース、DNS）はキャッシュの背後に置いてください。判断できないリクエストに対して例外を送出してはいけません。ファイアウォールはフェイルクローズで動作するため、例外を送出するステージはそのリクエストを失敗させます。

### ステージの説明を定義する {#describing-your-stage}

名前、説明、オプション、判定内容を与えるには、代わりに `DescribedStage` を継承します。クラスメソッド `describe()` はステージを構築せずに読み取られるため、オフになっているステージのコストはかかりません。id は保存された順序で参照される識別子（先頭が英小文字、続けて英小文字・数字・`_`・`.`・`-`、最大 64 文字）なので、公開後は変更しないでください。[順序チェック](rule-components.md#the-order-check)はステージの種別、判定、コストをもとにステージを評価します。

```python
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription


class BlockCountries(DescribedStage):
    def __init__(self, country_of, blocked: set[str]) -> None:
        self._country_of = country_of  # your GeoIP lookup: an address to a country code
        self._blocked = blocked

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="app.countries",
            name="Countries",
            description="Denies requests from the blocked countries. One GeoIP lookup in memory.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["app.countries."],
            translations={"zh_TW": {"name": "國家"}},
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        country = self._country_of(visitor.ip)
        if country in self._blocked:
            return Verdict.deny(Reason.CUSTOM_RULE, f"country {country}")
        return None


stage = BlockCountries(lambda ip: "XX", {"XX"})
```

`settings` には、このステージのオプションとなる実行時設定（[独自の設定](#your-own-settings)）のキープレフィックスを列挙します。独自の管理ページでステージの横に表示するためのものです。`StageCost.MEMORY` は、`PipelineTrial` がサンプルリクエストでこのステージを実行してよいことを示します。ステージがリクエストだけを読み取り、何も保持しない場合にのみ指定してください。

### BAN を要求する {#asking-for-a-ban}

ハニーポットやスキャナープローブと同様に、ステージはファイアウォールに訪問者の BAN を要求できます。`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))`（または `BanRequest.for_good()`）を返し、`bans=True` で説明を定義してください。これにより、訪問者を通過させるステージより上で実行されている場合に順序チェックが警告します。`BanRequest.for_seconds(3600).waiting_for(3, 600)` は、同じアドレスから 600 秒以内にそのようなリクエストが 3 回目に届くまで待ちます。回数は `RequestedBans` に渡したカウンターストアでカウントされます。内部アドレスが BAN されることはなく、手動 BAN が置き換えられることもありません。この BAN は `stage_ban` として[アラート](alerts.md)が送られ、無期限の BAN は[エッジファイアウォール](edge-firewalls.md)にプッシュされます。

```python
from shieldon.inspection.ban_request import BanRequest
from shieldon.rules.requested_bans import RequestedBans


class BanXmlRpc:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.normalized_path == "/xmlrpc.php" and visitor.method == "POST":
            ban = BanRequest.for_seconds(3600).waiting_for(3, 600)
            return Verdict.deny(Reason.CUSTOM_RULE, "xmlrpc", ban=ban)
        return None


firewall = Firewall(
    InspectionPipeline([IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BanXmlRpc()]),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

## 独自の CAPTCHA {#your-own-captcha}

ドライバーとは、チャレンジフォームに入れるフィールドの HTML を返す `form(visitor, options)` と、送信されたフィールドが正解かどうかを返す `verify(visitor, input)` を持つ任意のオブジェクトです（`CaptchaInterface` の契約）。フォームにスタイルシートが必要な場合は `HasStyles`（メソッドは `styles()` の 1 つだけ）を継承します。ミドルウェアがそれをチャレンジページの `<head>` に挿入します。他のドライバーと同様に `Guard` に渡してください。

```python
from collections.abc import Mapping

from shieldon.captcha.form_options import FormOptions


class QuestionCaptcha:
    """A question only a person who read the page could answer."""

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        label = options.text("question.label", "What is the name of this site?")
        return f'<label>{label} <input name="answer" required></label>'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return str(input.get("answer", "")).strip().lower() == "example"


guard = Guard(firewall, captcha=QuestionCaptcha(), resolve=ResolveChallenge(rules, pipeline))
```

実際のドライバーは、セルフホスト型のドライバーが署名付きトークンとカウンターストアで行っているように、答えを訪問者に結び付け、一度だけ使えるようにします。また、フォームに出力する内容はすべてエスケープしてください。

## 独自の設定 {#your-own-settings}

スキーマに設定を追加すると、独自のオプションを実行時に編集できるようになり、Shieldon の設定と同様に検証されます。

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

このスキーマを `Settings.resolve()` と `UpdateSettings` に渡してください。[実行時設定](configuration.md#run-time-settings)を参照してください。

## その他のストア {#other-stores}

すべてのストアは契約（`shieldon.contracts` 内の `typing.Protocol`）なので、独自のストアに基底クラスは必要ありません。

| 契約 | Shieldon の実装 | 保持する内容 |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`、`InMemoryRuleRepository` | BAN と許可。 |
| `LogRepository` | `SqlLogRepository`、`InMemoryLogRepository` | ブロックされたリクエスト。 |
| `SettingsRepository` | `SqlSettingsRepository`、`InMemorySettingsRepository` | 実行時設定。 |
| `EdgeStateRepository` | `SqlEdgeStateRepository`、`InMemoryEdgeStateRepository` | エッジ同期の実行記録。 |
| `CounterStore` | `SqlCounterStore`、`CacheCounterStore`、`InMemoryCounterStore` | カウンターとプール。 |
| `Cache` | なし（独自のキャッシュ上に実装してください。[ストレージ](storage.md#a-cache-of-your-own)を参照） | `CacheCounterStore` と `CachedResolver` が保持するもの。 |
| `ComponentRepository` | なし | [コンポーネント](rule-components.md#components-built-from-data)。 |
| `HostnameResolver` | `SystemResolver`、`CachedResolver` | DNS ルックアップ。 |
| `EventDispatcherInterface` | `EventDispatcher` | イベント：`dispatch(event)` を持つ任意のオブジェクト。 |

テストスイートは、Shieldon に同梱されているすべてのストアに対して同じ契約テストを実行します。独自のストアに対しても、パッケージのリポジトリから実行してください。

## 関連項目 {#see-also}

- [仕組み](how-it-works.md)：あなたのステージが加わるパイプライン。
- [ルールコンポーネント](rule-components.md)：順序チェックとドライラン。
- [PORTING.md](../../../PORTING.md)：Python 版が PHP のソースにどのように従っているか。
