# インストール

[すべてのドキュメント](README.md)

このガイドでは、Python Web アプリケーションに Shieldon をインストールする手順を説明します。パッケージ、テーブル、ファイアウォール、ミドルウェア、プロキシの背後でのクライアントアドレス、そして定期的なクリーンアップを扱い、最後に Shieldon を更新した後に行うべきことを説明します。お使いのフレームワークでのミドルウェアについては、[ミドルウェアとフレームワーク](middleware.md)を参照してください。

## 動作要件 {#requirements}

- Python 3.12 以上。Shieldon には**実行時の依存関係がありません**。標準ライブラリのみを使用します（SQLite は `sqlite3`、HTTP は `urllib`、画像 CAPTCHA とスライダーパズルは小さな組み込みの PNG エンコーダーを使用します）。
- 保存されたルール、ログ、設定のためのデータベース：標準ライブラリに同梱されている SQLite、またはご自身でインストールした DB-API 2.0 ドライバー（PyMySQL、mysqlclient、MySQL Connector、MariaDB Connector、psycopg、psycopg2、pg8000）を介した MySQL、MariaDB、PostgreSQL。[ストレージ](storage.md)を参照してください。
- すべてのワーカーで共有するカウンターストア：データベース（`SqlCounterStore`）、または Redis などの独自のキャッシュ（`CacheCounterStore`）。
- WSGI（PEP 3333）または ASGI 3 に対応した任意のフレームワーク。フレームワークなしでも構いません。
- Google reCAPTCHA と Cloudflare Turnstile にはそれぞれのキーが必要です。セルフホスト型の 3 つの CAPTCHA に必要なのはシークレットだけです。[CAPTCHA ドライバー](captcha.md)を参照してください。

## パッケージのインストール {#install-the-package}

```bash
pip install shieldon
# or
uv add shieldon
```

## テーブルの作成 {#create-the-tables}

`SqlSchema(db).create()` は、まだ存在しないテーブルとインデックスを作成します。すべての文は冪等なので、デプロイのたびに実行しても安全です。アップグレード後に再度実行すると、新しいバージョンで追加されたものが作成されます：

```python
import sqlite3

from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_schema import SqlSchema

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()
```

テーブル名は `shieldon_rules`、`shieldon_logs` などです。`Database` の第 2 引数でプレフィックスを変更できます。これらは PHP パッケージと同じテーブルなので、Python アプリと PHP アプリで 1 つのデータベースを共有できます。

> **ミドルウェアをアプリの前段に置く前に、テーブルを作成してください**。保存されたルールはリクエストごとに読み取られます。テーブルが存在しない間、またデータベースがダウンしている間は、ミドルウェアを通過するリクエストはチェックされずに通過するのではなく、エラーで失敗します。つまり、ファイアウォールはフェイルクローズします。

## ファイアウォールの構築 {#build-the-firewall}

ストア、ステージ、`Firewall` は、プロセスの起動時に一度だけ、独自のモジュール（以下の例では `myapp/firewall.py`）で構築します：

```python
from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository

from myapp import config  # your own settings, outside the web root

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),  # e.g. ["127.0.0.1", "203.0.113.7"]
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

# A random secret of at least 16 bytes, kept out of your code.
captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)
resolve = ResolveChallenge(rules, pipeline)
guard = Guard(firewall, captcha=captcha, resolve=resolve)
```

ステージは列挙した順に実行され、最初に判定を下したステージが結果を決定します。全体の順序は[仕組み](how-it-works.md#the-inspection-pipeline)に、各ステージのオプションは[設定](configuration.md#the-stages)に記載しています。PHP パッケージとは異なり、デフォルトで有効になっているものはありません。上限を指定しない `FrequencyFilter` は何もカウントしないため、必要な上限を指定してください（5、60、1,000、5,000 が PHP パッケージのデフォルト値です）。

CAPTCHA のシークレットは `secrets.token_urlsafe(32)` で生成できます。設定ファイルまたは環境変数に保存し、すべてのサーバーで同じ値を使用してください。

## アプリケーションのラップ {#wrap-your-application}

ミドルウェアはアプリケーションの前段の一番外側に配置し、実際の処理を行うもの（セッション、認証、データベース）よりも先に実行されるようにします：

```python
from shieldon.middleware import AsgiMiddleware, WsgiMiddleware

asgi_app = AsgiMiddleware(asgi_app, guard)  # FastAPI, Starlette, Litestar, Quart, Django's ASGI handler...
wsgi_app = WsgiMiddleware(wsgi_app, guard)  # Flask, Django's WSGI handler, Pyramid, Bottle, Falcon...
```

各フレームワーク向けのレシピと、ブロックまたはチャレンジされた訪問者にミドルウェアが返す内容は、[ミドルウェアとフレームワーク](middleware.md)で説明しています。

## CDN やロードバランサーの背後での運用 {#behind-a-cdn-or-a-load-balancer}

CDN やロードバランサーの背後では、接続は訪問者ではなくプロキシから届きます。Shieldon に設定を伝えるまでは、すべての訪問者がプロキシのアドレスを持つことになります。全員が 1 組のカウンターを共有し、数分間混み合うだけで全員にチャレンジが表示され、BAN はプロキシに対して行われ、結果としてすべての訪問者が BAN されてしまいます。ミドルウェアをアプリの前段に置く前に、ミドルウェアに渡す `VisitorFactory` でこれを設定してください：

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

# Behind a load balancer or a reverse proxy of your own:
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# Behind an edge (Cloudflare, Amazon CloudFront, Google's load balancer, Azure Front Door):
asgi_app = AsgiMiddleware(asgi_app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

- **エッジの背後**では、`VisitorFactory.for_edge()` がエッジのヘッダーからクライアントのアドレスを読み取ります。ただし、接続がエッジの公開しているアドレス範囲から来た場合に限ります。エッジとアプリの間に独自のロードバランサーがある場合は、それも列挙してください（`proxies=[...]`）。[エッジの背後での実際のクライアント IP](edge-firewalls.md#the-real-client-ip-behind-an-edge) を参照してください。
- **独自のロードバランサーやリバースプロキシの背後**では、そのアドレスを `trusted_proxies` に列挙します。Shieldon は `X-Forwarded-For` を右からたどり、それらのアドレスを読み飛ばします。
- **Unix ソケット経由の nginx の背後**（`gunicorn --bind unix:...`、`uvicorn --uds ...`）では、サーバーにはクライアントのアドレスがまったく見えず、すべてのリクエストで `ValueError` が発生します。nginx にクライアントのアドレスを送らせ（`proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;`）、`VisitorFactory(trust_unix_socket=True)` を使用してください。ただし、プロキシ以外の何もソケットにアクセスできない場合に限ります。

## クリーンアップのスケジュール {#schedule-the-clean-up}

期限切れのルール、古いログ、期限切れのカウンターは、リクエスト時ではなく、スケジュールされたジョブで削除されます。1 台のサーバーで、たとえば cron から毎日実行してください：

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

pruned = PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()  # SqlCounterStore only: expired counters
```

[BAN、許可、クリーンアップ](actions.md#the-clean-up)を参照してください。

## Shieldon の更新後 {#after-updating-shieldon}

`pip install --upgrade shieldon` の後、新しいテーブルとインデックスのために `SqlSchema(db).create()` をもう一度実行し（またはデプロイ時に実行させ）、ワーカーを再起動してください。リリースごとの変更点は [CHANGELOG.md](../../../CHANGELOG.md) に記載されています。

## 関連項目 {#see-also}

- [仕組み](how-it-works.md)：ミドルウェアが各リクエストに対して何を行うか。
- [設定](configuration.md)：各ステージのオプション。
- [ストレージ](storage.md)：MySQL、MariaDB、PostgreSQL。
