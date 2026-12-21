# Genişletme

[Tüm dokümantasyon](README.md)

Shieldon, iyi bilinen birkaç noktadan genişletilecek şekilde
tasarlanmıştır. Bu sayfa kendi aşamanızı yazmayı ve onu tanımlamayı, bir
aşamadan yasaklama istemeyi, bir CAPTCHA sürücüsü eklemeyi, çalışma
zamanı ayarları eklemeyi ve depoları değiştirmeyi ele alır.

## Kendi aşamanız {#your-own-stage}

Bir aşama, `Verdict` veya `None` döndüren `inspect(visitor)` yöntemine
sahip herhangi bir nesnedir (`shieldon.inspection.stage.Stage`
sözleşmesi). Onu hatta ait olduğu yere koyun. Ziyaretçi başına sayım
yapıyorsa ona bir `reset(visitor)` yöntemi de (`Resettable`) verin;
böylece çözülen bir CAPTCHA sayımını sıfırdan başlatır. Kararlarına
`Reason.CUSTOM_RULE` verin ve hangi kuralın eşleştiğini ayrıntıda
belirtin: günlükler ikisini de gösterir ve yerleşik nedenler yerleşik
aşamalara ayrılmış kalır.

```python
from shieldon.enums.reason import Reason
from shieldon.inspection.verdict import Verdict
from shieldon.inspection.visitor import Visitor


class BlockWpLoginProbes:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.path.startswith("/wp-login.php"):
            return Verdict.deny(Reason.CUSTOM_RULE, "probe for WordPress")
        return None


pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BlockWpLoginProbes()]
)
```

Kararı bir sonraki aşamaya bırakmak için `None` döndürün. Hiçbir aşama
karar vermediğinde hattın kararı, eylemi `Action.ALLOW` olan
`Verdict.undecided_allow()` olur: bir kararı `is_allowed()` ile veya
`action` değeriyle test edin, asla `Verdict.allow()` ile karşılaştırarak
değil.

Bir aşama her istekte, isteğin iş parçacığında çalışır: onu hafif tutun
ve yavaş olan her şeyi (bir veritabanı, DNS) bir önbelleğin arkasında
tutun. Sınıflandıramadığı bir istek için istisna fırlatmamalıdır; istisna
fırlatan bir aşama isteği başarısız kılar, çünkü güvenlik duvarı kapalı
(fail-closed) davranır.

### Aşamanızı tanımlamak {#describing-your-stage}

Ona bir ad, bir açıklama, seçeneklerini ve neye karar verdiğini vermek
için bunun yerine `DescribedStage` sınıfından türetin: sınıf yöntemi
`describe()` aşama oluşturulmadan okunur, dolayısıyla kapalı olan bir
aşamanın hiçbir maliyeti yoktur. Kimlik (id), saklanan bir sıralamanın
adlandırdığı değerdir (bir küçük harf, ardından küçük harfler, rakamlar,
`_`, `.` ve `-`, en fazla 64 karakter); bu yüzden yayımlandıktan sonra
onu değiştirmeyin. [Sıralama denetimi](rule-components.md#the-order-check)
aşamayı türüne, kararlarına ve maliyetine göre değerlendirir.

```python
from shieldon.enums.action import Action
from shieldon.enums.stage_cost import StageCost
from shieldon.enums.stage_kind import StageKind
from shieldon.inspection.described_stage import DescribedStage
from shieldon.inspection.stage_description import StageDescription


class BlockCountries(DescribedStage):
    def __init__(self, country_of, blocked: set[str]) -> None:
        self._country_of = country_of  # your GeoIP lookup: an address to a country code
        self._blocked = blocked

    @classmethod
    def describe(cls) -> StageDescription:
        return StageDescription(
            id="app.countries",
            name="Countries",
            description="Denies requests from the blocked countries. One GeoIP lookup in memory.",
            kind=StageKind.RULE,
            verdicts=[Action.DENY],
            cost=StageCost.MEMORY,
            settings=["app.countries."],
            translations={"zh_TW": {"name": "國家"}},
        )

    def inspect(self, visitor: Visitor) -> Verdict | None:
        country = self._country_of(visitor.ip)
        if country in self._blocked:
            return Verdict.deny(Reason.CUSTOM_RULE, f"country {country}")
        return None


stage = BlockCountries(lambda ip: "XX", {"XX"})
```

`settings`, kendi yönetim sayfanızın aşamanın yanında göstermesi için,
aşamanın seçenekleri olan çalışma zamanı ayarlarının
([kendi ayarlarınız](#your-own-settings)) anahtar öneklerini listeler.
`StageCost.MEMORY`, `PipelineTrial`'a aşamayı örnek bir istek üzerinde
çalıştırabileceğini söyler; bunu yalnızca aşama yalnızca isteği okuyor
ve hiçbir şey saklamıyorsa belirtin.

### Yasaklama istemek {#asking-for-a-ban}

Bir aşama, honeypot ve tarayıcı yoklamalarının yaptığı gibi güvenlik
duvarından ziyaretçiyi yasaklamasını isteyebilir:
`Verdict.deny(reason, ban=BanRequest.for_seconds(3600))` (veya
`BanRequest.for_good()`) döndürün ve onu `bans=True` ile tanımlayın;
böylece sıralama denetimi, aşama ziyaretçileri geçiren bir aşamanın
üstünde çalıştığında uyarır.
`BanRequest.for_seconds(3600).waiting_for(3, 600)`, adresten 600 saniye
içinde gelen bu türden üçüncü isteği bekler; sayım `RequestedBans`'e
verdiğiniz sayaç deposunda tutulur. Dahili bir adres hiçbir zaman
yasaklanmaz ve manuel bir yasaklamanın yerine geçilmez. Yasaklama için
`stage_ban` olarak [uyarı](alerts.md) gönderilir; süresiz bir yasaklama
[uç güvenlik duvarlarına](edge-firewalls.md) gönderilir.

```python
from shieldon.inspection.ban_request import BanRequest
from shieldon.rules.requested_bans import RequestedBans


class BanXmlRpc:
    def inspect(self, visitor: Visitor) -> Verdict | None:
        if visitor.normalized_path == "/xmlrpc.php" and visitor.method == "POST":
            ban = BanRequest.for_seconds(3600).waiting_for(3, 600)
            return Verdict.deny(Reason.CUSTOM_RULE, "xmlrpc", ban=ban)
        return None


firewall = Firewall(
    InspectionPipeline([IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), BanXmlRpc()]),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

## Kendi CAPTCHA'nız {#your-own-captcha}

Bir sürücü, doğrulama formuna konacak alanların HTML'ini döndüren
`form(visitor, options)` ve gönderilen alanların onu çözüp çözmediğini
söyleyen `verify(visitor, input)` yöntemlerine sahip herhangi bir
nesnedir (`CaptchaInterface` sözleşmesi). Formu bir stil sayfası
gerektiriyorsa `HasStyles` sınıfından (tek yöntem, `styles()`) türetin;
ara yazılım bunu doğrulama sayfasının `<head>` bölümüne koyar. Onu
`Guard`'a diğer sürücüler gibi verin:

```python
from collections.abc import Mapping

from shieldon.captcha.form_options import FormOptions


class QuestionCaptcha:
    """A question only a person who read the page could answer."""

    def form(self, visitor: Visitor, options: FormOptions) -> str:
        label = options.text("question.label", "What is the name of this site?")
        return f'<label>{label} <input name="answer" required></label>'

    def verify(self, visitor: Visitor, input: Mapping[str, object]) -> bool:
        return str(input.get("answer", "")).strip().lower() == "example"


guard = Guard(firewall, captcha=QuestionCaptcha(), resolve=ResolveChallenge(rules, pipeline))
```

Gerçek bir sürücü, kendi sunucunuzda barındırılan sürücülerin imzalı
belirteçleri ve sayaç deposuyla yaptığı gibi, yanıtını ziyaretçiye bağlar
ve onu yalnızca bir kez kullandırır; forma koyduğu her şeyi kaçışlar
(escape).

## Kendi ayarlarınız {#your-own-settings}

Kendi seçeneklerinizi çalışma zamanında düzenlenebilir kılmak için
şemaya ayarlar ekleyin; bunlar Shieldon'ın ayarları gibi denetlenir:

```python
from shieldon.enums.setting_type import SettingType
from shieldon.settings.setting import Setting
from shieldon.settings.settings_schema import SettingsSchema

schema = SettingsSchema.defaults().with_settings(
    Setting("app.countries.blocked", SettingType.STRINGS),
    Setting("app.max_items", SettingType.INT, min=1, max=10),
)
```

Şemayı `Settings.resolve()` ve `UpdateSettings`'e verin; bkz.
[Çalışma zamanı ayarları](configuration.md#run-time-settings).

## Diğer depolar {#other-stores}

Her depo bir sözleşmedir (`shieldon.contracts` içinde bir
`typing.Protocol`), bu yüzden kendi deponuz için bir temel sınıfa gerek
yoktur:

| Sözleşme | Shieldon'ınkiler | Ne tutar |
|---|---|---|
| `RuleRepository` | `SqlRuleRepository`, `InMemoryRuleRepository` | Yasaklamalar ve izinler. |
| `LogRepository` | `SqlLogRepository`, `InMemoryLogRepository` | Engellenen istekler. |
| `SettingsRepository` | `SqlSettingsRepository`, `InMemorySettingsRepository` | Çalışma zamanı ayarları. |
| `EdgeStateRepository` | `SqlEdgeStateRepository`, `InMemoryEdgeStateRepository` | Uç senkronizasyonunun çalıştırmaları. |
| `CounterStore` | `SqlCounterStore`, `CacheCounterStore`, `InMemoryCounterStore` | Sayaçlar ve havuzlar. |
| `Cache` | yok: kendi önbelleğiniz üzerinde bir tane yazın, bkz. [Depolama](storage.md#a-cache-of-your-own) | `CacheCounterStore` ve `CachedResolver`'ın tuttukları. |
| `ComponentRepository` | yok | [Bileşenler](rule-components.md#components-built-from-data). |
| `HostnameResolver` | `SystemResolver`, `CachedResolver` | DNS sorguları. |
| `EventDispatcherInterface` | `EventDispatcher` | Olaylar: `dispatch(event)` yöntemine sahip herhangi bir nesne. |

Test paketi, Shieldon'ın sunduğu her depo üzerinde aynı sözleşme
testlerini çalıştırır; paketin deposundan bunları kendi deponuz üzerinde
de çalıştırın.

## Ayrıca bakınız {#see-also}

- [Nasıl çalışır](how-it-works.md): aşamanızın katıldığı hat.
- [Kural bileşenleri](rule-components.md): sıralama denetimi ve deneme
  çalıştırması.
- [PORTING.md](../../../PORTING.md): bu sürümün PHP kaynağını nasıl izlediği.
