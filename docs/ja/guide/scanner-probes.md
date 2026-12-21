# スキャナープローブ

[すべてのドキュメント](README.md)

脆弱性スキャナーはどのサイトに対しても同じパスを試行します：`/.env`、`/.git/config`、`/wp-login.php`、`/phpmyadmin/`、`/backup.sql`、`/vendor/phpunit/.../eval-stdin.php`、あるいは Web シェルのファイル名などです。`ProbeRule` ステージはこれらのリクエストを拒否し、試行を続けるクライアントを BAN します。このページでは、BAN の仕組み、パスのカタログ、グループの選択とパターンの書き方、そしてアプリ自身のルートが常に優先される理由について説明します。

## 動作 {#what-it-does}

`ProbeRule` はプローブパスへのリクエストを HTTP メソッドに関わらず理由 `scan_probe` で拒否し、`ban_window` 秒以内に `ban_after` 回（デフォルトは 10 分以内に 3 回）そのようなリクエストを行ったクライアントを `ban_seconds`（1 日間。`None` で永久 BAN となり、[エッジファイアウォール](edge-firewalls.md)にもプッシュされます）のあいだ BAN します。いずれにしても各プローブは拒否されます。回数のしきい値は、古いリンクを 1 回辿ってしまっただけの人を BAN しないためのものであり、スキャナーは何十回も試行します。

- カウントは `RequestedBans` に渡したカウンターストアに保持されるため、ストアが共有されていれば複数サーバー間で共有されます。カウンターストアがない場合、`RequestedBans` は最初のプローブで BAN します。
- 現在のウィンドウと 1 つ前のウィンドウを合算するため、ウィンドウの境界に合わせて間隔を空けるスキャナーもカウントされます。
- 頻度フィルターと同様に、IPv6 クライアントはネットワーク単位（`ipv6_prefix`、デフォルトは /64）でカウントされ、カウントに引っかかった各アドレスが BAN されます。
- この BAN は `probe_ban` として[アラート通知](alerts.md)されます。プローブはどの公開サイトにとっても日常的な背景ノイズであるため、公開サイトではアラートの `kinds` から除外しておいてください。

ミドルウェアはすべてのリクエストを確認するため、ルート構成に関わらず、すべてのプローブがステージに到達します。

![スキャナープローブがファイアウォールに到達する流れ：ミドルウェアはルーターより先にすべてのリクエストを確認します。スキャナープローブステージはパスをカタログと照合し、アプリが応答するパス（AppRoutes）は通過させ、それ以外は 403 で拒否して scan_probe としてログに記録し、10 分以内に 3 回目のプローブがあった時点でそのアドレスを 1 日間 BAN します。](../../images/probes.svg)

## カタログ {#the-catalogue}

パスはグループに分けられており、`shieldon.probes.default_catalogue.DefaultCatalogue` で管理され、パッケージのアップデートとともに更新されます：

| グループ | 例 |
|---|---|
| `dotfiles` | 任意の階層における `.env`、`.env.*`、`.git/`、`.svn/`、`.aws/`、`.ssh/`、`.htpasswd`、`.DS_Store`、`.idea/` |
| `wordpress` | `wp-login.php`、`xmlrpc.php`、`wp-config*`、`wp-admin/`、`wp-includes/`、`wp-content/plugins/`（`wp-content/uploads` は対象外） |
| `db_admin` | 任意の階層における `phpmyadmin*/`、`adminer*.php`、およびルート直下の `/pma/`、`/adminer/` |
| `server_info` | `phpinfo.php`、`info.php`、`server-status` |
| `cms` | Drupal、Joomla、Magento、TYPO3、その他の CMS のパス |
| `frameworks` | `_ignition/`、`telescope/`、`horizon/`、`_debugbar/`、`vendor/phpunit/`、およびルート直下の `/actuator/` |
| `config_files` | `config.json`、`config.php.bak`、`web.config`、`docker-compose.yml`、`appsettings.json` |
| `backups` | `*.sql` とそのアーカイブ、`backup.zip`、`site.tar.gz` やその他のエディターによるコピー、およびルート直下の `/backup/`、`/backups/` |
| `webshells` | `shell*.php`、`c99.php`、`wso*.php`、`alfa*.php` |
| `devices` | ルーター、VPN ゲートウェイ、Exchange、Tomcat、WebLogic、Solr のパス |
| `php_files` | あらゆる `.php`、`.asp`、`.aspx`、`.jsp` の URL（デフォルトでオフ） |

一般的な単語のみのパターン（`backups`、`adminer`、`actuator`）はルート直下からのみ一致するため、`/settings/backups` のようなパスはそのまま利用できます。Python のサイトは `.php` ファイルを配信しないため、通常は `php_files` をオンにしても安全で、他のグループが名指ししていない PHP プローブもすべて捕捉できます。

## グループとパターンの選択 {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()` は、デフォルトでオフのグループ（`DefaultCatalogue.OFF`、つまり `php_files`）を除いた同梱グループを返します。代わりに除外したいグループ名を渡すこともできます。`ProbeCatalogue` は、試行する順序に並べたグループと例外を受け取ります。例外とはプローブとして扱わないパスで、Web サーバーがアプリを経由せずに配信しているパスや、以前配信していたパス（WordPress から移行したサイトで `/wp-content/...` への古いリンクが残っている場合など）が該当します。

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

カタログは起動時に 1 度だけ構築してください：その時点でパターンがコンパイルされます。`probes.find(path)` は、PHP 版のパネルが提供するテスターと同様に、どのパターンがパスに一致するかを返します。パスはステージが扱うのと同じ、デコードおよび解決済みの形式（`/%2eenv` ではなく `/.env`）で受け取ります。生のリクエストパスを調べる場合は、訪問者の `visitor.normalized_path` を渡してください。実行時設定の `probes.disabled_groups`、`probes.enabled_groups`、`probes.patterns`、`probes.exceptions` および BAN 関連のキーは同じ選択内容を保持するため、管理者に変更させたい場合に利用できます。[設定](configuration.md#run-time-settings)を参照してください。

## パターンの書き方 {#writing-a-pattern}

パターンは正規表現を使わず、カタログと同じ形式で記述します：

| パターン | 一致する対象 |
|---|---|
| `/wp-login.php` | ルートからのそのパス。 |
| `/wp-admin/` | 末尾の `/`：そのパスと配下のすべて。 |
| `/*.sql` | `*` は 1 つのセグメント内の任意の文字列を表します。 |
| `**/.env` | 先頭セグメントの `**` は任意の階層に一致します：`/.env`、`/api/.env`、`/django/core/.env` のいずれにも一致。 |

大文字・小文字は無視されます。すべてのパスに一致してしまうことがないよう、パターンには `*` と `/` 以外に最低 3 文字が必要で、`*` は最大 8 個までです。条件を満たさないパターンは `InvalidProbePattern` を送出します。比較されるパスはセグメント末尾のドットを保持しないため、パターンでもセグメントの末尾をドットにすることはできません。

パスはデコードおよび解決され、`\` を `/` とみなし、各セグメントは NUL バイトの位置で切り捨てられ、末尾のドットや空白を取り除いたうえで比較されます。したがって `/%2eenv`、`//.env`、`/x/../.env`、`/.ENV`、`/.env.` はすべて `/.env` として扱われます。

## アプリのルートが常に優先される {#a-route-of-your-app-always-wins}

パターンに一致していても、アプリが応答するパスは決してプローブとはみなされません：`/info.php` を配信しているアプリではそのページが維持されます。`ProbeRule` にはルートを `AppRoutes` として渡します。これは `answering(visitor)` という 1 つのメソッドを持ち、訪問者のパスに応答するルート、または `None` を返すオブジェクトです。`StaticAppRoutes` は、パターンとして記述したパスのリストを受け取ります：

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

あるいは、フレームワークのルーターに問い合わせることもできます。`AppRoutes` は例外を送出してはならず、あらゆるパスに応答するルート（`/<path:anything>` のようなキャッチオールやフォールバック）を数えてはいけません：そうしたルートを含めると、すべてのパスがアプリのものとみなされてしまいます。

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

ステージがルートを問い合わせるのはパターンに一致したパスについてだけなので、通常のリクエストでルーターが参照されることはありません。`routes` を渡さない場合は、例外だけがアプリのパスを示すことになります。

### SPA とキャッチオールルート {#single-page-apps-and-catch-all-routes}

シングルページアプリケーション（SPA）やキャッチオールルートは、すべてのパスを単一のハンドラーへ送るため、どのプローブパスも「アプリのもの」とはみなされず、ステージはハンドラーが実行される前にそれぞれ拒否します。フロントエンドがパターンに載っているパス（`/backups` ページや `/adminer` 画面など）をルーティングしている場合は、例外に追加するか、該当グループをオフにしてください。どのパターンがパスに一致するかは `probes.find()` で確認できます。

## BAN しないヒット {#hits-that-do-not-ban}

その他の挙動は[ハニーポット](honeypot.md#hits-that-do-not-ban)と同じです：

- 内部アドレスは拒否されますが、BAN はされません。
- 手動 BAN はそのまま維持されます。
- 検証されないまま信頼されたクローラーのユーザーエージェント（渡した `crawlers` のいずれか）を名乗るクライアントは、最大 10 分間の BAN に留められます。
- ブラウザーが別サイトのために送信したリクエスト（誰かのページ上の `<img>` が `/.env` を指している場合など）は拒否されますが、`ban_cross_site=True` を渡さない限り BAN はされません。このスイッチが何を捕捉し何を捕捉しないかは、[他サイト向けリクエストの BAN](cross-site-bans.md) をご覧ください。

このステージは IP ルール、保存済みルール、信頼されたクローラーよりも下に配置してください。自社のセキュリティスキャナーをサイトに向ける前には、あらかじめそれらを許可してください。アプリの前段でキャッシュされているページ（CDN や Web サーバーが配信する静的ファイル）は Python に到達しません。ドットファイルを拒否するルールのもとでの `/.git/config` のように、Web サーバー自身が応答するプローブも同様です。

## 関連項目 {#see-also}

- [ハニーポット](honeypot.md)。
- [他サイト向けリクエストの BAN](cross-site-bans.md)。
- [ルールコンポーネント](rule-components.md#try-a-request)：パイプラインに対するパスの試行。
