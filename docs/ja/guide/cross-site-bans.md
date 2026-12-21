# 他サイト向けリクエストの BAN

[すべてのドキュメント](README.md)

[ハニーポット](honeypot.md)と[スキャナープローブ](scanner-probes.md)は、通常のサイト訪問者であればリクエストしないはずの URL を要求したクライアントを BAN します。このページでは、ブラウザーが他サイト向けに送信したリクエストがデフォルトでは拒否されるものの BAN されない理由、そのようなリクエストも BAN するスイッチが何を捕捉するか、そしてそれに伴うコストについて説明します。

## リスク {#the-risk}

どちらの URL も公開されているため、誰でもページに埋め込むことができます。たとえばフォーラムに `<img src="https://your-site/.env">` を貼ると、閲覧者全員のブラウザーが閲覧者自身のアドレスからその URL へリクエストを送信します。こうしたリクエストを BAN してしまうと、どのページからでもあなたのサイトの訪問者を BAN させられるようになってしまいます。

## ブラウザーが送信するヘッダー {#what-browsers-send}

ブラウザーは、リクエストがどこから発生したかを `Sec-Fetch-Site` ヘッダーで通知します。

| 値 | リクエストの発生元 |
|---|---|
| `same-origin` | 自サイトのページから。 |
| `none` | アドレス欄への直接入力、またはブックマークから。 |
| `same-site` | 同一サイトの別オリジン（兄弟サブドメイン）から。 |
| `cross-site` | その他の外部サイトから。 |

デフォルトでは、他サイトまたは別オリジンから発生したリクエスト（`cross-site` または `same-site`）は拒否されますが、誰も BAN されません。各ステージにはこれらも BAN 対象にするスイッチが用意されており、どちらもデフォルトではオフです。

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

実行時設定の `honeypot.ban_cross_site` と `probes.ban_cross_site` も同じスイッチを保持しています。詳しくは[設定](configuration.md#run-time-settings)を参照してください。

## スイッチの動作 {#the-switch}

- **オフ**（デフォルト）：URL を埋め込むことで訪問者を BAN させることは誰にもできません。ただしこのヘッダーはクライアント側の自己申告であるため、すべてのリクエストに `Sec-Fetch-Site: cross-site` を付与して送信してくるスキャナーは、毎回拒否されるものの BAN されることはありません。
- **オン**：そのようなスキャナーは BAN されます。同時に、どこかのサイト上のページによってブラウザーがその URL をリクエストさせられた訪問者（画像、リンクピング、プリフェッチ、リンクのクリックなど）も、そのページが存在する限り BAN されます。

このスイッチが捕捉できるのは、`cross-site` を偽装して送信してくる単純なスキャナーだけです。アドレス欄に直接入力したときと同じヘッダー（`Sec-Fetch-Site: none` および `Sec-Fetch-Dest: document`）を送るスキャナーは、スイッチがどちらの設定であっても毎回拒否されますが、BAN はされません。人間が URL を貼り付けてアクセスしたときも同じヘッダーが送信されるためです。

## スイッチが 2 つに分かれている理由 {#why-there-are-two-switches}

2 つのスイッチが別々になっているのは、それぞれでリスクの大きさが異なるためです。プローブのパスは誰にでも知られているため、どのページでも埋め込めます。一方、ハニーポットのトラップはあなたのスクリプト内に隠されており、ページがそれを見つけるにはまずバンドルを読み取る必要があるため、ハニーポットのスイッチをオンにするコストは比較的低くなります。プローブのスイッチは、そうしたスキャナーによる被害が上記のリスクを上回る場合を除き、オフのままにしておいてください。

なお、`Sec-Fetch-*` ヘッダーを送信しない古いブラウザー（2023 年以前の Safari）は、スイッチの設定にかかわらずスキャナーと同様に BAN されます。

## 関連項目 {#see-also}

- [ハニーポット](honeypot.md#hits-that-do-not-ban)：ハニーポットが BAN せずに拒否するその他のヒットについて。
- [スキャナープローブ](scanner-probes.md#hits-that-do-not-ban)。
