<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Build Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Latest Version"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Python Version"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT License"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <strong>日本語</strong> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Python 向けの Web アプリケーションファイアウォールです。あらゆるフレームワークで使える
ASGI・WSGI ミドルウェアを備えた、[Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core の移植版です。

Shieldon はアプリケーションより先にすべてのリクエストを検査します。不要な IP
アドレスやクローラーを拒否し、検索エンジンを DNS で検証し、各クライアントの閲覧速度や不審な挙動を計測して、スクリプトのような挙動を示すクライアントには
CAPTCHA を表示します。認証をクリアした訪問者はそのまま閲覧を続けられ、過剰なアクセスを繰り返すスクリプトは永久
BAN にできます。さらに永久 BAN を Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF
へプッシュすれば、そのクライアントはサーバーに到達する前に遮断されます。

必要なのは標準ライブラリだけです（SQLite は `sqlite3`、HTTP は
`urllib`、画像 CAPTCHA は小さな組み込み PNG エンコーダーを使用）。型付きで（`py.typed`、`mypy --strict`
でチェック済み）、Python 3.12、3.13、3.14 で行カバレッジ 100% のテストを行っています。PHP
パッケージの検出ルール、デフォルト値、保存テーブル、データ形式をそのまま引き継いでいるため、Python アプリと
PHP アプリで 1 つのデータベースを共有できます。

## 防御の仕組み

![Shieldon の防御レイヤー：リクエストはまずエッジファイアウォール（Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF）を通過して BAN 済みクライアントが遮断され、次に任意のサーバーファイアウォールで fail2ban が動作し、最後に Python アプリ内の ASGI または WSGI ミドルウェアに到達します。ミドルウェアのパイプラインは各リクエストを許可、拒否、CAPTCHA でチャレンジ、またはキュー待機させます。期限付きの BAN はアプリ内に留まり、永久 BAN と手動 BAN はエッジへプッシュされます。](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

すべてのリクエストはアプリ内のパイプラインの各ステージを通過します。ルールはリクエストの見た目から判定し、フィルターはクライアントの振る舞いから判定します。最初に判定を下したステージが結果を決めます：

| 判定 | 訪問者に返されるもの |
|---|---|
| allow | アプリケーション。 |
| deny | 403 ページ。 |
| challenge | CAPTCHA 付きの 403 ページ。解くと一時的な BAN が解除され、訪問者は元のページに戻されます。 |
| queue | サイトが混雑していることを伝える 503 ページ。 |

不審なクライアントには CAPTCHA と一時的な BAN が課され、それでもアクセスを続けるクライアントは永久
BAN にでき、永久 BAN はエッジファイアウォールへプッシュできます。エッジを前段に置かない単一サーバー構成では、代わりに
[fail2ban](https://terrylinooo.github.io/shieldon.py/ja/guide/fail2ban.html) を使ってサーバー自身のファイアウォールで遮断できます。詳しくは[動作の仕組み](https://terrylinooo.github.io/shieldon.py/ja/guide/how-it-works.html)をご覧ください。

## 主な機能

- **[ルール](https://terrylinooo.github.io/shieldon.py/ja/guide/how-it-works.html#rules)**：IP 許可/拒否リスト、保存された
  BAN、User-Agent、ヘッダー、逆引き DNS。
- **[信頼されたクローラー](https://terrylinooo.github.io/shieldon.py/ja/guide/how-it-works.html#rules)**：Google や Bing
  などを DNS で検証し、なりすましを拒否。
- **[振る舞いフィルター](https://terrylinooo.github.io/shieldon.py/ja/guide/how-it-works.html#filters)**：リクエスト頻度、[JavaScript Cookie](https://terrylinooo.github.io/shieldon.py/ja/guide/javascript-cookie.html)、リファラー、クライアントごとのセッション数、オンライン訪問者数。
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/ja/guide/captcha.html)**：サードパーティ不要の画像認証、Proof of Work、スライダーパズル、または
  reCAPTCHA や Turnstile。
- **[ハニーポット](https://terrylinooo.github.io/shieldon.py/ja/guide/honeypot.html)**：JavaScript
  内に隠されたおとり URL へアクセスしたスキャナーを BAN。
- **[スキャナープローブ](https://terrylinooo.github.io/shieldon.py/ja/guide/scanner-probes.html)**：`/.env`、`/wp-login.php`
  などスキャナーが試行するパスへのアクセスを拒否し、試行を続けるスキャナーを BAN。
- **[ルールコンポーネント](https://terrylinooo.github.io/shieldon.py/ja/guide/rule-components.html)**：実行時にステージの並べ替えや切り替えが可能（順序はオーダージャッジがチェック）。データからルールを構築することもできます。
- **[エッジファイアウォール](https://terrylinooo.github.io/shieldon.py/ja/guide/edge-firewalls.html)**：クラウド SDK
  なしで、永久 BAN を Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF へプッシュ。
- **[アラート](https://terrylinooo.github.io/shieldon.py/ja/guide/alerts.html)**：Slack、Discord、Telegram
  による通知（フラッド保護付き）。
- **[実行時の設定とアクション](https://terrylinooo.github.io/shieldon.py/ja/guide/actions.html)**：デプロイなしで
  BAN、BAN 解除、許可、クリーンアップ、制限値の変更が可能。
- **[ミドルウェア](https://terrylinooo.github.io/shieldon.py/ja/guide/middleware.html)**：ASGI と WSGI
  のミドルウェアを 1 つずつ提供し、Django、Flask、FastAPI、Starlette、Litestar、Quart、Falcon、Pyramid、Bottle、Sanic、aiohttp
  向けのレシピを用意。
- **[複数サーバー](https://terrylinooo.github.io/shieldon.py/ja/guide/several-servers.html)**：インストールした DB-API
  ドライバー経由で SQLite、MySQL、MariaDB、PostgreSQL を利用し、すべてのサーバーとワーカーで共有。

## インストール

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 以上が必要で、実行時の依存パッケージはありません。詳細は
[インストール](https://terrylinooo.github.io/shieldon.py/ja/guide/installation.html)を参照してください。

## クイックスタート

アプリケーションをミドルウェアでラップします。ASGI アプリ（FastAPI、Starlette、Litestar、Quart、Django
の ASGI ハンドラーなど）の場合：

```python
import sqlite3

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

from myapp import app, settings  # your ASGI application and its settings

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()  # creates what is missing; safe to run on every start

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=["127.0.0.1"]),
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

guard = Guard(
    firewall,
    # A random secret of at least 16 bytes, kept out of your code.
    captcha=ImageCaptcha(settings.CAPTCHA_SECRET, counters, clock),
    resolve=ResolveChallenge(rules, pipeline),
)

app = AsgiMiddleware(app, guard)
```

このパイプラインはコードに固定されています。管理パネルから実行時にステージの並べ替えや切り替え、コンポーネントの追加を行えるようにするには、代わりに設定からファイアウォールを構築してください（後述の「ストレージの選択」を参照）。

WSGI アプリ（Flask、Django の WSGI ハンドラー、Pyramid、Bottle、Falcon
など）の場合は、上の最後の行の代わりに `WsgiMiddleware` でラップします：

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

CDN やロードバランサーの背後で運用する場合は、事前に Shieldon へ設定を伝えてください。設定しないと、すべての訪問者がプロキシのアドレスとして認識され、プロキシ自体が
BAN されてしまいます：

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

クリーンアップ（期限切れのルール、古いログ、期限切れのカウンター）は 1
台のサーバーでスケジュール実行します。たとえば cron で毎日実行します：

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

セットアップ全体の手順は[インストール](https://terrylinooo.github.io/shieldon.py/ja/guide/installation.html)で解説しており、
[ミドルウェアとフレームワーク](https://terrylinooo.github.io/shieldon.py/ja/guide/middleware.html)には各フレームワーク向けのレシピがあります。

## ストレージの選択

各ストアをコードで 1 つずつ作る代わりに、PHP パッケージの `config/shieldon.php` と同じように、すべての保存先を設定で指定し、`shieldon.config.build()` にストア、ファイアウォールの構成要素、管理パネルのオプションを作らせることができます。クイックスタートのように各ストアを自分で作る方法も引き続き使えるので、設定でカバーされない部分にはそちらを使ってください。

| キー | 値 | 内容 |
| --- | --- | --- |
| `database.driver` | `memory`、`sqlite`、`mysql`、`pgsql` | ルール、ログ、設定、エッジの状態、そして管理パネルのアカウント、二要素認証ポリシー、レート制限、（デフォルトでは）セッションの保存先。`memory` はすべてをプロセス内に保持します。テストとデモ専用で、再起動すると何も残りません。ドライバーを指定しない場合は、`path` があれば `sqlite`、なければ `memory` になります。 |
| `database.path` | ファイル | SQLite ファイル。標準ライブラリの `sqlite3` で開きます。存在しない場合は所有者のみ読み取り可能な状態で作成されます。 |
| `database.connection` | 自分の接続 | DB-API 2.0 の接続、または接続を開く引数なしの関数。`mysql` と `pgsql` では必須です。`build()` はこの関数を一度だけ呼び出し、`Setup` が存在する間はその 1 本の接続を使い続けます。再接続は一切行わないため（たとえば MySQL の `wait_timeout` の後でも）、再接続やコネクションプーリングはアプリ側の責任です。接続の管理はあくまでアプリ側にあり、Shieldon が閉じることはありません。関数が開いた接続は `setup.database.connection` で参照できます。 |
| `database.prefix` | `shieldon_` | テーブルのプレフィックス。 |
| `counters.driver` | `database`、`cache`、`memory` | フィルターと CAPTCHA のカウンターの保存先。デフォルトは `database`（`memory` データベースの場合は `memory`）です。`database` は `database.driver` の保存先を意味するため、`memory` の場合はプロセス内になります。 |
| `counters.cache` | 自分のキャッシュ | `cache` ドライバー用の `Cache`（`shieldon.contracts.cache`）。Redis アダプターなど。 |
| `panel.sessions.driver`、`panel.sessions.cache` | `counters` と同じ | 管理パネルのセッションの保存先。 |
| `panel.secret_key`、`panel.path`、`panel.session_minutes`、`panel.secure_cookie`、`panel.cookie_name`、`panel.app_name`、`panel.locale`、`panel.logo_url` | | 管理パネルのオプション（`PanelOptions`。[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) を参照）。シークレットキーがない場合、管理パネルは提供されませんが、`shieldon` コマンドは引き続き動作します。 |

設定は `ShieldonConfig.from_mapping()`、`from_json()`、`from_file()`、`from_env()` で読み込みます。設定で指定されていない部分は、環境変数 `SHIELDON_DB_DRIVER`、`SHIELDON_DB_PATH`、`SHIELDON_DB_PREFIX`、`SHIELDON_COUNTERS_DRIVER`、`SHIELDON_PANEL_SESSIONS_DRIVER`、`SHIELDON_PANEL_PATH`、`SHIELDON_PANEL_SECRET_KEY`、`SHIELDON_PANEL_SESSION_MINUTES` で補われます。設定で指定したキーは環境変数より優先され、環境変数はデフォルト値より優先されます。ただし、環境変数が別のデータベースの半分だけを指定することはありません。設定で `database.path` を指定した場合は `SHIELDON_DB_DRIVER` は使われず、`database.connection` または `sqlite` 以外のドライバーを指定した場合は `SHIELDON_DB_PATH` は使われません。`from_mapping()` と `from_file()` はデフォルトでプロセスの環境変数を読み込みます。設定全体をコードで組み立てる場合（テストなど）は `env={}` を渡し、無関係な `SHIELDON_*` 変数が紛れ込まないようにします。誤りがあると `ConfigError` が発生し、問題のキーと、値の出どころとなった環境変数が示されます。たとえば `database.connection is required for driver mysql ... (database.driver from SHIELDON_DB_DRIVER)` のようになります。グローバルな状態は一切ありません。`build()` はすべてを保持する `Setup` を返すので、それをアプリにマウントします。

どのドライバーが適しているかは、ファイアウォールを共有するプロセスとサーバーの数で決まります：

| 構成 | データベース | カウンター | 管理パネルのセッション |
| --- | --- | --- | --- |
| 単一プロセス（テスト、デモ） | `memory` | `memory` | `memory` |
| 1 台のサーバー上の複数プロセス（`gunicorn -w 4`） | `sqlite`、`mysql`、`pgsql` | `database` | `database` |
| 複数サーバー | `mysql`、`pgsql` | `database`、または共有 Redis 上の `cache` | `database`、または共有 Redis 上の `cache` |

`memory` はプロセスごとです。`gunicorn -w 4` では各ワーカーが独自の BAN、カウンター、管理パネルのセッションを持つため、あるワーカーで BAN された訪問者も次のワーカーでは通されてしまいます。`sqlite` は 1 台のホスト上のファイルで、そのホストのプロセス間では共有できますが、他のサーバーからは使えません。`database` カウンターはアトミックです（1 回のカウントにつき SQL 文 1 つ）。`cache` カウンターは PHP パッケージと同じく読み取りと書き込みの 2 段階で処理するため、同時に届いた 2 つのリクエストでカウントが 1 つ失われることがあり、その場合フィルターの発動が少し遅れます。正確さではなく、データベースの負荷を減らすために選ぶものです。

SQLite ファイルの場合：

```python
from shieldon.config import ShieldonConfig, build
from shieldon.middleware import AsgiMiddleware

from myapp import app, settings  # your ASGI application and its settings

shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": "/var/lib/myapp/shieldon.sqlite"},
            "panel": {"secret_key": settings.SHIELDON_PANEL_KEY},
        }
    )
)
shieldon.migrate()  # creates the tables that are missing; safe on every start

app = AsgiMiddleware(app, shieldon.guard(), visitors=shieldon.visitors())
panel = shieldon.asgi_panel()  # Starlette / FastAPI: app.mount("/shieldon", panel)
```

`shieldon.guard()` は `shieldon.firewall()` に対するミドルウェアの `Guard` で、管理パネルの設定ページに保存された内容をリクエストごとに読み込みます。チャレンジを受けた訪問者を BAN する時間（`bans.temporary_seconds`）、使用する CAPTCHA（`captcha.driver`。`build(captchas={"image": ImageCaptcha(...), "pow": ...})` に渡したものから選択）、ブロックページに理由と連絡先リンクを表示するかどうか（`pages.*`）です。Cloudflare、CloudFront、Google のロードバランサー、Azure Front Door の背後で運用する場合は、`build(trusted_edge=TrustedEdge.CLOUDFLARE)` を指定します。すると `shieldon.visitors()` はエッジのヘッダーからクライアントのアドレスを読み取り、管理パネルのエッジファイアウォールページが保持するエッジの IP 範囲を信頼します（データベースに保存されるため、変更は 1 分以内にすべてのサーバーへ反映されます）。残りの処理は、次のジョブをスケジュール実行して読み込ませます：

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

（または独自のジョブから `shieldon.prune()` と `shieldon.sync_edge()` を呼び出します。）`edge.sync_on_change` が有効な場合、ファイアウォールが永久 BAN を行うとバックグラウンドでエッジ同期も開始されます。また `shieldon.ban_alerts(channels)` は `notifications.events` に指定したイベントについてアラートを送ります（その `listeners()` を、`build(events=...)` に渡す `EventDispatcher` に登録してください）。

`shieldon.firewall()` は PHP パッケージのデフォルトのステージ（IP ルール、保存されたルール、信頼されたクローラー、ハニーポット、スキャナープローブ、User-Agent とヘッダーのルール、頻度フィルター）を実行します。各ステージは現在有効な設定から構築され、管理パネルのルールコンポーネントページに保存された順序とオン/オフに従って動作します。そのページで作成したコンポーネントも含まれます。管理パネルで保存した変更は、再起動なしで次のリクエストから、データベースを共有するすべてのプロセスとサーバーで有効になります。ファイアウォールはリクエストごとに保存された設定を読み込み（クエリ 1 回でキャッシュなし。コンポーネントが 1 つでも有効なら、その行だけを対象にもう 1 回）、変更があったときだけステージを再構築します。

使用するステージは `stages` でデフォルトの順に指定します。指定できるのは、Shieldon が設定から構築する Shieldon 自身のステージの id（`"ip"`、`"rule_list"`、`"trusted_bots"`、`"honeypot"`、`"probes"`、`"user_agent"`、`"header"`、`"rdns"`、`"frequency"`、`"cookie"`、`"referer"`、`"multi_session"`、`"session_limit"`）、独自のステージクラス、または構築済みのステージです。指定しなかった Shieldon のステージも、オフの状態で管理パネルに表示されます。`factories` は id ごとにステージを構築します。ステージが有効なときだけ、`StageContext`（現在有効な設定、レイアウト、各ストア）から構築され、Shieldon 自身のステージの構築方法を置き換えることもできます：

```python
from shieldon.config import build
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.pipeline.stage_context import StageContext

from myapp.firewall import CountryRule  # a stage of your own (describe() gives "country")


def country(context: StageContext) -> CountryRule:
    return CountryRule(context.settings.strings("rules.ip.deny"))


shieldon = build(
    config,
    stages=["ip", "rule_list", "trusted_bots", "user_agent", CountryRule, "frequency"],
    factories={"country": country},
)
app = AsgiMiddleware(app, Guard(shieldon.firewall()))
```

手作業で構築した `InspectionPipeline` も引き続き使えます（`shieldon.firewall(pipeline)`、またはクイックスタートのように `Firewall(pipeline)`）。これは高度な用途向けで、ステージを渡されたとおりに実行するため、管理パネルに保存された順序とオン/オフは適用されません。管理パネルがそれを検知できるのは 1 つのケースだけです。最後の `shieldon.firewall(pipeline)` 呼び出しが管理パネルを提供するプロセス内で行われた場合、システムページに警告が表示されます（その後 `shieldon.firewall()` を呼び出すと消えます）。自分で構築した `Firewall(...)` や、別のプロセスやワーカーでの `shieldon.firewall(pipeline)` 呼び出しは検知できません。その場合、システムページは保存されたステージが構築でき、`shieldon.firewall()` がそれを実行するとだけ伝え、警告は表示しません。`shieldon.resolve_challenge()` は最後の `shieldon.firewall()` 呼び出しが実行するパイプラインのカウントをリセットします。`Firewall` を自分で構築する場合は、自分のパイプラインを渡してください（`resolve_challenge(pipeline)`）。

同じ設定を JSON ファイルから、または環境変数だけから読み込むこともできます：

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

アプリの接続で MySQL を使う場合（PostgreSQL なら `"pgsql"`）。Shieldon には依存パッケージがないため、ドライバーは自分で選びます（PyMySQL、mysqlclient、MySQL Connector、psycopg、psycopg2 など）。JSON には接続を書けないので、オブジェクトとして渡します：

```python
import pymysql

from shieldon.config import ShieldonConfig, build


def connect() -> pymysql.Connection:
    return pymysql.connect(
        host="db.internal",
        user="myapp",
        password=settings.DB_PASSWORD,
        database="myapp",
        charset="utf8mb4",
    )


config = ShieldonConfig.from_file(
    "/etc/myapp/shieldon.json",  # {"database": {"driver": "mysql"}, "panel": {...}}
    objects={"database.connection": connect},
)
shieldon = build(config)
```

カウンターと管理パネルのセッションを Redis に、残りをデータベースに置く場合。`Cache` のメソッドは 4 つだけなので、redis-py を使ったアダプターは数行で書けます：

```python
import json

import redis

from shieldon.config import ShieldonConfig, build


class RedisCache:
    def __init__(self, client: redis.Redis) -> None:
        self._client = client

    def get(self, key: str, default: object = None) -> object:
        value = self._client.get(key)
        return default if value is None else json.loads(value)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        return bool(self._client.set(key, json.dumps(value), ex=ttl))

    def delete(self, key: str) -> bool:
        self._client.delete(key)
        return True

    def has(self, key: str) -> bool:
        return bool(self._client.exists(key))


cache = RedisCache(redis.Redis(host="cache.internal"))
shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "mysql", "connection": connect},
            "counters": {"driver": "cache", "cache": cache},
            "panel": {
                "secret_key": settings.SHIELDON_PANEL_KEY,
                "sessions": {"driver": "cache", "cache": cache},
            },
        }
    )
)
```

`shieldon` コマンドも同じ設定を読み込みます（`--config FILE`、または環境変数）。`shieldon migrate --config /etc/myapp/shieldon.json` でテーブルを作成し、`shieldon admin create ada --config /etc/myapp/shieldon.json` で最初の Owner を作成します。コマンドからは MySQL や PostgreSQL の接続を開けないため、これらを使う場合はアプリが構築する設定を使って、独自のスクリプトから実行してください：

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## 管理パネル（プレビュー）

Shieldon の管理パネル（PHP パッケージの React フロントエンドをビルドして wheel に同梱しているため、Node は不要）は、独立した ASGI または WSGI アプリとして `/shieldon` 配下で動作します。このプレビューでは、サインイン（パスワード、二要素認証が有効な場合はさらに TOTP コードまたはリカバリーコード）、不透明な Cookie と CSRF トークンによるサーバー側セッション管理、重要な変更の前のパスワード再入力（sudo モード）、パスワードとコードの総当たり対策を備え、アカウントページ（パスワード、二要素認証、リカバリーコード）を提供します。そのほかのページも提供しています。ダッシュボード、ルール、ファイアウォールログ、監査ログ（専用の `panel_audit` テーブルに保存）、ユーザー、設定、ヘルスチェック付きのシステムページ、エッジファイアウォールのページ（各プロバイダーのテストとブロックリスト、エッジネットワークの IP 範囲）、ルールコンポーネントのページ（パイプライン、順序のチェック結果、リクエストテスター、プローブテスター）です。`shieldon.firewall()` が構築するファイアウォールは、ルールコンポーネントページに保存されたとおりにステージを実行するため、ダッシュボードとそのページに表示される内容がそのままファイアウォールの実行内容になります。パイプラインを渡されていない管理パネル（`PanelOptions(pipeline=...)`。`build()` が設定します）はそれを確認できず、システムページにもその旨が表示されます。各ページで行う変更（ルール、設定、ロゴ、ユーザーと二要素認証ポリシー、エッジのブロックリスト、IP 範囲と同期、パイプラインとコンポーネント）はすべて、ファイアウォールのストアに対する同じ Core のアクションを通るため、次のリクエストから、ストアを共有するすべてのプロセスで有効になります。REST API と MCP サーバーは、この移植版にはまだありません。ページの説明はこのパッケージ（その設定、`ShieldonConfig`、クラスやコマンド）についてのもので、移植元の PHP パッケージについてのものではありません。開発の各段階については [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) をご覧ください。

最初の Owner はコマンドラインから、アカウントを保存する SQLite ファイルに作成します（管理パネルにはサインアップページがありません）：

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

次に、管理パネルをアプリと並べてマウントします。設定（前述の「ストレージの選択」）から得た `shieldon.asgi_panel()` は、ファイアウォールのルール、ログ、設定を表示用に渡し、監査ログもデータベースに保存します：

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions
from shieldon.panel.stores import (
    PanelSchema,
    SqlAccountStore,
    SqlAuditLog,
    SqlLimitStore,
    SqlSessionStore,
    SqlTwoFactorPolicyStore,
)
from shieldon.storage.sql.database import Database

from myapp import settings  # your settings

panel_db = Database(sqlite3.connect("/var/lib/myapp/panel.sqlite", check_same_thread=False))
PanelSchema(panel_db).create()

panel = AsgiPanel(
    PanelOptions(
        secret_key=settings.SHIELDON_PANEL_KEY,  # 32 characters or more, kept secret
        accounts=SqlAccountStore(panel_db),
        sessions=SqlSessionStore(panel_db),
        limits=SqlLimitStore(panel_db),
        two_factor_policy=SqlTwoFactorPolicyStore(panel_db),
        audit=SqlAuditLog(panel_db),
        # The firewall's stores, the pages show: rules=, logs=, settings=, edge_state=,
        # and its pipeline (pipeline=setup.pipeline) so they show the stages it runs
    )
)
# Starlette / FastAPI: app.mount("/shieldon", panel)
```

`WsgiPanel` は WSGI 向けの同等品です。[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md) には、すべてのオプション、フロントエンドを PHP リポジトリからコピーしてビルドする方法、そして相違点がまとめられています。

## ドキュメント

完全なドキュメントは
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/ja/) にあります。

- **はじめに：** [インストール](https://terrylinooo.github.io/shieldon.py/ja/guide/installation.html)、
  [動作の仕組み](https://terrylinooo.github.io/shieldon.py/ja/guide/how-it-works.html)、
  [設定](https://terrylinooo.github.io/shieldon.py/ja/guide/configuration.html)、
  [ミドルウェアとフレームワーク](https://terrylinooo.github.io/shieldon.py/ja/guide/middleware.html)。
- **保護機能：** [ルールコンポーネント](https://terrylinooo.github.io/shieldon.py/ja/guide/rule-components.html)、
  [ハニーポット](https://terrylinooo.github.io/shieldon.py/ja/guide/honeypot.html)、
  [スキャナープローブ](https://terrylinooo.github.io/shieldon.py/ja/guide/scanner-probes.html)、
  [他サイト向けリクエストの BAN](https://terrylinooo.github.io/shieldon.py/ja/guide/cross-site-bans.html)、
  [JavaScript Cookie](https://terrylinooo.github.io/shieldon.py/ja/guide/javascript-cookie.html)、
  [CAPTCHA ドライバー](https://terrylinooo.github.io/shieldon.py/ja/guide/captcha.html)。
- **運用：** [BAN・許可・クリーンアップ](https://terrylinooo.github.io/shieldon.py/ja/guide/actions.html)、
  [ストレージ](https://terrylinooo.github.io/shieldon.py/ja/guide/storage.html)、
  [アラート](https://terrylinooo.github.io/shieldon.py/ja/guide/alerts.html)、
  [エッジファイアウォール](https://terrylinooo.github.io/shieldon.py/ja/guide/edge-firewalls.html)、
  [fail2ban によるサーバー側ブロック](https://terrylinooo.github.io/shieldon.py/ja/guide/fail2ban.html)、
  [複数サーバーでの運用](https://terrylinooo.github.io/shieldon.py/ja/guide/several-servers.html)、
  [既知の制限事項](https://terrylinooo.github.io/shieldon.py/ja/guide/known-limitations.html)。
- **拡張：** [拡張](https://terrylinooo.github.io/shieldon.py/ja/guide/extending.html)。
- **コントリビューター向け：** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md) では、この移植版が PHP
  のソースにどう従っているか、そして意図的な相違点をすべて説明しています。
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) にはリリースごとの変更点を記載しています。

## 開発

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## 他のプログラミング言語版

- **PHP**：[Shieldon](https://github.com/terrylinooo/shieldon)。Laravel とのファーストクラス統合を備えています（[ドキュメント](https://terrylinooo.github.io/shieldon/)）。
- **JavaScript**：[shieldon.js](https://github.com/terrylinooo/shieldon.js)。
- **Go**：[shieldon.go](https://github.com/terrylinooo/shieldon.go)。

## 著者

**Terry Lin** によって開発されました — [terryl.in](https://terryl.in) · [Blog (日本語)](https://terryl.in/ja/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com/ja/)

## ライセンス

MIT。[LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE) をご覧ください。
