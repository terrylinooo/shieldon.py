# JavaScript Cookie

[すべてのドキュメント](README.md)

`CookieFilter` は、JavaScript を実行しないクライアントに対してチャレンジを課します。このページでは、このフィルターの有効化方法、Cookie を設定するスクリプト、Cookie が送信されるリクエスト（AJAX、シングルページアプリケーション、別ホスト、API クライアント）、そしてこのフィルターでは防げないものについて説明します。

## 有効化する {#turning-it-on}

1. 頻度フィルターの後ろに `CookieFilter` をパイプラインへ追加します。

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. ファイアウォールが保護するすべてのページの `<head>` 内に、独自のスクリプトよりも前にこのフィルターのスクリプトを出力します。`cookie_filter.script(nonce)` がスクリプトを返します。Content-Security-Policy の nonce を渡した場合は、その nonce が付与されます。

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   これは有効期限 30 日の Cookie を設定するインラインスクリプト 1 つです。

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   テンプレートでは、この文字列をエスケープせずに出力してください（Jinja と Django では `{{ cookie_script|safe }}`、Flask では `Markup(...)`）。

その後、ブラウザーは同じホストへのすべてのリクエスト（ページからの `fetch` や XHR 呼び出しを含む）にこの Cookie を付与して送信するため、リクエストが通過します。この Cookie を持たないリクエストはクライアントごとにカウントされます。初回アクセス時にはまだ Cookie を持っていないため、`window` 秒（1 時間）以内に `limit` 回（5 回）までは通過します。それを超えた次のリクエストでチャレンジが発生し、チャレンジを受けた他の訪問者と同様にクライアントが BAN されます。

## AJAX と API {#ajax-and-apis}

重要なのはリクエストが AJAX かどうかではなく、クライアントがスクリプトを実行したかどうかです。

| リクエスト | Cookie を持つか？ |
|---|---|
| スクリプトを出力したページからの `fetch` / XHR / htmx | はい（同一ホストの場合）。 |
| 同一ホスト上で、HTML を Python アプリがレンダリングしないシングルページアプリケーション | アプリ自身が Cookie を設定する場合のみ（後述）。 |
| 別ホスト上のフロントエンド（`app.example.com` から `api.example.com` を呼び出す） | いいえ。Cookie はそのページのホスト専用に設定されます。 |
| curl、モバイルアプリ、Webhook、他サーバー、API クライアント | いいえ。 |

Cookie を持たないクライアントは `limit` 回のリクエスト後にチャレンジを受けますが、API クライアントはこれを解決できません。そのため、このようなクライアント向けのルートはファイアウォールのミドルウェアの対象外にしてください。サイトのうちページを配信する部分だけをミドルウェアで包み、API はその横にマウントします（[マウントポイント](middleware.md#mount-points)を参照）。ステージはミドルウェアが受け取るすべてのリクエストに適用されるため、一部のルートだけこのフィルターをオフにすることはできません。

## アプリでレンダリングされないフロントエンド {#a-front-end-not-rendered-by-your-app}

Python アプリがレンダリングしないフロントエンドでは、最初のリクエストを送信する前に、フィルターに指定した `name` と `value` で同じ Cookie を設定します。

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## このフィルターで防げないもの {#what-it-does-not-stop}

この Cookie には秘密情報が含まれておらず、JavaScript から書き込むため `HttpOnly` にすることもできません。そのため、手動でこの Cookie を設定するボットは通過します。このフィルターはスクリプトを一切実行しないクライアントをふるい落とすためのものにすぎず、頻度フィルターによるカウントはすべてのクライアントに対して引き続き適用されます。

## 関連項目 {#see-also}

- [動作の仕組み](how-it-works.md#filters)：その他のフィルターについて。
- [CAPTCHA ドライバー](captcha.md)：チャレンジを受けたクライアントに表示される画面について。
