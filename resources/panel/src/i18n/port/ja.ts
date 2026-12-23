import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
 */
const port: Partial<Messages> = {
  'edge.unreadable': '同期状態を読み取れません。「shieldon migrate」を実行してください。',
  'secret.hintConfig': 'コードで渡した設定（static_settings）の値で、ここには保存されていません。ここで入力した値は暗号化して保存され、二度と表示されません。',
  'logo.configured': 'panel.logo_url で設定',
  'system.intro': 'このインストールの設定と正常に動いているかを、設定ファイルを開いたりコマンドを実行したりせずに確認できます。閲覧専用で、このページから設定は変わりません。',
  'system.healthIntro': 'ヘルスチェックです。このページを開くたびに、外部ネットワークへの接続なしで実行されます。',
  'system.healthNetworkIntro': 'ネットワークを使うヘルスチェックです。各エッジファイアウォールにリストを問い合わせました。',
  'system.envVar': '環境変数：',
  'system.storageIntro': '短期間のカウンターはカウンターストア（counters.driver）に、ルール・ファイアウォールのログ・設定はデータベース（database.driver）に保存されます。カウンターをリセットしてもブロックは解除されません。',
  'system.storage.settings.what': '設定ページで変更した値。コードで渡した設定（static_settings）より優先されます。',
  'system.storage.status.per_request': 'このプロセスのみ',
  'system.storage.hint.per_request': 'このプロセスのメモリ（{driver}）に保存されます。プロセスが終了すると消え、ワーカープロセスごとに別々に保持されます。単一サーバーなら database.driver を sqlite に、複数サーバーなら mysql か pgsql に設定してください。',
  'system.row.php': 'Python',
  'system.row.laravel': 'サーバーインターフェース',
  'system.row.app_key': 'パネルの秘密鍵',
  'blocklist.keepBanNote': '以後 never_block は有効なリスト全体がデータベースに保存されるため、static_settings の変更はエッジファイアウォール画面で「設定ファイルの値を使う」を押すまで反映されません。',
  'ranges.manualList': '{edge} は毎週新しいアドレスで一覧を公開します。最新の一覧をダウンロードし、その範囲を下に追加してください。',
  'components.how.config': '既定の順番は build(stages=...) に渡したステージで決まり、それらのステージはオンで動きます（static_settings の pipeline.enabled と pipeline.disabled でオン・オフを変えることもできます）。ここで保存した内容はステージごとにそれより優先され、「設定ファイルに戻す」で消せます。変更は次のリクエストから反映され、エラーのある順番は保存できません。',
  'components.fromConfig': 'ここで保存するまでは、build(stages=...) に渡した順番が使われます。',
  'components.resetConfirm': 'ここで保存した順番とオン・オフを消しますか？次のリクエストから build(stages=...) に渡した順番に戻り、オン・オフはそのリストと static_settings に従います。',
  'components.resetDone': '検査パイプラインは次のリクエストから build(stages=...) に渡した順番に戻ります。',
  'probes.intro': 'グループとそのパターンは Shieldon に同梱されています。static_settings で置き換え（probes.catalogue）や追加（probes.extra）ができます。グループのオフや、独自のパターンと例外の追加は上のオプションで設定してください。今後のリリースで増えたグループはオンになります。アプリのルートはパターンより優先されますが、シングルページアプリやすべてのパスを受けるルートはどのパスにも応答するので、実際に提供するパスは例外に入れてください。',
  'help.edge.providers.google.credentials': 'networksecurity.addressGroups.get、.update、networksecurity.operations.get だけを持つサービスアカウントの JSON キー。キーファイルのパスは static_settings でしか設定できません。',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': '永久ブロックを Cloudflare、AWS WAF、Google Cloud Armor、Azure WAF に送ります。ここで保存した値は、次の同期から static_settings の値の代わりに使われます。「設定ファイルの値を使う」で元に戻せます。',
  'edgePage.proxyNone': 'なし：ミドルウェアに渡した VisitorFactory がクライアント IP を決めます。',
  'edgePage.proxyHint': 'ここではなくコードで設定します（build(trusted_edge=...)。その Setup.visitors() をミドルウェアに渡します）。誤った値にすると、すべての訪問者がエッジのアドレスになります。',
  'settings.intro': '変更は次のリクエストから反映されます。ここで変更した値は static_settings の値より優先されます。「設定ファイルの値を使う」で元に戻せます。',
  'components.stored': 'ここで保存され、コードの既定より優先されているもの：build(stages=...) の順番から動かした場合の順番と、「ここで設定」と表示されたオン・オフ。それ以外は設定ファイルに従います。',
  'stage.rule_list.description': '「ルール」ページとコードの BanIp・AllowIp で作った許可と禁止、および認証を求められた訪問者の一時的な禁止を適用します。許可されたアドレスは以降のコンポーネントを飛ばし、一時的に禁止されたアドレスは禁止が終わるか CAPTCHA を通過するまで認証を求められます。リクエストごとにデータベースを 1 回参照します。',
  'stage.honeypot.description': 'おとり URL にアクセスしたクライアントを、メソッドを問わずブロックします。おとり URL は TrapGenerator で作って TrapFile でファイルに書き出し、フロントエンドのビルド時にサイトのスクリプトへ埋め込みます。人がたどることはなく、スクリプトから URL を抜き出すスキャナーやボットだけがアクセスします。リクエストは拒否され、アドレスはブロックされます（既定は 1 日）。ブラウザーがほかのサイトのために送ったリクエスト（他人のページにある画像など）は、オンにしない限り拒否するだけでブロックしないため、既定ではおとり URL を埋め込んで訪問者をブロックさせることはできません。IP の許可リスト、保存したルール、信頼するクローラーより下に置いてください。それらが通した訪問者はここを通りません。確認できなかったクローラーを名乗るクライアントのブロックは最長 10 分です。おとりファイルができるまでは何もしません。メモリ上で確認します。',
  'stage.header.description': '次の 2 つの場合にリクエストを拒否します。static_settings の rules.header.deny で指定したヘッダーの値にリストの文字列のどれかが含まれる場合と、「必須のヘッダー」にあるヘッダーがない、または値が空白だけの場合です。ヘッダー名と文字列は大文字と小文字を区別しません。文字列は値のどこにあっても一致とみなし、正規表現ではなく普通の文字列として扱います。どちらのリストも初期状態では空なので、入力するまで何も拒否しません。メモリ内で照合します。',
  'stage.cookie.description': 'ブラウザーのスクリプトが設定する Cookie を持たずにページを要求し続けるクライアントに認証を求めます。レイアウトに CookieFilter.script() のスクリプトが必要で、ないと訪問者全員が数回のリクエストの後に認証を求められます。',
  'stage.multi_session.description': 'Cookie を捨てるボットのように、上限を超えてセッションを開くクライアントに認証を求めます。Shieldon のミドルウェアにセッション ID を読む関数（session_id）を渡す必要があり、1 つのアドレスを共有する人たちは上限も共有します。',
  'help.edge.sync_on_change': 'オフにすると、スケジュールした shieldon edge-sync だけが変更を送ります。',
  'system.storage.custom': 'Shieldon の代わりにアプリが渡した独自のストア：',
  'system.storage.hint.undefined': 'このストアまたは接続は設定（database.driver、counters.driver）で指定されていません。詳しくは下のヘルスチェックを参照してください。',
  'apiDocs.mcp.limit.never_block': 'サーバー自身のアドレス（edge.never_block）',
  'system.configCached': '設定（ShieldonConfig とその SHIELDON_ 環境変数）はプロセスの起動時に読み込まれるため、変更は再起動するまで反映されません。',
  'system.routesCached': '管理画面のルートはプロセスの起動時に決まるため、管理画面のオン／オフは再起動するまで反映されません。',
  'mcp.status.not_routed': 'Python 版では未対応',
  'mcp.disabledHint': 'Python 版にはまだ MCP サーバーがありません。今後のリリースで追加されます。',
  'mcp.notInstalledHint': 'Python 版にはまだ MCP サーバーがありません。今後のリリースで追加されます。',
  'mcp.notRoutedHint': 'Python 版にはまだ MCP サーバーがありません。今後のリリースで追加されます。',
  'mcp.install': 'MCP サーバー：Python 版では未対応',
  'system.hint.restNotRouted': 'Python 版はまだ REST API を提供していません。今後のリリースで追加されます。',
  'system.state.not_routed': 'Python 版では未対応',
  'system.state.auth_mode.gate': 'アプリのユーザー（Python 版では未対応）',
  'system.row.mcp_package': 'MCP サポートのインストール',
  'apiDocs.status.not_routed': 'Python 版では未対応',
  'apiDocs.disabledHint': 'Python 版はまだ REST API を提供していません。以下は提供開始後の内容です。',
  'apiDocs.notRoutedHint': 'Python 版はまだ REST API を提供していません。今後のリリースで追加されます。',
  'apiDocs.mcp.noSchemas': 'Python 版にはまだ MCP サーバーがないため、ツールはパラメーターなしで表示されます。',
};

export default port;
