# Başka siteler için yapılan istekleri yasaklama

[Tüm dokümantasyon](README.md)

[Honeypot](honeypot.md) ve [tarayıcı yoklamaları](scanner-probes.md),
sitenizin hiçbir ziyaretçisinin istemeyeceği bir URL'yi talep eden istemciyi
yasaklar. Bu sayfada, bir tarayıcının başka bir site için yaptığı isteğin
neden varsayılan olarak reddedildiği hâlde yasaklanmadığı, bu istekleri de
yasaklayan anahtarın neleri yakaladığı ve bunun bedelinin ne olduğu
açıklanmaktadır.

## Risk {#the-risk}

Her iki URL de herkese açıktır; dolayısıyla herkes bunlardan birini bir
sayfaya koyabilir: örneğin bir forumdaki `<img src="https://your-site/.env">`
etiketi, sayfayı okuyan her kullanıcının tarayıcısının bu isteği okuyucunun
kendi adresinden yapmasına neden olur. Bu istekleri yasaklamak, herhangi bir
sayfanın sizin ziyaretçilerinizi yasaklatabilmesine yol açardı.

## Tarayıcıların gönderdiği bilgiler {#what-browsers-send}

Tarayıcılar bir isteğin nereden geldiğini `Sec-Fetch-Site` başlığında belirtir:

| Değer | İstek |
|---|---|
| `same-origin` | Kendi sayfalarınızdan. |
| `none` | Doğrudan yazılan bir adres veya yer imi. |
| `same-site` | Aynı sitenin başka bir kökeninden (kardeş alt alan adı). |
| `cross-site` | Başka herhangi bir siteden. |

Varsayılan olarak başka bir site veya köken için yapılan bir istek
(`cross-site` veya `same-site`) reddedilir, ancak kimseyi yasaklamaz. Her iki
aşamanın da bu istekleri de yasaklamak için bir anahtarı vardır; ikisi de
varsayılan olarak kapalıdır:

```python
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue

honeypot = HoneypotRule(TrapFile("/srv/myapp/shieldon-honeypot.json"), ban_cross_site=True)
probes = ProbeRule(ProbeCatalogue(DefaultCatalogue.groups()), ban_cross_site=False)
```

Çalışma zamanı ayarları `honeypot.ban_cross_site` ve
`probes.ban_cross_site` aynı anahtarları tutar; bkz.
[Yapılandırma](configuration.md#run-time-settings).

## Anahtar {#the-switch}

- **Kapalı** (varsayılan): URL'yi bir sayfaya gömerek hiç kimse
  ziyaretçilerinizi yasaklatamaz. Ancak bu başlık istemcinin beyanına
  dayandığı için, her istekle `Sec-Fetch-Site: cross-site` gönderen bir
  tarama aracı her seferinde reddedilir ve hiçbir zaman yasaklanmaz.
- **Açık**: Bu tür tarama araçları yasaklanır; ancak aynı şekilde, herhangi
  bir sitedeki bir sayfanın tarayıcısına bu URL'yi istettiği (bir görsel, bir
  bağlantı ping'i, bir ön getirme veya izlenen bir bağlantı yoluyla) her
  ziyaretçi de o sayfa yayında kaldığı sürece yasaklanır.

Anahtar yalnızca `cross-site` değerini sahteleyen basit tarama araçlarını
yakalar. Doğrudan yazılmış bir adresin gönderdiği başlıkları
(`Sec-Fetch-Site: none` ile `Sec-Fetch-Dest: document`) gönderen bir araç,
anahtar ne şekilde ayarlanırsa ayarlansın her seferinde reddedilir ancak
hiçbir zaman yasaklanmaz: URL'yi tarayıcıya yapıştıran bir kişi de aynı
başlıkları gönderir.

## Neden iki ayrı anahtar var? {#why-there-are-two-switches}

Anahtarlar ayrıdır, çünkü riskleri farklıdır. Bir yoklama yolu herkes
tarafından bilinir, bu nedenle herhangi bir sayfa bunu gömebilir. Bir
honeypot tuzağı ise betiklerinizin içinde gizlidir ve bir sayfanın onu
bulmak için önce paket dosyanızı okuması gerekir; honeypot anahtarını açmanın
bedeli daha düşüktür. Bu tür tarama araçları sizi söz konusu riskten daha
fazla rahatsız etmiyorsa yoklamaların anahtarını kapalı bırakın.

`Sec-Fetch-*` göndermeyecek kadar eski bir tarayıcı (2023 öncesi Safari),
anahtarın durumundan bağımsız olarak bir tarama aracı gibi yasaklanır.

## Ayrıca bakınız {#see-also}

- [Honeypot](honeypot.md#hits-that-do-not-ban): honeypot'un yasaklama
  yapmadan reddettiği diğer isabetler.
- [Tarayıcı yoklamaları](scanner-probes.md#hits-that-do-not-ban).
