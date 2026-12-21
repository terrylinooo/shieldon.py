# ハニーポット

[すべてのドキュメント](README.md)

スキャナーはサイトのスクリプトから API エンドポイントを抽出し、それらへアクセスを試みます。ハニーポットはスキャナーに見つけさせるためのおとりを用意します：ビルドされた JavaScript 内に隠された、決済・注文・アカウントのエンドポイントに見えるおとり URL であり、人がリクエストすることは決してありません。このページでは、おとりがリクエストされたときの動作、BAN せずに拒否だけ行うリクエスト、トラップのセットアップ方法、および運用を継続する方法について説明します。

![ハニーポット：TrapGenerator がおとりパスを shieldon-honeypot.json に書き出し、フロントエンドのビルドがそれらをビルド済み JavaScript に書き込みます。おとりをリクエストしたスキャナーはミドルウェアに到達して拒否され BAN されますが、他サイトから発生したブラウザーのリクエストはデフォルトで拒否のみ行われ BAN されません。](../../images/honeypot.svg)

## トラップの動作 {#what-a-trap-does}

トラップへのリクエストは、どの HTTP メソッドであっても拒否され、そのアドレスが `ban_seconds`（1 日間。`None` で永久 BAN となり、[エッジファイアウォール](edge-firewalls.md)にもプッシュされます。期限付きの BAN はアプリ内に留まります）のあいだ BAN されます。理由 `honeypot` が記録され、`honeypot_ban` として[アラート通知](alerts.md)されます。ステージは BAN を要求するだけなので、それを保存するには `Firewall` に `RequestedBans` を渡してください。

## BAN しないヒット {#hits-that-do-not-ban}

ハニーポットがあなた自身の訪問者に対して悪用されないよう、一部のヒットは BAN せずに拒否のみを行います：

- サイト自身のスクリプトによる fetch ではないブラウザーからのリクエスト：`Sec-Fetch-Site` が `same-origin`（または `none`）、`Sec-Fetch-Dest` が `empty`、`Sec-Fetch-Mode` が `cors`（または `same-origin`）であり、かつ `Sec-Purpose` がないリクエストのみが BAN されます。別サイト上の `<img>` がトラップを指している場合や、トラップへのリンク、ユーザーが投稿した HTML 内の `<a ping>` や `<link rel=prefetch>` で誰かが BAN されることはありません。これらのヘッダーを一切送らないリクエスト（スキャナー、スクリプト、コマンドラインクライアント）は、`Sec-Purpose`（プリフェッチやプリレンダー）を送らない限り BAN されます。

  これらのヘッダーはクライアント側の自己申告であるため、すべてのリクエストに `Sec-Fetch-Site: cross-site` を付与するスキャナーは BAN を免れます。トラップへの各リクエストは引き続き拒否されますが、そのアドレスがサイト全体から BAN されることはありません。それでも BAN したい場合は、`ban_cross_site=True` を渡してください：`Sec-Fetch-Site: cross-site` または `same-site` を名乗るリクエストも、他のヘッダーに関わらず BAN されるようになります。ただしその代償として、デフォルトで防いでいた攻撃が可能になります：訪問者が開いた任意のページにトラップを指す `<img>` を置かれると、その訪問者が BAN されてしまいます。もっとも、トラップはスクリプト内に隠されているため、ページがそれを見つけるにはあなたのバンドルを読み取る必要があります。[他サイト向けリクエストの BAN](cross-site-bans.md) を参照してください。
- 内部アドレス（ループバック、プライベート IP、CGNAT）。`VisitorFactory` が信頼していないプロキシの背後では、すべてのクライアントがプロキシのアドレスに見えるため、BAN すると全員が遮断されてしまいます。まずプロキシを信頼設定してください。[インストール](installation.md#behind-a-cdn-or-a-load-balancer)を参照してください。

## セットアップ {#setting-it-up}

1. トラップファイルを 1 度作成し、アプリと一緒にコミットします：

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   これにより、`/api/v2/payments/paypal/capture/8f3a1c` や `/billing/invoices/2210984/pdf` のようなパスが、それぞれの名前（`paymentsPaypalCapture`）とともに書き出されます。`allowed` はパスを使用してよいかどうかを判定します：アプリが応答するパスを拒否すれば、ジェネレーターは別のパスを生成します。

2. スキャナーが探し、どのページからも呼び出されない場所として、ビルド済み JavaScript にパスを配置します。ファイルはプレーンな JSON なので、ビルド時に読み込み、エンドポイントマップのようなバンドルがインポートするモジュールを書き出してください：

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   ページが読み込むスクリプトからこれをインポートし（バンドラーが削除しないよう参照もしてください）、スクリプトを読むスキャナーがエンドポイントと誤認するような文字列として配置します。このコードが呼び出されることはなく、何もリクエストしません。

3. `HoneypotRule` をパイプラインの IP ルールと保存済みルールより下に配置し、`Firewall` に `RequestedBans` を渡します：

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. トラップファイルを含めてデプロイします。ミドルウェアはすべてのリクエストを確認するため、ルート構成に関わらずトラップはステージに到達し、ルートを追加する必要はありません。[複数サーバー構成](several-servers.md)では、コードと同様に各デプロイでファイルを配布します。

## トラップの管理 {#managing-the-traps}

`TrapFile` はプロセスごとに 1 つ保持してください：ファイルを 1 度読み込み、ファイルが変わらない限りその内容を保持するため、リクエストあたりのコストは `stat()` 1 回です。`traps.problem()` はファイルが使用できない理由（存在しない、読み取れない、有効なトラップセットではない）を返します。`traps.load()` が例外を送出することはなく、トラップがなければステージは全員を通過させます。

トラップをローテーションするには、新しいファイルを書き出し、フロントエンドを再ビルドして両方を同時にデプロイしてください。ステージは次のリクエストで新しいファイルを読み込みます。リクエストは、大文字・小文字やメソッドに関わらず、クエリ文字列と末尾の `/` を除いた状態でトラップと照合されます。

## 順序における配置 {#where-it-sits-in-the-order}

`HoneypotRule` は IP ルール、保存済みルール、信頼されたクローラーよりも下に配置してください（そうでない場合は[順序チェック](rule-components.md#the-order-check)が警告します）：許可されたアドレスや、スクリプトをレンダリングして見つけた URL を辿る可能性がある信頼されたクローラーは、これによりハニーポットをスキップします。

クローラーのユーザーエージェント（渡した `crawlers` のいずれか）を名乗っているものの、信頼されたクローラーステージで検証できなかったクライアント（ルックアップ予算の枯渇や DNS 失敗による）は、最大 10 分間の BAN に留められます。そのステージが上にない場合はその主張を検証するものがないため、`crawlers` を空のままにしておけば、他のクライアントと同様に BAN されます。すでに一時的な BAN を受けている訪問者がトラップを踏んだ場合は、他のページと同様にチャレンジページが表示されます：BAN 判定は一時的な BAN の後に来るためです。自社の監視ツールやセキュリティスキャナーをサイトに向ける前には、あらかじめそれらを許可してください。

## 関連項目 {#see-also}

- [スキャナープローブ](scanner-probes.md)：通常の訪問者がアクセスしない URL に対して BAN を行うもう 1 つのステージ。
- [他サイト向けリクエストの BAN](cross-site-bans.md)。
