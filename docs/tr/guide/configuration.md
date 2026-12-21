# Yapılandırma

[Tüm dokümantasyon](README.md)

Shieldon for Python kodla yapılandırılır: aşamaları seçenekleriyle birlikte
oluşturur ve `Firewall`'a verirsiniz. Bazı seçenekler çalışma zamanında da
değiştirilebilir; bunlar veritabanında saklanır ve statik yapılandırmanızın
üzerine katman olarak eklenir. Bu sayfa her aşamanın seçeneklerini ve
varsayılanlarını, çalışma zamanı ayarlarını ve bunların yeniden başlatma
olmadan nasıl uygulanacağını, ayrıca ziyaretçilerin gördüğü sayfaları
listeler.

## Aşamalar {#the-stages}

Her seçenek bir yapıcı (constructor) argümanıdır. Tablo, her aşamanın neye
ihtiyaç duyduğunu ve seçeneklerini varsayılanlarıyla birlikte listeler:

| Aşama | Gerektirdikleri | Seçenekler (varsayılanlar) |
|---|---|---|
| `IpRule` | | `allow=()`, `deny=()`, `deny_all=False`. Adresler ve CIDR aralıkları, IPv4 ve IPv6. |
| `RuleListRule` | kural deposu, saat | `escalation=None`: bir `Escalation(attempts=10, within=5, reset_after=1800)` tekrarlanan geçici yasaklamaları kalıcı hale getirir. |
| `TrustedBotRule` | çözümleyici (resolver), sayaç deposu, saat | `bots=None` (`TrustedBot.defaults()`: Google, Bing, Yahoo, Yandex, Facebook, Twitter), `deny_impostors=True`, `lookups_per_client=10` ve `lookups_total=100` (dakika başına; genel sınır olmaması için `None`), `remember_verified=3600`, `remember_impostors=300`, `ipv6_prefix=64`. |
| `HoneypotRule` | tuzak dosyası veya tuzak kümesi | `ban_seconds=86400` (süresiz için `None`), `crawlers=()`, `ban_cross_site=False`. Bkz. [Honeypot](honeypot.md). |
| `ProbeRule` | yoklama kataloğu | `ban_seconds=86400`, `ban_after=3`, `ban_window=600`, `crawlers=()`, `ban_cross_site=False`, `routes=None`. Bkz. [Tarayıcı yoklamaları](scanner-probes.md). |
| `UserAgentRule` | | `deny=()` (düz metin parçaları, büyük/küçük harfe duyarsız), `deny_empty=False`. |
| `HeaderRule` | | `deny=None` (parçalara eşlenen bir başlık adı), `require=()` (`Accept-Language` gibi gönderilmesi zorunlu başlıklar). |
| `RdnsRule` | çözümleyici (resolver) | `deny=()` (alan adları), `require_hostname=False`, `require_forward_match=False`. Hiçbir seçenek ayarlanmadığında hiçbir sorgu yapmaz. |
| `FrequencyFilter` | sayaç deposu, saat | `per_second`, `per_minute`, `per_hour`, `per_day`, her biri varsayılan olarak `None` (kapalı); `ipv6_prefix=64`. |
| `CookieFilter` | sayaç deposu, saat | `name="ssjd"`, `value="1"`, `limit=5`, `window=3600`, `ipv6_prefix=64`. Bkz. [JavaScript çerezi](javascript-cookie.md). |
| `RefererFilter` | sayaç deposu, saat | `limit=10`, `window=3600`, `ipv6_prefix=64`. |
| `MultiSessionFilter` | sayaç deposu | `limit=5`, `window=3600`, `ipv6_prefix=64`. |
| `SessionLimitFilter` | sayaç deposu | `limit=1000` çevrimiçi ziyaretçi, son isteklerinden sonra `period=300` saniye, `ipv6_prefix=64`. |

`Firewall`'ın denetim hattı dışında aldıkları da şunlardır:

| Argüman | Ne yapar |
|---|---|
| `events` | Günlükler ve [uyarılar](alerts.md) için bir olay dağıtıcısı (event dispatcher). `EventDispatcher` minimal bir dağıtıcıdır. |
| `temporary_bans` | `TemporaryBans(rules, clock, seconds=3600)`: doğrulama sunulan bir ziyaretçiyi CAPTCHA'yı çözene kadar yasaklar. Bkz. [Yasaklamalar](how-it-works.md#bans). |
| `requested_bans` | `RequestedBans(rules, clock, counters=None, ipv6_prefix=64)`: honeypot'un, tarayıcı yoklamalarının ve kendi aşamalarınızın istediği yasaklamaları saklar. `counters` olmadan `ban_after` değerini beklemek yerine ilk istekte yasaklar. |
| `clock` | Olayların zamanları için saat; varsayılan olarak `SystemClock`. |

Shieldon'un aşamalarının anlamlı olduğu sırayla, PHP paketinin varsayılan
sınırlarıyla tüm denetim hattı:

```python
from shieldon.dns.system_resolver import SystemResolver
from shieldon.honeypot.trap_file import TrapFile
from shieldon.inspection.filters.cookie_filter import CookieFilter
from shieldon.inspection.filters.multi_session_filter import MultiSessionFilter
from shieldon.inspection.filters.referer_filter import RefererFilter
from shieldon.inspection.filters.session_limit_filter import SessionLimitFilter
from shieldon.inspection.rules.header_rule import HeaderRule
from shieldon.inspection.rules.honeypot_rule import HoneypotRule
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock),
        TrustedBotRule(SystemResolver(), counters, clock),
        HoneypotRule(TrapFile("/var/lib/myapp/shieldon-honeypot.json")),
        ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
        UserAgentRule(deny=["Ahrefs", "MJ12bot", "SemrushBot", "DotBot"]),
        HeaderRule(require=["Accept"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60, per_hour=1000, per_day=5000),
        CookieFilter(counters, clock),
        RefererFilter(counters, clock),
        MultiSessionFilter(counters),
        SessionLimitFilter(counters, limit=1000),
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

İstemediğiniz aşamaları dışarıda bırakın: listede olmayan bir aşamanın hiçbir
maliyeti yoktur. Her yapıcı kendi seçeneklerini denetler ve uymayan bir seçenek
için `ValueError` (veya `TypeError`) fırlatır; böylece bir yazım hatası güvenlik
duvarını sessizce zayıflatmak yerine süreci başlangıçta durdurur.

## Çalışma zamanı ayarları {#run-time-settings}

`SettingsSchema.defaults()`, çalışma zamanında değişebilecek ayarları ve her
birinin neyi kabul ettiğini listeler. Anahtarları PHP paketinin
yapılandırmasını izler:

| Anahtarlar | Ne tutarlar |
|---|---|
| `rules.ip.allow`, `rules.ip.deny`, `rules.ip.deny_all` | IP kuralının listeleri. |
| `rules.user_agent.*`, `rules.header.require`, `rules.rdns.*`, `rules.trusted_bots.deny_impostors` | Diğer kuralların seçenekleri. |
| `filters.frequency.per_second` ... `per_day`, `filters.cookie.*`, `filters.referer.*`, `filters.multi_session.*`, `filters.session_limit.*` | Filtrelerin sınırları ve pencereleri. |
| `bans.temporary_seconds`, `bans.escalation.*` | Geçici yasaklamanın süresi ve yükseltme. |
| `honeypot.*`, `probes.*` | Honeypot'un ve tarayıcı yoklamalarının yasaklamaları, grupları, kalıpları ve istisnaları. |
| `captcha.driver`, `pages.show_reason`, `pages.contact_url`, `logs.retention_days`, `notifications.events` | CAPTCHA sürücüsünün adı, sayfaların seçenekleri, günlük saklama süresi ve uyarıların olayları. |
| `pipeline.order`, `pipeline.enabled`, `pipeline.disabled` | Aşamaların sırası ve açma/kapama anahtarları; bkz. [Kural bileşenleri](rule-components.md). |
| `edge.*` | Kimlik bilgileri dahil [uç güvenlik duvarları](edge-firewalls.md). |

Shieldon bu değerleri saklar ve denetler; kodunuz ise aşamaları oluştururken
(aşağıda) onları okur, dolayısıyla hiç okumadığınız bir anahtar hiçbir şeyi
değiştirmez. Bir sınıfı, bağlantıyı veya dosyayı adlandıran her şey bilerek
statik kalır: bir ayar asla kod yüklememelidir. Saklanan değerler
`SqlSettingsRepository` gibi bir `SettingsRepository` içinde tutulur.

`Settings.resolve()` yürürlükteki ayarları verir: statik yapılandırmanız (iç
içe dict'ler) ve üzerine saklanan değerler; her biri türüne göre işlenmiş ve
denetlenmiş olarak. Ortam değişkenlerinden gelen dizgiler kendi türleri olarak
okunur ("60" 60 olarak, "false" False olarak); uymayan bir değer atlanmak
yerine `InvalidSetting` (`key` alanı ayarı adlandıran bir `ValueError`)
fırlatır, böylece bir yazım hatası güvenlik duvarını asla fark edilmeden
zayıflatmaz.

```python
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
static = {"filters": {"frequency": {"per_second": 5, "per_minute": 60}}}

settings = Settings.resolve(static, store.all(), schema)
per_minute = settings.nullable_integer("filters.frequency.per_minute")
```

Aşamalarınızı yürürlükteki ayarlardan oluşturun; böylece çalışma zamanında
yapılan bir değişiklik, aşağıdaki gibi bir sonraki istekten itibaren uygulanır.

### Bir ayarı değiştirme {#changing-a-setting}

Ayarları `UpdateSettings` değiştirir. Yalnızca şemadaki anahtarlar kabul
edilir, her biri türüne göre işlenir ve hiçbir şey yazılmadan önce sonuç statik
yapılandırmanın üzerine çözümlenir; böylece bir sonraki isteği bozacak bir
değer burada reddedilir:

```python
from shieldon.actions.update_settings import UpdateSettings

update = UpdateSettings(store, schema, static)

update({"filters.frequency.per_minute": "30", "rules.ip.deny": ["192.0.2.0/24"]})
update({}, forget=["filters.frequency.per_minute"])  # the static value applies again
```

- `check=`, hiçbir şey yazılmadan önce yürürlüğe girecek ayarlar ve değişen
  anahtarlarla çağrılır; bunları reddetmek için `ValueError` fırlatın
  (örneğin anahtarlarına sahip olmadığınız bir CAPTCHA sürücüsü).
- Ona bir olay dağıtıcısı (`events=`) verirseniz her değişiklikten sonra
  `SettingsUpdated` olayını dağıtır.
- Kendi ayarlarınızı `schema.with_settings(...)` ile ekleyin; bkz.
  [Genişletme](extending.md#your-own-settings).

### Değişiklikleri yeniden başlatmadan uygulama {#applying-changes-without-a-restart}

Middleware, `Guard` yerine bir fonksiyon alabilir ve onu her istekte bir kez
çağırır (ASGI middleware'i bunu bir çalışan iş parçacığında yapar). Guard'ı
orada yürürlükteki ayarlardan oluşturun, saklayın ve ayarlar değiştiğinde
bırakın. `SettingsUpdated` yalnızca değişikliği yapan süreçte dağıtılır, bu
yüzden bir zaman sınırı diğer çalışanların da takip etmesini sağlar:

```python
import threading
import time

from shieldon.dispatch.event_dispatcher import EventDispatcher
from shieldon.events.settings_updated import SettingsUpdated
from shieldon.middleware import AsgiMiddleware, Guard


def build_guard(settings: Settings) -> Guard:
    """Your stages and Guard, from the settings in force."""
    pipeline = InspectionPipeline(
        [
            IpRule(allow=settings.strings("rules.ip.allow"), deny=settings.strings("rules.ip.deny")),
            RuleListRule(rules, clock),
            FrequencyFilter(
                counters,
                clock,
                per_second=settings.nullable_integer("filters.frequency.per_second"),
                per_minute=settings.nullable_integer("filters.frequency.per_minute"),
            ),
        ]
    )
    firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock))
    captcha = ImageCaptcha(config.CAPTCHA_SECRET, counters, clock)

    return Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))


class CurrentGuard:
    """The Guard built from the settings in force, built again when they change."""

    def __init__(self, seconds: float = 30.0) -> None:
        self._seconds = seconds
        self._lock = threading.Lock()
        self._guard: Guard | None = None
        self._built = 0.0

    def __call__(self) -> Guard:
        with self._lock:
            if self._guard is None or time.monotonic() - self._built > self._seconds:
                self._guard = build_guard(Settings.resolve(static, store.all(), schema))
                self._built = time.monotonic()

            return self._guard

    def forget(self, event: SettingsUpdated) -> None:
        with self._lock:
            self._guard = None


current_guard = CurrentGuard()
events = EventDispatcher({SettingsUpdated: [current_guard.forget]})
update = UpdateSettings(store, schema, static, events)

app = AsgiMiddleware(app, current_guard)  # or WsgiMiddleware
```

Depoları (veritabanı bağlantısı, sayaç deposu) `build_guard()` dışında tutun
ve paylaşın: yalnızca aşamaların ve sınırlarının yeniden oluşturulması gerekir.

### Kimlik bilgileri {#credentials}

Uç sağlayıcılarının kimlik bilgileri (`edge.providers.cloudflare.api_token`,
...) de saklanabilir, böylece bir uç dağıtım yapmadan kurulabilir. Bunlar asla
açık metin olarak değil, mühürlenmiş olarak saklanır: `UpdateSettings`'e bir
`SecretBox` (`secrets=`) verin; bu, kendi kimliği doğrulanmış şifrelemeniz
(authenticated encryption) üzerinde `seal(secret) -> str` ve
`open(sealed) -> str` metotlarına sahip bir nesnedir. Verilmezse kimlik
bilgilerini reddeder. Standart kütüphanede kimliği doğrulanmış şifreleme
bulunmadığından Shieldon bir `SecretBox` ile gelmez: bunu uygulamanızda,
güvendiğiniz bir kütüphane üzerine yazın; örneğin
[cryptography](https://cryptography.io/) kütüphanesinin `Fernet` veya `AESGCM`
yapısı, anahtar veritabanının dışında tutularak.
`settings.secret(key, box)` birini yeniden açar ve `repr()` çıktısı değeri asla
göstermeyen bir `Secret` döndürür; açılamayan saklı bir gizli değer (anahtar
değişmişse veya değer bozulmuşsa) değeri değil yalnızca ayarı adlandıran
`UnreadableSecret` fırlatır.

## Ziyaretçilerin gördüğü sayfalar {#the-pages-visitors-see}

`Guard`, engelleme sayfasını (403 veya 503) ve doğrulama sayfasını (403 veya
yanlış bir yanıttan sonra 422) `DefaultPages` ile çizer: dış kaynak
kullanmayan, sade İngilizce sayfalar. İki argüman bunları değiştirir:

- `pages`: sayfaları sitenizin stilinde ve dilinde çizmek için, her biri
  eksiksiz bir HTML belgesi döndüren `blocked(verdict)` ve
  `challenge(form, styles, options)` metotlarına sahip bir nesne. `styles`,
  `<head>` içindeki bir `<style>` için CAPTCHA'nın stil sayfasıdır (kaydırıcının
  bir stil sayfası vardır) ve `options.nonce` ile birlikte kullanılır.
  `DefaultPages(show_reason=True)`, engelleme sayfasına `minutely_limit` gibi
  neden kodunu ekler.
- `form_options`: ziyaretçiyi ve son yanıtının başarısız olup olmadığını
  alan, CAPTCHA'nın `FormOptions` değerini döndüren bir fonksiyon: dil
  (`FormOptions("zh-TW")`), sürücüye göre metinler (`"image.label"`,
  `"pow.working"`, `"noscript"`, ...) ve sürücülerin kendi `<script>` ve
  `<style>` etiketlerine koyduğu Content-Security-Policy nonce değeriniz.

```python
from shieldon.captcha.form_options import FormOptions
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor
from shieldon.middleware.pages import DefaultPages


class SitePages:
    def blocked(self, verdict: Verdict) -> str:
        return "<!doctype html><title>Blocked</title><p>Your request was blocked.</p>"

    def challenge(self, form: str, styles: str | None, options: FormOptions) -> str:
        nonce = f' nonce="{options.nonce}"' if options.nonce else ""
        style = f"<style{nonce}>{styles}</style>" if styles else ""
        return f"<!doctype html><title>Check</title>{style}<h1>One moment</h1>{form}"


def form_options(visitor: Visitor, retry: bool) -> FormOptions:
    language = "zh-TW" if (visitor.header("Accept-Language") or "").startswith("zh") else "en"
    return FormOptions(language, nonce=None, retry=retry)


guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=SitePages(), form_options=form_options)
debug_guard = Guard(firewall, captcha=captcha, resolve=resolve, pages=DefaultPages(show_reason=True))
```

## Ayrıca bakınız {#see-also}

- [Kurulum](installation.md).
- [Yasaklamalar, izinler ve temizlik](actions.md): kuralları ve ayarları
  değiştiren eylemler.
- [Genişletme](extending.md#your-own-settings): kendi ayarlarınız.
