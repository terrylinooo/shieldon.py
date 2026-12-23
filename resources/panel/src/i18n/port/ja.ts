import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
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
  'ranges.manualList': '{edge} は毎週新しいアドレスで一覧を公開します。EdgeRanges.write() で更新するか、下で編集してください。',
  'components.how.config': '順番とオン・オフは static_settings が決めます。ここで保存した内容はステージごとにそれより優先され、「設定ファイルに戻す」で消せます。変更は次のリクエストから反映され、エラーのある順番は保存できません。',
  'components.fromConfig': 'ここで保存するまでは、static_settings の順番が使われます。',
  'components.resetConfirm': 'ここで保存した順番とオン・オフを消しますか？次のリクエストから static_settings が決めるようになります。',
  'components.resetDone': '検査パイプラインは次のリクエストから static_settings に従います。',
  'probes.intro': 'グループとそのパターンは Shieldon に同梱されています。static_settings で置き換え（probes.catalogue）や追加（probes.extra）ができます。グループのオフや、独自のパターンと例外の追加は上のオプションで設定してください。今後のリリースで増えたグループはオンになります。アプリのルートはパターンより優先されますが、シングルページアプリやすべてのパスを受けるルートはどのパスにも応答するので、実際に提供するパスは例外に入れてください。',
  'help.edge.providers.google.credentials': 'networksecurity.addressGroups.get、.update、networksecurity.operations.get だけを持つサービスアカウントの JSON キー。キーファイルのパスは static_settings でしか設定できません。',
};

export default port;
