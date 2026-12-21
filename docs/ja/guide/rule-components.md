# ルールコンポーネント

[すべてのドキュメント](README.md)

PHP 版パッケージでは、管理パネルの Rule components ページで検査ステージの並び替え、オン／オフの切り替え、コードを書かずに新しいコンポーネントを作成することができます。Python 版にはパネルがありませんが、そのページを支えるすべての部品が含まれているため、同じ機能を独自の管理者向けに提供することも、コードの中で管理することもできます。このページでは、順序がどこから決まるか、順序を評価する順序チェック、実行時の順序変更、データから構築するコンポーネント、およびパイプラインに対してリクエストを試行するドライランについて説明します。各ステージ自体の詳細は、[仕組み](how-it-works.md)をご覧ください。

## 順序の決まり方 {#where-the-order-comes-from}

最もシンプルなパイプラインは、`InspectionPipeline` に渡すリストです：ステージはその順序で実行され、含めなかったステージにはコストが一切かかりません。デプロイなしで順序を変更できるようにするには、代わりにパイプラインを `PipelineLayout` として記述します：設定したステージ、Shieldon 組み込みステージ（`BuiltinStages.CLASSES`）、およびコンポーネントに、次の 3 つの実行時設定に保存された内容を重ね合わせます：

- `pipeline.order`：デフォルトと異なる場合にのみ保存される順序。
- `pipeline.enabled` および `pipeline.disabled`：デフォルトに対してオンまたはオフに切り替えられたステージ。一度も切り替えていないステージは設定に従い続けます。

これらは、レイアウトを構成するたびに設定とマージされます：

- 何も保存されていない場合は、設定したステージがその順序で実行されます。設定に含まれていない Shieldon 組み込みステージも、デフォルト順序で直前にある組み込みステージの後ろにオフの状態で一覧に含まれます。コンポーネントは最初のフィルターの前に、オフの状態で配置されます。
- 保存された順序は維持されます。後から追加されたステージ（設定に追加されたクラスや新しいコンポーネント）は、デフォルト順序で直前にあるステージの後ろに配置されます。削除されたステージは除外され、`layout.unknown` に記載されます。
- `pipeline.disabled` にあるステージはオフ、`pipeline.enabled` にあるステージはオンになり、それ以外のステージは設定に含まれていればオンになります。

```python
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
settings = Settings.resolve({}, store.all(), schema)

# How each stage is built when it is switched on.
factories = {
    IpRule: lambda: IpRule(allow=config.IP_ALLOW),
    RuleListRule: lambda: RuleListRule(rules, clock),
    ProbeRule: lambda: ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
    UserAgentRule: lambda: UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
    FrequencyFilter: lambda: FrequencyFilter(counters, clock, per_second=5, per_minute=60),
}


def entry(stage_class: type) -> PipelineEntry:
    return PipelineEntry(stage_class.describe(), StageSource.BUILTIN, True, stage_class)


layout = PipelineLayout.arrange(
    [entry(stage_class) for stage_class in factories],  # configured, in this order
    [entry(stage_class) for stage_class in BuiltinStages.CLASSES],
    [],  # components, below
    settings.get("pipeline.order"),
    settings.strings("pipeline.enabled"),
    settings.strings("pipeline.disabled"),
)


def build(entry: PipelineEntry):
    if entry.component is not None:
        return ComponentStage(entry.component)
    return factories[entry.stage_class]()


pipeline = InspectionPipeline([build(entry) for entry in layout.enabled()])
```

構築されるのはオンになっているステージだけなので、オフのステージのコンストラクタが実行されることはなく、そのオプションに不備があってもリクエストが失敗することはありません。`layout.entries` には、オン・オフを問わずすべてのステージが説明（名前、判定内容、リクエストあたりのコスト）付きで一覧になっており、独自の管理ページで表示する内容としてそのまま使えます。独自ステージの `PipelineEntry` には、ソースとして `StageSource.APP` を指定してください。

## 順序チェック {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` は、オンになっているステージを順番に評価して検出結果を返します。`finding.is_error()` で、拒否すべきものかどうかがわかります。チェックの対象となるのは、自身の性質を宣言しているステージ（[`DescribedStage`](extending.md#describing-your-stage)）のみです。

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

ステージが宣言する性質に基づいて、どのステージにも適用されるルールがあります：

| 検出内容 | 種別 | 理由 |
|---|---|---|
| 許可（allow）できるステージがフィルターより下で実行される | Shieldon 組み込みステージはエラー、コンポーネントまたはアプリ独自ステージは警告 | 許可されるはずの訪問者が先にカウントされ、チャレンジを受ける可能性があります。コンポーネントの場合は意図的な構成（全員をカウントした上で API のみ Cookie チェックを通すなど）のこともあります。 |
| 拒否またはチャレンジを行う（フィルターではなく、許可もできない）ステージがフィルターより下で実行される | 警告 | リクエストが先にカウントされ、代わりにフィルターがチャレンジや BAN を行う可能性があります。 |
| 許可できない DNS ルックアップが、より低コストな拒否ステージより前に実行される | 警告 | 低コストなステージで拒否できるはずのリクエストで DNS ルックアップが発生します。 |
| すべてのステージがオフ | 警告 | すべてのリクエストが通過します。 |

その他のルールは、Shieldon 組み込みステージの ID に基づいて、管理者が期待する動作を保護します：

| 検出内容 | 種別 | 理由 |
|---|---|---|
| 保存済みルール（`rule_list`）が、IP ルールおよび許可できるステージ（次の行）以外のブロックするステージ（フィルター以外）より下で実行される | エラー | `AllowIp` で許可したアドレスがブロックされてしまう可能性があります。 |
| IP ルール以外の許可できるステージが、保存済みルールより上で実行される | 信頼されたクローラーはエラー、コンポーネントまたはアプリ独自ステージは警告 | 許可されたクライアントが手動 BAN や一時的な BAN を回避してしまいます。 |
| IP ルール（`ip`）が、保存済みルール以外のブロックするステージより下で実行される | エラー | IP 許可リストが優先されなくなります。 |
| 保存済みルールが IP ルールより上で実行される | 警告 | BAN が IP 許可リストより優先されてしまいます。 |
| 許可できるコンポーネントまたはアプリ独自ステージが、IP ルールより上で実行される | 警告 | 許可されたクライアントが IP 拒否リストを回避してしまいます。 |
| IP ルール、保存済みルール、BAN を要求するステージ以外の、ブロックする（フィルター以外）かつ許可できないステージが、信頼されたクローラーより上で実行される | 警告 | 一致した本物の検索エンジンが、検証される前にブロックされてしまいます。 |
| BAN を要求するステージ（ハニーポット、スキャナープローブ）が、IP ルールと保存済みルール以外の許可できるステージより上で実行される | 警告 | 信頼されたクローラーなど、そのステージが本来許可するはずの相手が代わりに BAN されてしまいます。 |
| 同時接続数上限が、頻度フィルターを上に置かずに実行される | 警告 | Cookie を捨てるボットがリクエストごとに接続枠を消費してしまいます。 |
| 一時的な BAN が有効な状態で保存済みルールがオフになっている | 警告 | BAN が保存されても何も作用しません。 |

したがって、[ハニーポット](honeypot.md#where-it-sits-in-the-order)と[スキャナープローブ](scanner-probes.md#hits-that-do-not-ban)は、IP ルール、保存済みルール、信頼されたクローラーよりも下に配置してください。

ファイアウォールを緩める警告（許可できるコンポーネントやアプリ独自ステージを保存済みルールや IP ルールより上に配置する、一時的な BAN が有効な状態で保存済みルールをオフにする、すべてのステージをオフにする）は、`finding.problem.needs_confirmation()` でそのことを示します：独自の管理ページでは、PHP 版のパネルと同様に、保存前にパスワードの再入力を求めるようにしてください。

## 実行時の順序変更 {#changing-the-order-at-run-time}

`ArrangePipeline` は新しい順序とスイッチを保存します：まず順序チェックが実行され、エラーのある順序は `PipelineRefused`（その `findings` に理由が含まれます）を送出し、何も保存されません。エラーがなければ、設定と異なる部分だけが [`UpdateSettings`](configuration.md#changing-a-setting) を通じて書き込まれるため、すべてのサーバーが次のリクエストからそれを読み込みます：

```python
from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.pipeline_refused import PipelineRefused

update = UpdateSettings(store, schema, {})
order = layout.ids()  # every stage id, once, in the new order
# Every stage to switch off: those off now, and the user agent rule.
disabled = [entry.id() for entry in layout.entries if not entry.enabled] + ["user_agent"]

try:
    layout, warnings = ArrangePipeline(update)(layout, order, disabled, temporary_bans=True)
except PipelineRefused as refused:
    print([finding.problem.value for finding in refused.findings])
```

`order` にはすべてのステージを 1 回ずつ、`disabled` には変更後にオフになるすべてのステージを指定します。`disabled` に含まれないステージはオンになります。

`layout.reset()` は何も保存されていない状態のレイアウトを返し、`layout.to_settings()` は独自のレイアウトに対して保存すべき値と削除すべきキーを返します。2 人が同時に保存すると、それぞれが単独ではチェックを通過してしまう可能性があります。独自の管理ページでそれが起こり得る場合は、変更の前後で独自のロックを保持してください。

## データから構築するコンポーネント {#components-built-from-data}

コンポーネントは、コードではなくデータから構築するステージです：名前、用途、1〜20 個の条件、リクエストがすべての条件を満たす必要があるか任意の条件でよいか、そして許可、拒否、チャレンジのいずれを行うかで構成されます。`ComponentStage` はパイプライン内の独自の位置で、`component:<id>` としてこれを実行します。条件では、パス（一致、前方一致、パターン一致）、メソッド、ヘッダー（送信されている、一致、含む）、ユーザーエージェント（含む、一致）、またはアドレス（IPv4 または IPv6 範囲内）を参照でき、否定にすることもできます。

```python
import json

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator

admin = Component(
    1,
    "Admin area",
    "Challenges the admin area from outside the office.",
    ComponentMatch.ALL,
    ComponentAction.CHALLENGE,
    [
        Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin"),
        Condition(ConditionField.IP, ConditionOperator.IN_RANGE, "203.0.113.0/24", negate=True),
    ],
)

# The same component, as stored: to_dict() and from_dict() are JSON-safe.
stored = json.dumps(admin.to_dict())
admin = Component.from_dict(json.loads(stored), id=1)

pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), ComponentStage(admin)]
)
```

`Component.from_dict()` はすべてを検証し、手動で編集された行など適合しないデータに対しては `InvalidComponent`（`field` で問題箇所を示す `ValueError`）を送出します。レイアウトに参加させるには、それぞれに `PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)` を与えてください。新しいコンポーネントはオフの状態で始まります。コンポーネントは `ComponentRepository` コントラクトを実装した独自のストアに保存してください（最大 100 件、`Component.MAX_COMPONENTS`）。

### パスのマッチング方法 {#how-a-path-is-matched}

- リクエストのパスは 1 回だけデコードされたうえで 2 通りの方法で解釈されます：1 つはルーターが一致判定する形式（`Visitor.router_path`：末尾の `/` を除去してからデコードするため、先頭の `//`、`.`、`..`、およびエンコードされた `/` が残る）、もう 1 つはそれらを解決した形式（`Visitor.normalized_path`）です。これにより `/%61dmin` と `/admin/` はどちらの形式でも `/admin` になりますが、`/x/../admin`、`//admin`、`/admin%2F` はルーターにとっては別のルートとなり、解決後は `/admin` になります。許可には両方の解釈での一致が必要となるため、安全側に倒れます。「前方一致」は空のセグメントを配下とみなさないため、`/webhooks//x` は `/webhooks` の配下とは判定されません。
- 拒否またはチャレンジを行うコンポーネントは、どちらかの解釈で条件が成立すれば一致するため、`/admin` に対する拒否は `/x/../admin` も引き続きブロックします。許可を行うコンポーネントは両方の解釈で条件が成立した場合にのみ一致するため、`/x/../webhooks` や `/webhooks/../admin` が `/webhooks` 用の許可を流用することはできません。否定されたパス条件も同じルールに従います。
- 条件のパスは解決済みの形式（デコード済みで、`//`、`.`、`..`、末尾の `/` を含まない）で記述します。
- 「一致」はパス全体を比較します。「前方一致」はセグメント境界で区切るため、`/webhooks` は `/webhooks` と `/webhooks/github` に一致しますが `/webhooksevil` には一致しません。パターンの `*` は `/` を含む任意の文字列に一致します。
- `GET` メソッドは `HEAD` にも一致します。どのフレームワークも `HEAD` を `GET` として応答するためです。

正規表現は使用しないため、条件によって処理が遅くなることはありません。パターンに含められる `*` は最大 8 個です。コンポーネントがブロックしたリクエストには、理由 `custom_rule` と、詳細としてコンポーネント名が記録されます。コンポーネントはクエリ文字列やリクエストボディを参照できません（`Visitor` はどちらも保持していないため）。条件で表現できない処理が必要な場合は、[独自のステージ](extending.md#your-own-stage)を作成してください。

## リクエストの試行 {#try-a-request}

`PipelineTrial` はサンプルリクエストをレイアウトに通し、どのステージがどの理由で判定を下すかを示します。メモリ内でチェックするステージ（IP、ユーザーエージェント、ヘッダーの各ルール、ハニーポット、スキャナープローブ、コンポーネント、およびそれを宣言している独自ステージ）のみが実行され、保存済みルール、信頼されたクローラー、逆引き DNS ルール、フィルターはスキップされます。そのため、試行によってカウントが増えたり、データが保存されたり、ルックアップが行われたりすることはありません。

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## 関連項目 {#see-also}

- [仕組み](how-it-works.md)：ステージとその判定。
- [拡張](extending.md)：レイアウトと順序チェックに参加する独自ステージ。
- [設定](configuration.md#run-time-settings)：レイアウトが読み込む設定。
