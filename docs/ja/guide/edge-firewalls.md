# エッジファイアウォール

[すべてのドキュメント](README.md)

ShieldonはどのクライアントをBANするかを判定し、エッジファイアウォール（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF）はそれらのクライアントがサーバーに到達する前に遮断できます。このページでは、プッシュされる内容と決してプッシュされない内容、同期のセットアップ、各プロバイダーの設定と制限、そしてエッジ背後での実クライアントIPアドレスの読み取り方について説明します。

- [プッシュされる内容](#what-is-pushed)
- [プッシュされない内容](#what-is-never-pushed)
- [同期の仕組み](#how-the-sync-works)
- [セットアップ](#setting-it-up)
- [プロバイダー](#providers)
- [エッジ背後の実クライアントIP](#the-real-client-ip-behind-an-edge)

## プッシュされる内容 {#what-is-pushed}

- **永久BANと手動BAN**：すべての手動BAN（有効期限の有無を問いません）、永久BANへ昇格した一時的なBAN、およびステージが要求した無期限のBAN（`ban_seconds=None` を指定した[ハニーポット](honeypot.md)や[スキャナープローブ](scanner-probes.md)によるもの）です。ステージが要求した有効期限付きのBANはプッシュされません。エッジのリストが頻繁に書き換わり、手動BANが上限を超えて押し出されるおそれがあるためです。
- **一時的なBANはアプリケーション側に留まります。** ファイアウォールはそうした訪問者にチャレンジを提示し、CAPTCHAを解くとBANが解除されます。エッジで遮断されたクライアントにはそれができません。
- **手動BANを優先し、次に新しいものから順に、上限件数までプッシュします**（`max_entries`、デフォルト1,000）。これにより、自動BANが手動BANの枠を奪うことはありません。上限を超えた古いBANはファイアウォール側に残り、引き続き拒否されます。上限値はプロバイダーの制限内に収めてください（各[プロバイダー](#providers)を参照）。

`DesiredBlocklist.pushes(rule)` で判定できます。保存されたルールが同期でプッシュされるものかどうかを返します。

## プッシュされない内容 {#what-is-never-pushed}

以下のいずれかとアドレスが重複するエントリは、決してプッシュされません。

- 特殊用途のアドレス範囲：プライベート、ループバック、リンクローカル、CGNAT、ドキュメント用、ベンチマーク用、マルチキャスト、および予約済みアドレス空間。
- `never_block`：サーバー自身のアドレス、ロードバランサー、オフィスなど、あなたが指定したアドレスや範囲。
- `allowed`：`IpRule` が使用するIP許可リスト。
- `TrustedBotRule` が検証したクローラー（その `is_verified` を `is_trusted_bot` として渡した場合）。

## 同期の仕組み {#how-the-sync-works}

各実行では、プロバイダーのリストを読み取り、そこにあるべきBANと比較して差分を適用します（削除を先に行います）。そのため、解除されたBANや期限切れのBANはリストから削除され、失敗した実行、プロバイダー側の障害、あるいは手動編集によるズレも次回の実行で正しく修正されます。Shieldonは自身が登録したもの以外をすべて削除するため、**Shieldon専用のリストを1つ用意し**、それを1つのWAFルールでブロックするようにしてください。クラウド事業者のSDKは不要です。すべてのプロバイダーとは標準ライブラリのHTTPクライアントで通信し、AWSのリクエストはSignature Version 4で署名し、Googleのサービスアカウントキーは組み込みのRSA署名器で処理します。この処理はリクエスト経路上では一切動作しないため、エッジ側の障害でサイトが遅くなることはありません。

## セットアップ {#setting-it-up}

アプリケーションと同じルールストアを使い、1台のサーバーでcronから同期を実行します（例えば5分ごと）。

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

- `EdgeProviders.from_settings()` は、設定がそろっているプロバイダーごとにプロバイダーを構築し、設定が空または欠けているものは除外します。設定されていても形式が不正なものは除外されて報告され（問題のあるキーを示す `InvalidEdgeSetting` が、`report` コーラブルまたは `shieldon.edge` ロガーに渡されます）、他のプロバイダーの同期は継続されます。各プロバイダーのキーは[プロバイダー](#providers)に記載しています。
- `run()` はプロバイダーを理由に例外を送出することはありません。各結果には何が変わったか（`added`、`removed`、`held`、`excluded`、`over_cap`）と、失敗時にはその理由（`error`、認証情報は伏せ字）が含まれます。`summary()` はそれを1行で返します。
- 1つのリストに対して同時に実行する同期は1つだけにしてください。2台のサーバーが同時に実行する可能性がある場合は、独自にロックを取得してください。
- 次回の実行を待たずにBANをエッジへ反映したい場合は、BANの後にも同期を実行してください。ただし、スレッドやタスクキューから実行し、決してリクエスト内では実行しないでください。

### 各実行の記録 {#keeping-each-run}

`SyncEdge` は同じ `EdgeSync` を実行し、各実行を `EdgeStateRepository`（`SqlEdgeStateRepository`）に記録します。独自のヘルスチェックや管理ページに利用できます。また `EdgeSynced` を発行します。

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

ドライランは何も変更せず、何も記録しません。実行時設定の `edge.drivers`、`edge.max_entries`、`edge.never_block`、`edge.dry_run`、`edge.skip_trusted_bots`、`edge.providers.<provider>.<field>`（以下のフィールド。認証情報は暗号化して保存されます。[設定](configuration.md#credentials)を参照）も同じ選択肢を保持しており、管理者に変更を任せたい場合に使えます。

## プロバイダー {#providers}

プロバイダー名は `cloudflare`、`aws`、`google`、`azure` です。各セクションでは最小権限でのセットアップ方法、`EdgeProviders.from_settings()` が読み取る設定、および `max_entries` を収めるべき制限値を説明します。

### Cloudflare {#cloudflare}

アカウントレベルの1つの **IP list** を用意し、クライアントを遮断したい各ゾーンの1つの **WAF custom rule** から参照します。

1. アカウント内にIPタイプのカスタムリストを作成します（Manage Account > Configurations > Lists）。例として `shieldon_bans` とします。Shieldonが登録したもの以外は同期時に削除されるため、他の用途には使用しないでください。
2. ゾーンにWAFカスタムルールを追加し、式を `ip.src in $shieldon_bans`、アクションを Block に設定します（[式でのリストの使用方法](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)）。
3. 対象アカウントに対する **Account Filter Lists Edit** 権限のみを持つAPIトークンを作成します。
4. `cloudflare_api_token`、`cloudflare_account_id`、`cloudflare_list_id` を設定します（IDはそれぞれ32文字の16進数です。リストIDはダッシュボード上のリストのURLで確認できます）。

制限（[カスタムリスト](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)）：

- IPリストにはIPv4のアドレスおよび /8 〜 /32 の範囲、IPv6のアドレスおよび /12 〜 /128 の範囲を指定できます。これより広い範囲は拒否されます。
- 全カスタムリスト合計のアイテム上限は、Free・Pro・Businessプランで10,000件、Enterpriseプランで500,000件です（Freeプランではカスタムリストは1つのみ）。`max_entries` は、契約プランの上限から他のリストが使用している件数を引いた値より小さく設定してください。
- 12時間あたり、アイテム変更は最大1,000,000件、アイテムを変更するAPIリクエストは最大30,000回までです。バッチごとに1リクエストが消費されますが、デフォルトのバッチサイズ1,000かつ5分間隔の実行であれば、どちらの上限にも近づきません。

### AWS WAF {#aws-waf}

`IPV4` 用と `IPV6` 用の2つの **IP sets**（1つのIP setは1つのアドレスバージョンのみを保持します）を用意し、Web ACLのBlockルール内のIP set参照ステートメントからそれぞれを参照します。1つのプロバイダーが両方を管理します。片方のセットしか指定しない場合、もう一方のバージョンのBANは非対応として除外されます。

1. Web ACLと同じリージョンに空のIP setを作成します（CloudFrontの場合は `us-east-1` でスコープ `CLOUDFRONT`）。例：`shieldon-v4`（IPv4）および `shieldon-v6`（IPv6）。他の用途には使用しないでください。
2. Web ACLにルールを追加します。各セットに対する「IP set」一致条件でアクションを Block にします（またはORステートメントで両方をまとめた1つのルールにします）。
3. 以下のポリシーのみを付与した同期用IAMアイデンティティを作成します（2つのARNは各IP setのページで確認できます）。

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

   `aws_scope` が `CLOUDFRONT` の場合、セットはグローバルになるため、ARNは `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...` となります。
4. `aws_access_key_id`、`aws_secret_access_key`、`aws_region`、`aws_ipv4_set_name` と `aws_ipv4_set_id`、`aws_ipv6_set_name` と `aws_ipv6_set_id`、および `aws_scope`（デフォルトは `REGIONAL`、または `CLOUDFRONT`）を設定します。一時的な認証情報を使う場合は `aws_session_token` も設定します。これには有効期限があるため、同期を実行する仕組み側で更新する必要があります。

商用リージョンおよびGovCloud（`us-gov-*`）リージョンに対応しています。中国（`cn-*`）および隔離リージョン（`*-iso*-*`）は `aws_region` の設定エラーとして拒否されます。アドレスはCIDR表記（`192.0.2.44/32`）で送信されます。

制限（[AWS WAF クォータ](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)）：IP setあたりCIDR表記で10,000アドレスまで（固定上限です。プロバイダーはそれ以上の書き込みを拒否するため、`max_entries` は各バージョン10,000以内に収めてください）。アカウントおよびリージョンあたりデフォルトで100個のIP setまで。アカウントおよびリージョンあたりUpdateアクションは毎秒1回、Getアクションは毎秒5回までですが、バッチサイズ10,000であれば1回の実行はこの制限内に十分収まります。

### Google Cloud Armor {#google-cloud-armor}

Cloud Armorのセキュリティポリシールール1つに指定できる範囲は10個までのため、BANは1つの拒否ルールから参照されるNetwork Securityの **address groups**（アドレスグループ）へ送信します。1つのグループは作成時にIPv4またはIPv6のいずれかに固定され、容量も作成時に決まるため、プロバイダーはIPバージョンごとに2つのグループを管理します（片方を省略することもできます）。アドレスグループには **Cloud Armor Enterprise** が必要であり、グローバルバックエンドセキュリティポリシーでのみ動作します。

1. Network Security API（`networksecurity.googleapis.com`）を有効にします。
2. グループを作成します。例：

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. バックエンドセキュリティポリシーに拒否ルールを追加し、式を `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)` とします。
4. サービスアカウントとそのJSONキーを作成し、プロジェクト上で `networksecurity.addressGroups.get`、`networksecurity.addressGroups.update`、`networksecurity.operations.get` のみを持つカスタムロールを付与します。事前定義ロールの「Compute ネットワーク管理者」でも動作しますが、必要以上に広い権限が付与されます。
5. `google_credentials`（JSONキーそのもの、または同期処理のみが読み取れるキーファイルのパス）、`google_ipv4_group` および／または `google_ipv6_group`、必要に応じて `google_project_id`（デフォルトはキー内の `project_id`）と `google_location`（`global`）を設定します。

制限（[割り当て](https://docs.cloud.google.com/armor/quotas)）：グループには作成時に設定した容量まで保持でき、その上限はIPv4で150,000範囲、IPv6で50,000範囲です。1回の呼び出しで変更できるのは最大でIPv4が50,000範囲、IPv6が20,000範囲です。`max_entries` はグループの容量内に保ってください。容量を超えるとGoogle側が変更を拒否し、結果にその旨が示されます。

### Azure WAF {#azure-waf}

**Front Door** または **Application Gateway** のWAFポリシーにおける、`IPMatch` 条件を持つカスタムルールを使用します。プロバイダーは `{prefix}1`、`{prefix}2`、...（デフォルトでは `ShieldonBans1`、...）という名前で、`azure_first_priority` から始まる優先度（デフォルトでは90〜99）のルールを管理し、ポリシー内の他のすべてのルールや設定は読み取ったそのままの状態で維持します。1つのルールが保持できるのは最大600範囲のため、BANは必要な数のルール（最大 `azure_max_rules`、デフォルト10個）に分割されます。

1. Front DoorエンドポイントまたはApplication Gatewayに関連付けられたWAFポリシーを作成（または選択）します。優先度 `azure_first_priority` から `azure_first_priority + azure_max_rules - 1` までは空けておいてください。別のルールがそのいずれかを使用している間、同期は実行を拒否します。
2. Entra IDでアプリを登録してクライアントシークレットを作成し、対象ポリシーに対してのみ、そのサービスプリンシパルに以下の権限を持つカスタムロールを付与します。
   - Front Door：`Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     および `/write`
   - Application Gateway：`Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     および `/write`
3. `azure_tenant_id`、`azure_client_id`、`azure_client_secret`、`azure_subscription_id`、`azure_resource_group`、`azure_policy_name`、`azure_policy_type`（デフォルトは `front_door`、または `application_gateway`）を設定し、必要に応じて `azure_rule_prefix`、`azure_first_priority`、`azure_max_rules`、`azure_values_per_rule`、`azure_match_variable`、`azure_ipv6`（後述）を設定します。

ルールが比較するアドレスについて：

- Front Doorには、Front Doorに接続してきたアドレスである `SocketAddr` と、元のクライアントアドレスである `RemoteAddr`（通常は `X-Forwarded-For` から取得され、クライアントが書き換え可能）があります。プロバイダーはデフォルトで、BANされたクライアントが変更できない `SocketAddr` を使用します。`azure_match_variable` はShieldonがクライアントIPを読み取るヘッダーと一致している必要があります。`SocketAddr` の場合は `X-Azure-SocketIP`（`VisitorFactory.for_edge(TrustedEdge.AZURE)` が読み取るもの）を読み取るようにし、決して `X-Azure-ClientIP` は読まないでください。一致していないと、Shieldonはクライアントが書いたアドレスをBANし、エッジルールは別のアドレスを比較することになります。`RemoteAddr` は、Front Doorの手前に信頼できるプロキシが存在し、Shieldonがそのプロキシから転送されたアドレスを読み取る場合にのみ設定してください。
- Application Gatewayのルールは接続元アドレスである `RemoteAddr` を比較し、その `IPMatch` はIPv4のみを受け付けます。そのためIPv6のBANは非対応として除外されます。
- Front Doorのリファレンスには `IPMatch` がIPv6を受け付けるかどうか明記されていないため、`azure_ipv6` が設定されていない限り、Front DoorでもIPv6のBANは除外されます。書き込みが拒否されるとIPv4のBANも止まってしまうため、設定する前にご利用のポリシーで試してください。

制限：どちらも1ポリシーあたり独自のルールと合わせて最大100個のカスタムルールまで。1カスタムルールあたり600 IP範囲まで（Front Door）、Application Gatewayでは1一致条件あたり540 IP範囲まで（CRS 3.2またはDRSの場合は600）。`azure_values_per_rule` のデフォルトはFront Doorで600、Application Gatewayで540（最大600）であり、Application Gatewayの優先度は1〜100の範囲です。プロバイダーは `azure_max_rules` x `azure_values_per_rule` 件（デフォルトで6,000件または5,400件）を超える書き込みを拒否するため、`max_entries` はその範囲内に収めてください。

## エッジ背後の実クライアントIP {#the-real-client-ip-behind-an-edge}

エッジの背後では、接続元はエッジになるため、すべてのBANがエッジのアドレスに対して発動してしまいます。`VisitorFactory.for_edge()` で訪問者を構築し、それをミドルウェアに渡してください。するとShieldonは、接続がエッジの公開IP範囲（またはエッジとサーバーの間にある自前のロードバランサーなど、`proxies` に指定したプロキシ）から来た場合にのみ、`X-Forwarded-For` を右から辿りながら、エッジのヘッダーからクライアントを読み取ります。エッジごとに送信するヘッダーが異なるため、一度に指定できるエッジは1つだけです。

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

| エッジ | ヘッダー | 信頼される範囲 |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | CloudflareのIP範囲 |
| `TrustedEdge.AWS` | `X-Forwarded-For` | CloudFrontのオリジン向けサーバー（`CLOUDFRONT_ORIGIN_FACING`） |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`（ロードバランサー自身のアドレスを除く） | `130.211.0.0/22`、`35.191.0.0/16`、`2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | `AzureFrontDoor.Backend` サービスタグ |

- Googleのロードバランサーは `X-Forwarded-For` に `client, load-balancer` を追記するため、ファクトリーはGoogleのIP範囲からのホップごとに1つ余分にエントリをスキップします（その場合にのみスキップします）。
- `X-Azure-SocketIP` はFront Doorの `SocketAddr` ルールが比較するアドレスです。クライアントが書き換え可能な `X-Azure-ClientIP` が読み取られることはありません。
- AWS Application Load Balancerには公開IP範囲がないため、そのサブネットを `proxies` に追加してください。CloudFrontとALBの背後に配置している場合、ファクトリーは両方を信頼します。
- IP範囲データは公開日とともにShieldonに同梱されており、リクエスト処理中に取得されることはありません。より新しいデータを使うには、週次ジョブでCloudflareまたはAWSのリスト（`EdgeRanges.SOURCES`）を取得し、`EdgeRanges.parse(edge, body)` で解析して `EdgeRanges.write(edge, ranges, updated, source, directory)` で保存します。Azureのサービスタグファイルは毎週場所が変わるため、手動でダウンロードします（`EdgeRanges.AZURE_DOWNLOAD`）。`EdgeRanges.load(edge, directory)` は同梱データよりもそのファイルを優先します。GoogleはIP範囲をドキュメント上の文章でのみ公開しているため、Shieldonのリリースに合わせて更新されます。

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

エッジのヘッダーが適用されるのはShieldon自身の `Visitor` のみです。アプリケーションの他の部分については、フレームワークのプロキシ処理も設定してください（Werkzeugの `ProxyFix`、Djangoの `SECURE_PROXY_SSL_HEADER`、Uvicornの `--forwarded-allow-ips`）。エッジとアプリケーションの間にロードバランサーを挟む構成については、[複数サーバーでの運用](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge)を参照してください。

## 関連項目 {#see-also}

- [fail2ban](fail2ban.md)：エッジを介さず直接アクセスされる単一サーバーでのブロック方法。
- [BAN、許可、クリーンアップ](actions.md)：プッシュされるBAN。
