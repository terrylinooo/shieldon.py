# CAPTCHA ドライバー

[すべてのドキュメント](README.md)

チャレンジを受けた訪問者には CAPTCHA を含むページが表示されます。CAPTCHA を解くと一時的な BAN が解除され、フィルターのカウントがリセットされるため、次のリクエストが通過するようになります。このページでは、各ドライバーの比較、セルフホスト型ドライバーによるトークンの保持方法、そして Proof of Work およびスライダーパズルの詳細（それぞれ何を証明し、何を防げないか、どの程度のコストがかかるか）を説明します。

## ドライバーの選択 {#choosing-a-driver}

チャレンジを受けた訪問者に解かせるドライバーを、回答を検証する `ResolveChallenge` とともに `Guard` に渡します。

| ドライバー | 訪問者の操作 | サードパーティ |
|---|---|---|
| `ImageCaptcha` | 画像に表示された文字を入力します。 | なし。 |
| `ProofOfWorkCaptcha` | 操作不要。ブラウザーがしばらく計算を実行し、自動でフォームを送信します。 | なし。 |
| `SliderCaptcha` | 画像の欠損箇所にパズルピースをドラッグします（または矢印キーで移動します）。 | なし。 |
| `ReCaptcha`、`ReCaptchaV3` | Google のチェックボックスにチェックを入れるか、操作不要です（v3 はバックグラウンドでスコアを判定します）。 | Google。 |
| `Turnstile` | 通常は操作不要で、Cloudflare が判定します。 | Cloudflare。 |

```python
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

secret = config.CAPTCHA_SECRET  # at least 16 bytes: secrets.token_urlsafe(32)

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")

# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
poster = UrllibFormPoster(UrllibClient(timeout=5))
captcha = ReCaptcha(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY)
captcha = ReCaptchaV3(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY, min_score=0.5)
captcha = Turnstile(poster, config.TURNSTILE_SITE_KEY, config.TURNSTILE_SECRET_KEY)

guard = Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
```

- 画像ドライバーとスライダードライバーは、標準ライブラリだけで書かれた小さな PNG エンコーダーで画像を描画します。追加でインストールするものはありません。
- `ReCaptchaV3` では、スコアが `min_score`（0.5）未満となった訪問者にはフォールバック用のパズルが用意されていないため、BAN が期限切れになるまで「チェックに失敗しました」という表示が出続けます。そのため、人間が確実に到達できなければならないページではこれのみに頼らないでください。
- プロバイダーのスクリプトは、あなたのサイトの Content-Security-Policy で許可されている必要があります。`Guard(form_options=...)` が返す `FormOptions` に nonce を渡してください（[設定](configuration.md#the-pages-visitors-see)を参照）。
- 独自のドライバーを追加する方法については、[拡張](extending.md#your-own-captcha)を参照してください。

## チャレンジフォーム {#the-challenge-form}

ミドルウェアのフォームは `/shieldon/challenge`（アプリのマウントポイント配下。`Guard(challenge_path=...)` で変更できます）に POST 送信され、戻り先のページはフィールド `return` に含まれます。解答に成功するとそのページへリダイレクトされます。PHP 版パッケージのチャレンジルートと同様に、ミドルウェアはこの POST を検査せずに自ら応答します。そのため、回答が訪問者に不利にカウントされること（フィルターやエスカレーションによるもの）はなく、ブロックされた訪問としてログに記録されることもありません。セッションや CSRF トークンも不要です。この処理はリクエスト元の IP アドレスに対してのみ、しかも CAPTCHA が解かれた後にのみ作用するためです。

回答 1 件ごとにサーバー側で 1 回の検証コストがかかります。セルフホスト型ドライバーのトークンは 1 回の試行にのみ有効であり、スライダーの誤答回数制限（後述）により、数回誤答したクライアントは足止めされます。PHP 版パッケージはチャレンジルートを 1 分間に 10 回までにスロットルしていますが、ミドルウェアではそれができません。クライアントが回答できる頻度そのものに上限を設けるには、プロキシでチャレンジパスへの POST リクエストにレート制限をかけてください（たとえば nginx の `limit_req`）。

## セルフホスト型トークン {#self-hosted-tokens}

3 種類のセルフホスト型ドライバーはセッションを使用しません。フォームには訪問者の IP アドレスに紐づけられたトークンが含まれ、1 回の試行のみ有効で、使用されるとカウンターストアで使用済みとして記録されます。このトークンは、ドライバーに渡した `secret`（16 バイト以上、サーバー上で保管）で署名されます。複数サーバーで運用する場合は、各サーバーで同じシークレットと同じカウンターストアを共有する必要があります。詳しくは[複数サーバーでの運用](several-servers.md)を参照してください。

## Proof of Work {#proof-of-work}

Proof of Work（`ProofOfWorkCaptcha`）は [ALTCHA](https://altcha.org/) と同様の仕組みを採用しています。ページがランダムなソルトと秘密の数値の SHA-256 ハッシュを公開し、ブラウザー上のスクリプトがその数値が見つかるまで数値を試してフォームを送信します。サーバーは 1 回のハッシュ計算で回答を検証します。スクリプトは HTTP ページを含むすべてのページにインラインで埋め込まれ、外部ファイル、Cookie、トラッキングは一切使用しません。

- この方式が証明するのは「クライアントが JavaScript を実行できること」であり、CPU 負荷をかけること自体が目的ではありません。スクリプトによるソルバー（ネイティブコードで同じ探索を行うもの）であれば、トークン 1 つあたり数ミリ秒のコストで解くことができ、解けばチャレンジが解除されてフィルターのカウントもリセットされます。そのため、そうしたクライアントを抑止できるのは回答に対するレート制限だけであり、エスカレーションでも捕捉できません。スクレイパーを防ぐには、`ImageCaptcha`、`Turnstile`、または `ReCaptcha` を使用してください。
- `max_number` で難易度（ブラウザーが試行する最大の数値、1,000〜10,000,000）を設定します。デフォルトの 250,000 における最悪ケースの所要時間は、デスクトップ版 Chrome で約 0.3 秒、ミドルレンジのスマートフォンで 1〜1.5 秒、古いローエンド端末で約 3 秒であり、平均はその半分になります。`max_number` を 2 倍にすると所要時間もすべて 2 倍になります。
- Content-Security-Policy を使用している場合は、`FormOptions` に nonce を渡してください。渡さないとスクリプトがブロックされます。画像 CAPTCHA はスクリプトを必要としません。
- 試行に失敗した後は、自動でフォームを送信せず訪問者がボタンを押すのを待ちます。

## スライダーパズル {#slider-puzzle}

スライダーパズル（`SliderCaptcha`）は [rc-slider-captcha](https://github.com/caijf/rc-slider-captcha) の操作感に倣っています。画像からジグソーパズル型の欠損が切り出され、訪問者はマウス、指、またはペンでピースをその位置までドラッグするか、矢印キーで移動して Enter キーまたはボタンを押します。操作を離すとハンドルがロックされ、すぐにフォームが送信されます。サーバーが検証を完了するまで、合格を示すような表示は一切出ません。

### スライダーパズルで防げないもの {#what-it-does-not-stop}

画像 CAPTCHA に対する利点はタッチスクリーンでの操作性だけであり、それ以上のものではありません。

- **当てずっぽうの送信。** 画像を一切見ずに、到達可能な範囲内の任意の x 座標を POST するスクリプトは、試行のうち (2 x tolerance + 1) / positions の割合で通過します。デフォルト設定では約 5%です。このドライバーは 6%（`MAX_BLIND_RATE`）を超える設定を受け付けません。通過するたびにチャレンジは解除され、カウントがリセットされます。
- **欠損箇所の特定。** 欠損箇所は画像内にはっきりと見えています。レンダリングのたびに欠損箇所の陰影が変化するため、固定倍率での比較は無効化できますが、テンプレートマッチング、エッジ検出、あるいはビジョンモデルを使えば特定可能です。別の形状の薄いダミー欠損が本物の右側に切り出されることもありますが、これは人間に形状を確認させるためのものであり、機械に対しては何の効果もありません。
- **ドラッグの偽装。** ドラッグの検証項目（最低 `min_duration` ミリ秒、デフォルトは 300。また、一定速度の完全な直線ではないポインター軌跡であること）は訪問者のブラウザー側で判定されるものであり、キーボードによる回答にはそもそも軌跡が存在しません。そのため、ボットは検証を通過するデータを任意に送信できます。これらはスクリプト作成のコストを上げるだけであり、それ以上の効果はありません。

### 誤答回数制限 {#the-miss-limit}

スクリプトを抑止しているのは**誤答回数制限**です。`max_misses` 回（3 回）誤答すると、クライアント（フィルターと同じ単位、つまり IPv4 アドレスまたは `ipv6_prefix` ビット長の IPv6 ネットワークとしてカウント）は最大 `miss_window` 秒（600 秒）待機させられ、フォームにはあと何分待つ必要があるかが表示されます。各回答は検証される前、到着した時点で 1 回の試行としてカウントされるため、同時に送信された回答もカウントされます。正当なトークンを持つ回答のみがカウントされるため、誰も別のアドレスをロックアウトすることはできません。スクレイパー対策としては `Turnstile` または `ReCaptcha` を使用してください。

誤答回数制限のコストとして、**同じアドレスの背後にいる全員が 1 つのクライアントとして扱われます。** キャリアの NAT、オフィス、学校の /64 ネットワーク内の訪問者は制限を共有するため、そのうちの誰か 1 人が 3 回失敗すると、そこからチャレンジを受けたすべての訪問者が最大 10 分間待機することになります。`max_misses` を増やす、`miss_window` を短くする（60〜86,400）、`max_misses=0` にして制限をオフにする、あるいは共有アドレスからの訪問者が多いサイトでは別のドライバーを選択してください。

### 回答の検証 {#checking-an-answer}

秘密にされているのは x 座標だけであり、x 座標がサーバーから外に出ることはありません。トークンには x 座標の HMAC が含まれており、サーバーは POST された x 座標とその前後 `tolerance`（4、1〜10）ピクセルの範囲を検証します。正誤にかかわらず、1 つのトークンにつき回答は 1 回限りです。

### サイズ、画像、およびコスト {#size-pictures-and-cost}

画像サイズは `width` × `height`（320×160。幅 200〜640、高さ 100〜400 ピクセル）、ピースサイズは `piece_size`（50。30〜80）です。`form()` を呼び出すたびに、純粋な Python で 2 枚の PNG 画像（256 色の画像とピース）が描画され、`data:` URI としてインライン化されます。

`backgrounds` には独自の PNG 画像を指定できます（最大 12 メガピクセル。パズルサイズの約 2 倍あれば十分です）。画像はサイズに合わせてクロップされます。大きな画像を初めて使用するときはデコード処理が走ります。パズルの 2 倍の大きさに縮小されたコピーがプロセス内に保持され、`cache_directory` を指定した場合はディスク上にも所有者のみが読み取れる状態で保存されるため、新しいワーカーが再度デコードする必要はありません。ディレクトリは存在しない場合に作成され、サイトの実行ユーザーが書き込める必要があります。

### スタイルとアクセシビリティ {#styles-and-accessibility}

- 画像はページ幅に合わせて縮小表示されます。スタイルは `styles()`（このドライバーは `HasStyles` を実装しています）から取得され、ミドルウェアがチャレンジページの `<head>` に挿入します。独自のページを使う場合は、その `<style>` 内にスタイルを含める必要があります。Proof of Work と同様に、CSP には nonce が必要です。
- ハンドルは `role="slider"` と現在値を持ち、フォーカス時にキーボード操作の説明が読み上げられ、キーボードで移動するたびにフォームのボタンが有効になります。画像を見ることができない訪問者はこのパズルを解けないため、チャレンジページに連絡手段を用意するか、別のドライバーを選択してください。

## 関連項目 {#see-also}

- [動作の仕組み](how-it-works.md#bans)：CAPTCHA で解除される一時的な BAN について。
- [ミドルウェアとフレームワーク](middleware.md#what-the-middleware-answers)：チャレンジページについて。
- [拡張](extending.md#your-own-captcha)：独自のドライバーを作成する方法。
