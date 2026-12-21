# Shieldon for Python ドキュメント

Shieldon for Python は、あらゆる Python Web アプリケーション向けの Web アプリケーションファイアウォールで、ASGI と WSGI のミドルウェアを備えています。ここでは、そのインストール、設定、運用のためのガイドをまとめています。まずは[インストール](installation.md)と[仕組み](how-it-works.md)から読み始めてください。それ以外のページはどの順番で読んでも構いません。プロジェクトのトップページは [README](../../../README.md) です。

このパッケージは PHP パッケージである [Shieldon](https://github.com/terrylinooo/shieldon) 3.x Core を移植したもので、検出ルール、デフォルト値、保存されるテーブル、データ形式は同じです。PHP パッケージにある Laravel 関連のページ（管理パネル、REST API、MCP サーバー、Artisan コマンド）に相当するものは Python 版にはありません。こちらではファイアウォールをコードで組み込み、実行時の変更は[アクション](actions.md)と[実行時設定](configuration.md#run-time-settings)で行います。

## はじめに {#getting-started}

| ドキュメント | 内容 |
|---|---|
| [インストール](installation.md) | 動作要件、パッケージ、テーブル、ファイアウォールの構築、CDN やロードバランサーの背後でのクライアントアドレス、定期的なクリーンアップ、Shieldon の更新。 |
| [仕組み](how-it-works.md) | 用語、レイヤー、検査パイプライン、判定、ルール、フィルター、BAN。 |
| [設定](configuration.md) | 各ステージのオプション、実行時設定、訪問者に表示されるページ。 |
| [ミドルウェアとフレームワーク](middleware.md) | ASGI・WSGI ミドルウェアが返すレスポンスと、Django、Flask、FastAPI、Starlette、Litestar、Quart、Falcon、Pyramid、Bottle、Sanic、aiohttp 向けのレシピ。 |

## 保護機能 {#protection}

| ドキュメント | 内容 |
|---|---|
| [ルールコンポーネント](rule-components.md) | ステージの並び替えと切り替え、順序のチェック、データから構築するコンポーネント、リクエストの試行。 |
| [ハニーポット](honeypot.md) | JavaScript 内に隠したおとり URL で、それをリクエストした相手を BAN します。 |
| [スキャナープローブ](scanner-probes.md) | 脆弱性スキャナーが試行するパスを拒否し、試行を続ける相手を BAN します。 |
| [他サイト宛てのリクエストを BAN](cross-site-bans.md) | ブラウザーが他のサイトのために送信したリクエストがデフォルトで BAN されない理由と、BAN するためのスイッチ。 |
| [JavaScript Cookie](javascript-cookie.md) | JavaScript を実行しないクライアントへのチャレンジと、AJAX や API クライアントを動作させ続ける方法。 |
| [CAPTCHA ドライバー](captcha.md) | 画像、Proof of Work、スライダーパズル、reCAPTCHA、Turnstile：それぞれが何を証明し、どんなコストがかかるか。 |

## 運用 {#operations}

| ドキュメント | 内容 |
|---|---|
| [BAN、許可、クリーンアップ](actions.md) | コードからのアドレスの BAN と許可、期限切れデータの削除。 |
| [ストレージ](storage.md) | SQLite、MySQL、MariaDB、PostgreSQL 上の SQL ストア、カウンターストア、テーブル。 |
| [アラート](alerts.md) | Slack、Discord、Telegram への BAN アラートと、フラッド保護。 |
| [エッジファイアウォール](edge-firewalls.md) | 永久 BAN を Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF へプッシュする方法と、エッジの背後でのクライアントアドレスの読み取り。 |
| [fail2ban によるサーバー側ブロック](fail2ban.md) | 直接アクセスされる単一サーバーで、BAN されたアドレスを遮断する方法。 |
| [複数サーバーでの運用](several-servers.md) | どの状態がどこに保存され、すべてのサーバーで何を共有する必要があるか。 |
| [既知の制限事項](known-limitations.md) | 知っておくべきトレードオフ。 |

## 拡張 {#extending}

| ドキュメント | 内容 |
|---|---|
| [拡張](extending.md) | 独自のステージ、CAPTCHA ドライバー、ストア、設定。 |

## コントリビューター向け {#for-contributors}

[PORTING.md](../../../PORTING.md) では、この移植版が PHP のソースにどのように従っているかを説明し、意図的な相違点をすべて列挙しています。
[CHANGELOG.md](../../../CHANGELOG.md) にはリリースごとの変更点が記載されています。
