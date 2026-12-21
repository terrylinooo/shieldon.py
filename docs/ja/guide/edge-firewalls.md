# エッジファイアウォール

[すべてのドキュメント](README.md)

Shieldon はどのクライアントを BAN するかを判定し、エッジファイアウォール（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF）はそれらのクライアントがサーバーに到達する前に遮断できます。このページでは、プッシュされる内容と決してプッシュされない内容、同期のセットアップ、各プロバイダーの設定と制限、そしてエッジ背後での実クライアント IP アドレスの読み取り方について説明します。

- [プッシュされる内容](#what-is-pushed)
- [プッシュされない内容](#what-is-never-pushed)
- [同期の仕組み](#how-the-sync-works)
- [セットアップ](#setting-it-up)
- [プロバイダー](#providers)
- [エッジ背後の実クライアント IP](#the-real-client-ip-behind-an-edge)

## プッシュされる内容 {#what-is-pushed}

- **永久 BAN と手動 BAN**：すべての手動 BAN（有効期限の有無を問いません）、永久 BAN へ昇格した一時的な BAN、およびステージが要求した無期限の BAN（`ban_seconds=None` を指定した[ハニーポット](honeypot.md)や[スキャナープローブ](scanner-probes.md)によるもの）です。ステージが要求した有効期限付きの BAN はプッシュされません。エッジのリストが頻繁に書き換わり、手動 BAN が上限を超えて押し出されるおそれがあるためです。
- **一時的な BAN はアプリケーション側に留まります。** ファイアウォールはそうした訪問者にチャレンジを提示し、CAPTCHA を解くと BAN が解除されます。エッジで遮断されたクライアントにはそれができません。
- **手動 BAN を優先し、次に新しいものから順に、上限件数までプッシュします**（`max_entries`、デフォルト 1,000）。これにより、自動 BAN が手動 BAN の枠を奪うことはありません。上限を超えた古い BAN はファイアウォール側に残り、引き続き拒否されます。上限値はプロバイダーの制限内に収めてください（各[プロバイダー](#providers)を参照）。

`DesiredBlocklist.pushes(rule)` で判定できます。保存されたルールが同期でプッシュされるものかどうかを返します。

## プッシュされない内容 {#what-is-never-pushed}

以下のいずれかとアドレスが重複するエントリは、決してプッシュされません。

- 特殊用途のアドレス範囲：プライベート、ループバック、リンクローカル、CGNAT、ドキュメント用、ベンチマーク用、マルチキャスト、および予約済みアドレス空間。
- `never_block`：サーバー自身のアドレス、ロードバランサー、オフィスなど、あなたが指定したアドレスや範囲。
- `allowed`：`IpRule` が使用する IP 許可リスト。
- `TrustedBotRule` が検証したクローラー（その `is_verified` を `is_trusted_bot` として渡した場合）。

## 同期の仕組み {#how-the-sync-works}

各実行では、プロバイダーのリストを読み取り、そこにあるべき BAN と比較して差分を適用します（削除を先に行います）。そのため、解除された BAN や期限切れの BAN はリストから削除され、失敗した実行、プロバイダー側の障害、あるいは手動編集によるズレも次回の実行で正しく修正されます。Shieldon は自身が登録したもの以外をすべて削除するため、**Shieldon 専用のリストを 1 つ用意し**、それを 1 つの WAF ルールでブロックするようにしてください。クラウド事業者の SDK は不要です。すべてのプロバイダーとは標準ライブラリの HTTP クライアントで通信し、AWS のリクエストは Signature Version 4 で署名し、Google のサービスアカウントキーは組み込みの RSA 署名器で処理します。この処理はリクエスト経路上では一切動作しないため、エッジ側の障害でサイトが遅くなることはありません。

## セットアップ {#setting-it-up}

アプリケーションと同じルールストアを使い、1 台のサーバーで cron から同期を実行します（例えば 5 分ごと）。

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
- `run()` はプロバイダーを理由に例外を送出することはありません。各結果には何が変わったか（`added`、`removed`、`held`、`excluded`、`over_cap`）と、失敗時にはその理由（`error`、認証情報は伏せ字）が含まれます。`summary()` はそれを 1 行で返します。
- 1 つのリストに対して同時に実行する同期は 1 つだけにしてください。2 台のサーバーが同時に実行する可能性がある場合は、独自にロックを取得してください。
- 次回の実行を待たずに BAN をエッジへ反映したい場合は、BAN の後にも同期を実行してください。ただし、スレッドやタスクキューから実行し、決してリクエスト内では実行しないでください。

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

アカウントレベルの 1 つの **IP list** を用意し、クライアントを遮断したい各ゾーンの 1 つの **WAF custom rule** から参照します。

1. アカウント内に IP タイプのカスタムリストを作成します（Manage Account > Configurations > Lists）。例として `shieldon_bans` とします。Shieldon が登録したもの以外は同期時に削除されるため、他の用途には使用しないでください。
2. ゾーンに WAF カスタムルールを追加し、式を `ip.src in $shieldon_bans`、アクションを Block に設定します（[式でのリストの使用方法](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)）。
3. 対象アカウントに対する **Account Filter Lists Edit** 権限のみを持つ API トークンを作成します。
4. `cloudflare_api_token`、`cloudflare_account_id`、`cloudflare_list_id` を設定します（ID はそれぞれ 32 文字の 16 進数です。リスト ID はダッシュボード上のリストの URL で確認できます）。

制限（[カスタムリスト](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)）：

- IP リストには IPv4 のアドレスおよび /8 〜 /32 の範囲、IPv6 のアドレスおよび /12 〜 /128 の範囲を指定できます。これより広い範囲は拒否されます。
- 全カスタムリスト合計のアイテム上限は、Free・Pro・Business プランで 10,000 件、Enterprise プランで 500,000 件です（Free プランではカスタムリストは 1 つのみ）。`max_entries` は、契約プランの上限から他のリストが使用している件数を引いた値より小さく設定してください。
- 12 時間あたり、アイテム変更は最大 1,000,000 件、アイテムを変更する API リクエストは最大 30,000 回までです。バッチごとに 1 リクエストが消費されますが、デフォルトのバッチサイズ 1,000 かつ 5 分間隔の実行であれば、どちらの上限にも近づきません。

### AWS WAF {#aws-waf}

`IPV4` 用と `IPV6` 用の 2 つの **IP sets**（1 つの IP set は 1 つのアドレスバージョンのみを保持します）を用意し、Web ACL の Block ルール内の IP set 参照ステートメントからそれぞれを参照します。1 つのプロバイダーが両方を管理します。片方のセットしか指定しない場合、もう一方のバージョンの BAN は非対応として除外されます。

1. Web ACL と同じリージョンに空の IP set を作成します（CloudFront の場合は `us-east-1` でスコープ `CLOUDFRONT`）。例：`shieldon-v4`（IPv4）および `shieldon-v6`（IPv6）。他の用途には使用しないでください。
2. Web ACL にルールを追加します。各セットに対する「IP set」一致条件でアクションを Block にします（または OR ステートメントで両方をまとめた 1 つのルールにします）。
3. 以下のポリシーのみを付与した同期用 IAM アイデンティティを作成します（2 つの ARN は各 IP set のページで確認できます）。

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

   `aws_scope` が `CLOUDFRONT` の場合、セットはグローバルになるため、ARN は `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...` となります。
4. `aws_access_key_id`、`aws_secret_access_key`、`aws_region`、`aws_ipv4_set_name` と `aws_ipv4_set_id`、`aws_ipv6_set_name` と `aws_ipv6_set_id`、および `aws_scope`（デフォルトは `REGIONAL`、または `CLOUDFRONT`）を設定します。一時的な認証情報を使う場合は `aws_session_token` も設定します。これには有効期限があるため、同期を実行する仕組み側で更新する必要があります。

商用リージョンおよび GovCloud（`us-gov-*`）リージョンに対応しています。中国（`cn-*`）および隔離リージョン（`*-iso*-*`）は `aws_region` の設定エラーとして拒否されます。アドレスは CIDR 表記（`192.0.2.44/32`）で送信されます。

制限（[AWS WAF クォータ](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)）：IP set あたり CIDR 表記で 10,000 アドレスまで（固定上限です。プロバイダーはそれ以上の書き込みを拒否するため、`max_entries` は各バージョン 10,000 以内に収めてください）。アカウントおよびリージョンあたりデフォルトで 100 個の IP set まで。アカウントおよびリージョンあたり Update アクションは毎秒 1 回、Get アクションは毎秒 5 回までですが、バッチサイズ 10,000 であれば 1 回の実行はこの制限内に十分収まります。

### Google Cloud Armor {#google-cloud-armor}

Cloud Armor のセキュリティポリシールール 1 つに指定できる範囲は 10 個までのため、BAN は 1 つの拒否ルールから参照される Network Security の **address groups**（アドレスグループ）へ送信します。1 つのグループは作成時に IPv4 または IPv6 のいずれかに固定され、容量も作成時に決まるため、プロバイダーは IP バージョンごとに 2 つのグループを管理します（片方を省略することもできます）。アドレスグループには **Cloud Armor Enterprise** が必要であり、グローバルバックエンドセキュリティポリシーでのみ動作します。

1. Network Security API（`networksecurity.googleapis.com`）を有効にします。
2. グループを作成します。例：

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. バックエンドセキュリティポリシーに拒否ルールを追加し、式を `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)` とします。
4. サービスアカウントとその JSON キーを作成し、プロジェクト上で `networksecurity.addressGroups.get`、`networksecurity.addressGroups.update`、`networksecurity.operations.get` のみを持つカスタムロールを付与します。事前定義ロールの「Compute ネットワーク管理者」でも動作しますが、必要以上に広い権限が付与されます。
5. `google_credentials`（JSON キーそのもの、または同期処理のみが読み取れるキーファイルのパス）、`google_ipv4_group` および／または `google_ipv6_group`、必要に応じて `google_project_id`（デフォルトはキー内の `project_id`）と `google_location`（`global`）を設定します。

制限（[割り当て](https://docs.cloud.google.com/armor/quotas)）：グループには作成時に設定した容量まで保持でき、その上限は IPv4 で 150,000 範囲、IPv6 で 50,000 範囲です。1 回の呼び出しで変更できるのは最大で IPv4 が 50,000 範囲、IPv6 が 20,000 範囲です。`max_entries` はグループの容量内に保ってください。容量を超えると Google 側が変更を拒否し、結果にその旨が示されます。

### Azure WAF {#azure-waf}

**Front Door** または **Application Gateway** の WAF ポリシーにおける、`IPMatch` 条件を持つカスタムルールを使用します。プロバイダーは `{prefix}1`、`{prefix}2`、...（デフォルトでは `ShieldonBans1`、...）という名前で、`azure_first_priority` から始まる優先度（デフォルトでは 90〜99）のルールを管理し、ポリシー内の他のすべてのルールや設定は読み取ったそのままの状態で維持します。1 つのルールが保持できるのは最大 600 範囲のため、BAN は必要な数のルール（最大 `azure_max_rules`、デフォルト 10 個）に分割されます。

1. Front Door エンドポイントまたは Application Gateway に関連付けられた WAF ポリシーを作成（または選択）します。優先度 `azure_first_priority` から `azure_first_priority + azure_max_rules - 1` までは空けておいてください。別のルールがそのいずれかを使用している間、同期は実行を拒否します。
2. Entra ID でアプリを登録してクライアントシークレットを作成し、対象ポリシーに対してのみ、そのサービスプリンシパルに以下の権限を持つカスタムロールを付与します。
   - Front Door：`Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     および `/write`
   - Application Gateway：`Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     および `/write`
3. `azure_tenant_id`、`azure_client_id`、`azure_client_secret`、`azure_subscription_id`、`azure_resource_group`、`azure_policy_name`、`azure_policy_type`（デフォルトは `front_door`、または `application_gateway`）を設定し、必要に応じて `azure_rule_prefix`、`azure_first_priority`、`azure_max_rules`、`azure_values_per_rule`、`azure_match_variable`、`azure_ipv6`（後述）を設定します。

ルールが比較するアドレスについて：

- Front Door には、Front Door に接続してきたアドレスである `SocketAddr` と、元のクライアントアドレスである `RemoteAddr`（通常は `X-Forwarded-For` から取得され、クライアントが書き換え可能）があります。プロバイダーはデフォルトで、BAN されたクライアントが変更できない `SocketAddr` を使用します。`azure_match_variable` は Shieldon がクライアント IP を読み取るヘッダーと一致している必要があります。`SocketAddr` の場合は `X-Azure-SocketIP`（`VisitorFactory.for_edge(TrustedEdge.AZURE)` が読み取るもの）を読み取るようにし、決して `X-Azure-ClientIP` は読まないでください。一致していないと、Shieldon はクライアントが書いたアドレスを BAN し、エッジルールは別のアドレスを比較することになります。`RemoteAddr` は、Front Door の手前に信頼できるプロキシが存在し、Shieldon がそのプロキシから転送されたアドレスを読み取る場合にのみ設定してください。
- Application Gateway のルールは接続元アドレスである `RemoteAddr` を比較し、その `IPMatch` は IPv4 のみを受け付けます。そのため IPv6 の BAN は非対応として除外されます。
- Front Door のリファレンスには `IPMatch` が IPv6 を受け付けるかどうか明記されていないため、`azure_ipv6` が設定されていない限り、Front Door でも IPv6 の BAN は除外されます。書き込みが拒否されると IPv4 の BAN も止まってしまうため、設定する前にご利用のポリシーで試してください。

制限：どちらも 1 ポリシーあたり独自のルールと合わせて最大 100 個のカスタムルールまで。1 カスタムルールあたり 600 IP 範囲まで（Front Door）、Application Gateway では 1 一致条件あたり 540 IP 範囲まで（CRS 3.2 または DRS の場合は 600）。`azure_values_per_rule` のデフォルトは Front Door で 600、Application Gateway で 540（最大 600）であり、Application Gateway の優先度は 1〜100 の範囲です。プロバイダーは `azure_max_rules` x `azure_values_per_rule` 件（デフォルトで 6,000 件または 5,400 件）を超える書き込みを拒否するため、`max_entries` はその範囲内に収めてください。

## エッジ背後の実クライアント IP {#the-real-client-ip-behind-an-edge}

エッジの背後では、接続元はエッジになるため、すべての BAN がエッジのアドレスに対して発動してしまいます。`VisitorFactory.for_edge()` で訪問者を構築し、それをミドルウェアに渡してください。すると Shieldon は、接続がエッジの公開 IP 範囲（またはエッジとサーバーの間にある自前のロードバランサーなど、`proxies` に指定したプロキシ）から来た場合にのみ、`X-Forwarded-For` を右から辿りながら、エッジのヘッダーからクライアントを読み取ります。エッジごとに送信するヘッダーが異なるため、一度に指定できるエッジは 1 つだけです。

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
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Cloudflare の IP 範囲 |
| `TrustedEdge.AWS` | `X-Forwarded-For` | CloudFront のオリジン向けサーバー（`CLOUDFRONT_ORIGIN_FACING`） |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`（ロードバランサー自身のアドレスを除く） | `130.211.0.0/22`、`35.191.0.0/16`、`2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | `AzureFrontDoor.Backend` サービスタグ |

- Google のロードバランサーは `X-Forwarded-For` に `client, load-balancer` を追記するため、ファクトリーは Google の IP 範囲からのホップごとに 1 つ余分にエントリをスキップします（その場合にのみスキップします）。
- `X-Azure-SocketIP` は Front Door の `SocketAddr` ルールが比較するアドレスです。クライアントが書き換え可能な `X-Azure-ClientIP` が読み取られることはありません。
- AWS Application Load Balancer には公開 IP 範囲がないため、そのサブネットを `proxies` に追加してください。CloudFront と ALB の背後に配置している場合、ファクトリーは両方を信頼します。
- IP 範囲データは公開日とともに Shieldon に同梱されており、リクエスト処理中に取得されることはありません。より新しいデータを使うには、週次ジョブで Cloudflare または AWS のリスト（`EdgeRanges.SOURCES`）を取得し、`EdgeRanges.parse(edge, body)` で解析して `EdgeRanges.write(edge, ranges, updated, source, directory)` で保存します。Azure のサービスタグファイルは毎週場所が変わるため、手動でダウンロードします（`EdgeRanges.AZURE_DOWNLOAD`）。`EdgeRanges.load(edge, directory)` は同梱データよりもそのファイルを優先します。Google は IP 範囲をドキュメント上の文章でのみ公開しているため、Shieldon のリリースに合わせて更新されます。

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

エッジのヘッダーが適用されるのは Shieldon 自身の `Visitor` のみです。アプリケーションの他の部分については、フレームワークのプロキシ処理も設定してください（Werkzeug の `ProxyFix`、Django の `SECURE_PROXY_SSL_HEADER`、Uvicorn の `--forwarded-allow-ips`）。エッジとアプリケーションの間にロードバランサーを挟む構成については、[複数サーバーでの運用](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge)を参照してください。

## 関連項目 {#see-also}

- [fail2ban](fail2ban.md)：エッジを介さず直接アクセスされる単一サーバーでのブロック方法。
- [BAN、許可、クリーンアップ](actions.md)：プッシュされる BAN。
