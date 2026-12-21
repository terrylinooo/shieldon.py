# Tarayıcı yoklamaları

[Tüm dokümantasyon](README.md)

Zafiyet tarayıcıları her sitede aynı yolları dener: `/.env`,
`/.git/config`, `/wp-login.php`, `/phpmyadmin/`, `/backup.sql`,
`/vendor/phpunit/.../eval-stdin.php`, bir web shell adı. `ProbeRule`
aşaması bu istekleri reddeder ve denemeye devam eden bir istemciyi
yasaklar. Bu sayfa yasaklamayı, yol kataloğunu, grupların nasıl seçilip
kalıpların nasıl yazılacağını ve kendi rotalarınızın neden her zaman
kazandığını kapsar.

## Ne yapar {#what-it-does}

`ProbeRule`, bir yoklama yoluna herhangi bir yöntemle gelen isteği
`scan_probe` nedeniyle reddeder ve istemci `ban_window` saniye içinde
`ban_after` kadar bu tür istek yaptığında (varsayılan olarak 10 dakika
içinde 3) istemciyi `ban_seconds` süresince yasaklar (bir gün; kalıcı için
`None`, ki bu onu [uç güvenlik duvarlarına](edge-firewalls.md) da
gönderir). Her yoklama her durumda reddedilir: sayaç yalnızca eski bir
bağlantıyı izlemiş bir insanı korur, oysa bir tarayıcı onlarca yol dener.

- Sayım, `RequestedBans`'a verdiğiniz sayaç deposunda tutulur, dolayısıyla
  depo paylaşıldığında sunucularınız tarafından da paylaşılır. Sayaç
  deposu olmadan `RequestedBans` ilk yoklamada yasaklar.
- Mevcut pencereyi ve bir öncekini toplar, böylece yoklamalarını
  pencerenin sınırına göre ayarlayan bir tarayıcı yine sayılır.
- Frekans filtresi gibi bir IPv6 istemcisini ağına göre (`ipv6_prefix`,
  varsayılan olarak /64) sayar; sayımın yakaladığı her adres yasaklanır.
- Yasaklama `probe_ban` olarak [uyarılır](alerts.md); yoklamalar halka
  açık her sitenin arka plan gürültüsü olduğundan, halka açık bir sitede
  bunu uyarıların `kinds` listesinin dışında bırakın.

Middleware her isteği görür, bu yüzden rotalarınız ne olursa olsun her
yoklama aşamaya ulaşır.

![Bir tarayıcı yoklamasının güvenlik duvarıyla nasıl karşılaştığı: middleware her isteği yönlendiricinizden önce görür; tarayıcı yoklamaları aşaması yolu katalogla karşılaştırır, uygulamanızın sunduğu bir yolu (AppRoutes) geçirir ve diğerlerini scan_probe olarak günlüğe kaydedilen bir 403 ile reddeder; 10 dakika içindeki üçüncü yoklamada adresi bir gün süreyle yasaklar.](../../images/probes.svg)

## Katalog {#the-catalogue}

Yollar `shieldon.probes.default_catalogue.DefaultCatalogue` içinde gruplar
halinde tutulur ve paketle birlikte güncellenir:

| Grup | Örnekler |
|---|---|
| `dotfiles` | `.env`, `.env.*`, `.git/`, `.svn/`, `.aws/`, `.ssh/`, `.htpasswd`, `.DS_Store`, `.idea/`, herhangi bir derinlikte |
| `wordpress` | `wp-login.php`, `xmlrpc.php`, `wp-config*`, `wp-admin/`, `wp-includes/`, `wp-content/plugins/` (`wp-content/uploads` değil) |
| `db_admin` | herhangi bir derinlikte `phpmyadmin*/`, `adminer*.php`; kökten `/pma/`, `/adminer/` |
| `server_info` | `phpinfo.php`, `info.php`, `server-status` |
| `cms` | Drupal, Joomla, Magento, TYPO3 ve diğer CMS yolları |
| `frameworks` | `_ignition/`, `telescope/`, `horizon/`, `_debugbar/`, `vendor/phpunit/`; kökten `/actuator/` |
| `config_files` | `config.json`, `config.php.bak`, `web.config`, `docker-compose.yml`, `appsettings.json` |
| `backups` | `*.sql` ve arşivleri, `backup.zip`, `site.tar.gz` ve diğer düzenleyici kopyaları; kökten `/backup/`, `/backups/` |
| `webshells` | `shell*.php`, `c99.php`, `wso*.php`, `alfa*.php` |
| `devices` | yönlendirici, VPN ağ geçidi, Exchange, Tomcat, WebLogic ve Solr yolları |
| `php_files` | herhangi bir `.php`, `.asp`, `.aspx` veya `.jsp` URL'si; varsayılan olarak kapalı |

Sıradan bir sözcük olan bir kalıp (`backups`, `adminer`, `actuator`)
yalnızca kökten eşleşir, böylece `/settings/backups` sizin kalır. Bir
Python sitesi hiçbir `.php` dosyası sunmaz, bu yüzden orada `php_files`
grubunu açmak genellikle güvenlidir ve diğer grupların adlandırmadığı her
PHP yoklamasını yakalar.

## Grupları ve kalıpları seçme {#choosing-groups-and-patterns}

`DefaultCatalogue.groups()`, paketle gelen grupları varsayılan olarak
kapalı olanlar (`DefaultCatalogue.OFF`, yani `php_files`) hariç döndürür;
bunun yerine dışarıda bırakılacak adları verebilirsiniz. `ProbeCatalogue`
grupları denenecekleri sırayla ve istisnaları alır: asla yoklama olmayan
yollar, örneğin web sunucunuzun uygulama olmadan sunduğu veya eskiden
sunduğu yollar (WordPress'ten ayrılan bir site `/wp-content/...` için
eski bağlantıları tutar).

```python
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

probes = ProbeCatalogue(
    {
        "custom": ["/old-admin/"],  # your own patterns, tried first
        **DefaultCatalogue.groups(off=["devices"]),  # every group but devices, php_files on
    },
    exceptions=["/blog/wp-content/"],
)

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        # A ban of a day at the third probe within 10 minutes.
        ProbeRule(probes, ban_seconds=86400, ban_after=3, ban_window=600),
        # ...
    ]
)

firewall = Firewall(
    pipeline,
    # The counter store counts the probes before the ban, an IPv6 client by its /64.
    requested_bans=RequestedBans(rules, clock, counters, ipv6_prefix=64),
)

print(probes.find("/api/.env"))  # which group and pattern take a path, or None
```

Kataloğu başlangıçta bir kez oluşturun: kalıplarını o anda derler.
`probes.find(path)` bir yolu hangi kalıbın aldığını söyler; PHP panelinin
sunduğu test aracı budur. Yolu aşamanın gördüğü gibi, çözülmüş ve
çözümlenmiş olarak alır (`/%2eenv` değil, `/.env`); ham bir istek yolu
için ziyaretçinin `visitor.normalized_path` değerini verin. Çalışma anı
ayarları `probes.disabled_groups`, `probes.enabled_groups`,
`probes.patterns`, `probes.exceptions` ve yasaklamanın anahtarları, bir
yöneticinin bunları değiştirmesine izin vermek isterseniz aynı seçimleri
tutar; bkz. [Yapılandırma](configuration.md#run-time-settings).

## Kalıp yazma {#writing-a-pattern}

Bir kalıp kataloğunkiler gibi, düzenli ifade olmadan yazılır:

| Kalıp | Eşleştiği yollar |
|---|---|
| `/wp-login.php` | Kökten başlayarak o yol. |
| `/wp-admin/` | Sondaki `/`: yol ve altındaki her şey. |
| `/*.sql` | `*`, tek bir segment içindeki herhangi bir karakter dizisinin yerine geçer. |
| `**/.env` | İlk segment `**` herhangi bir derinlikte eşleşir: `/.env`, `/api/.env` ve `/django/core/.env` hepsi eşleşir. |

Harf büyüklüğü yok sayılır. Hiçbir kalıbın her yolu alamaması için bir
kalıp `*` ve `/` dışında en az 3 karakter ve en fazla 8 yıldız gerektirir;
buna uymayan bir kalıp `InvalidProbePattern` fırlatır. Bir kalıp bir
segmenti nokta ile bitiremez, çünkü karşılaştırılan hiçbir yol bunu
tutmaz.

Yollar çözülmüş (decoded) ve çözümlenmiş (resolved) olarak karşılaştırılır,
`\` karakteri `/` olarak okunur, her segment bir NUL baytında kesilir ve
sondaki nokta ve boşluklar atılır; böylece `/%2eenv`, `//.env`,
`/x/../.env`, `/.ENV` ve `/.env.` hepsi `/.env` olur.

## Uygulamanızın bir rotası her zaman kazanır {#a-route-of-your-app-always-wins}

Kalıplar ne derse desin uygulamanızın sunduğu bir yol asla yoklama
değildir: `/info.php` sunan bir uygulama onu korur. `ProbeRule`'a
rotalarınızı bir `AppRoutes` olarak verin; bu, tek bir metodu olan bir
nesnedir: `answering(visitor)`, ziyaretçinin yolunu sunan rotayı veya
`None` döndürür. `StaticAppRoutes`, kalıp olarak yazılmış bir yol listesi
alır:

```python
from shieldon.probes.static_app_routes import StaticAppRoutes

stage = ProbeRule(probes, routes=StaticAppRoutes(["/info.php", "/admin/", "**/status.json"]))
```

Ya da framework'ünüzün yönlendiricisine sorun. Bir `AppRoutes` asla
istisna fırlatmamalı ve her şeyi yanıtlayan bir rotayı (`/<path:anything>`
gibi bir catch-all, bir fallback) saymamalıdır: bunlar her yolu sizin
yapardı.

```python
from shieldon.inspection.visitor import Visitor
from werkzeug.exceptions import HTTPException

from myproject.app import app  # a Flask app


class FlaskRoutes:
    """The Flask route that serves a visitor's path, catch-alls left out."""

    def answering(self, visitor: Visitor) -> str | None:
        adapter = app.url_map.bind("localhost")
        try:
            endpoint, _ = adapter.match(visitor.normalized_path, method=visitor.method)
        except HTTPException:
            return None
        return None if endpoint == "catch_all" else endpoint


stage = ProbeRule(probes, routes=FlaskRoutes())
```

Aşama yalnızca bir kalıbın aldığı bir yol için sorar, bu yüzden sıradan
isteklerde yönlendiriciye başvurulmaz. `routes` olmadan hangi yolların
sizin olduğunu yalnızca istisnalar söyler.

### Tek sayfa uygulamalar ve catch-all rotalar {#single-page-apps-and-catch-all-routes}

Tek sayfa bir uygulama veya bir catch-all rota her yolu tek bir işleyiciye
(handler) gönderir, bu nedenle hiçbir yoklama yolu asla "sizin" olmaz ve
aşama işleyici çalışmadan önce her birini reddeder. Ön yüzünüz bir
kalıbın listelediği bir yolu (bir `/backups` sayfası, bir `/adminer`
ekranı) yönlendiriyorsa bunu istisnalara ekleyin veya grubunu kapatın;
`probes.find()` bir yolu hangi kalıbın aldığını söyler.

## Yasaklamayan istekler {#hits-that-do-not-ban}

Geri kalanı [honeypot](honeypot.md#hits-that-do-not-ban) ile aynı şekilde
çalışır:

- Dahili bir adres reddedilir ancak asla yasaklanmaz.
- Manuel bir yasaklama olduğu gibi kalır.
- Doğrulanmadan güvenilir bir tarayıcının user agent'ını (verdiğiniz
  `crawlers` listesinden birini) iddia eden bir istemci en fazla 10 dakika
  yasaklanır.
- Bir web tarayıcısının başka bir site için yaptığı istek (birinin
  sayfasında `/.env` yolunu işaret eden bir `<img>`) reddedilir ancak
  `ban_cross_site=True` vermediğiniz sürece yasaklanmaz; bu anahtarın
  neleri yakalayıp neleri yakalamadığı için bkz.
  [Başka siteler için yapılan istekleri yasaklama](cross-site-bans.md).

Aşamayı IP kuralının, saklanan kuralların ve güvenilir tarayıcıların
altında tutun; kendi güvenlik tarayıcılarınıza siteye yönlendirmeden önce
izin verin. Uygulamanın önünde önbelleğe alınmış bir sayfa (bir CDN, web
sunucusunun sunduğu statik bir dosya) asla Python'a ulaşmaz; dotfile'ları
reddeden bir kural altında `/.git/config` gibi web sunucusunun kendisinin
yanıtladığı bir yoklama da öyle.

## Ayrıca bakınız {#see-also}

- [Honeypot](honeypot.md).
- [Başka siteler için yapılan istekleri yasaklama](cross-site-bans.md).
- [Kural bileşenleri](rule-components.md#try-a-request): bir yolu denetim
  hattında deneme.
