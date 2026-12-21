<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Build Status"></a>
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
  [他サイト宛てのリクエストを BAN](https://terrylinooo.github.io/shieldon.py/ja/guide/cross-site-bans.html)、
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
```

## 他のプログラミング言語版

- **PHP**：[Shieldon](https://github.com/terrylinooo/shieldon)。Laravel とのファーストクラス統合を備えています（[ドキュメント](https://terrylinooo.github.io/shieldon/)）。
- **JavaScript**：[shieldon.js](https://github.com/terrylinooo/shieldon.js)。
- **Go**：[shieldon.go](https://github.com/terrylinooo/shieldon.go)。

## 著者

**Terry Lin** によって開発されました — [terryl.in](https://terryl.in) · [Blog (日本語)](https://terryl.in/ja/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com/ja/)

## ライセンス

MIT。[LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE) をご覧ください。
