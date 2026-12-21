# Kural bileşenleri

[Tüm dokümantasyon](README.md)

PHP paketinde yönetim panelinin Kural bileşenleri sayfası denetim
aşamalarını sıralar, açıp kapatır ve kod yazmadan yeni bileşenler
oluşturur. Python sürümünde panel yoktur, ancak o sayfanın dayandığı her
parça pakette bulunur; böylece aynı imkânı kendi yöneticilerinize
sunabilir veya her şeyi kodda tutabilirsiniz. Bu sayfa sıranın nereden
geldiğini, bir sırayı değerlendiren sıralama denetimini, sırayı çalışma
anında değiştirmeyi, veriden oluşturulan bileşenleri ve bir isteği denetim
hattında deneyen deneme çalıştırmasını (dry run) kapsar. Aşamaların kendileri
için bkz. [Nasıl çalışır](how-it-works.md).

## Sıra nereden gelir {#where-the-order-comes-from}

En basit denetim hattı, `InspectionPipeline`'a verdiğiniz listedir:
aşamalar o sırayla çalışır ve dışarıda bıraktığınız bir aşamanın hiçbir
maliyeti yoktur. Sıranın dağıtım yapmadan değişebilmesi için denetim
hattını bunun yerine bir `PipelineLayout` olarak tanımlayın: yapılandırdığınız
aşamalar, Shieldon'un kendi aşamaları (`BuiltinStages.CLASSES`) ve
bileşenleriniz, üzerlerine üç çalışma anı ayarında saklananlarla birlikte:

- `pipeline.order`: sıra; yalnızca varsayılandan farklı olduğunda
  saklanır.
- `pipeline.enabled` ve `pipeline.disabled`: varsayılanlarına karşı açılan
  veya kapatılan aşamalar. Hiç değiştirilmemiş bir aşama yapılandırmayı
  izlemeye devam eder.

Düzeni her oluşturduğunuzda bunlar yapılandırmayla birleştirilir:

- Hiçbir şey saklanmamışsa, yapılandırılmış aşamalar kendi sıralarında
  çalışır. Yapılandırmanın dışarıda bıraktığı Shieldon'un kendi aşamaları
  da varsayılan sırada kendilerinden önce gelen yerleşik aşamadan sonra,
  kapalı olarak listelenir; bileşenler ise ilk filtreden önce, kapalı
  olarak gelir.
- Saklanmış bir sıra korunur. Sonradan eklenen bir aşama (yapılandırmaya
  eklenen bir sınıf, yeni bir bileşen) varsayılan sırada kendisinden önce
  gelen aşamadan sonraya yerleştirilir; artık var olmayan bir aşama
  dışarıda bırakılır ve `layout.unknown` içinde listelenir.
- `pipeline.disabled` içindeki bir aşama kapalıdır, `pipeline.enabled`
  içindeki açıktır ve diğerleri yapılandırma onları listelediğinde
  açıktır.

```python
from shieldon.components.component_stage import ComponentStage
from shieldon.enums.stage_source import StageSource
from shieldon.inspection.rules.probe_rule import ProbeRule
from shieldon.inspection.rules.trusted_bot_rule import TrustedBotRule
from shieldon.pipeline.builtin_stages import BuiltinStages
from shieldon.pipeline.pipeline_entry import PipelineEntry
from shieldon.pipeline.pipeline_layout import PipelineLayout
from shieldon.probes.default_catalogue import DefaultCatalogue
from shieldon.probes.probe_catalogue import ProbeCatalogue
from shieldon.settings.settings import Settings
from shieldon.settings.settings_schema import SettingsSchema
from shieldon.storage.sql.sql_settings_repository import SqlSettingsRepository

schema = SettingsSchema.defaults()
store = SqlSettingsRepository(db)
settings = Settings.resolve({}, store.all(), schema)

# How each stage is built when it is switched on.
factories = {
    IpRule: lambda: IpRule(allow=config.IP_ALLOW),
    RuleListRule: lambda: RuleListRule(rules, clock),
    ProbeRule: lambda: ProbeRule(ProbeCatalogue(DefaultCatalogue.groups())),
    UserAgentRule: lambda: UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
    FrequencyFilter: lambda: FrequencyFilter(counters, clock, per_second=5, per_minute=60),
}


def entry(stage_class: type) -> PipelineEntry:
    return PipelineEntry(stage_class.describe(), StageSource.BUILTIN, True, stage_class)


layout = PipelineLayout.arrange(
    [entry(stage_class) for stage_class in factories],  # configured, in this order
    [entry(stage_class) for stage_class in BuiltinStages.CLASSES],
    [],  # components, below
    settings.get("pipeline.order"),
    settings.strings("pipeline.enabled"),
    settings.strings("pipeline.disabled"),
)


def build(entry: PipelineEntry):
    if entry.component is not None:
        return ComponentStage(entry.component)
    return factories[entry.stage_class]()


pipeline = InspectionPipeline([build(entry) for entry in layout.enabled()])
```

Yalnızca açık olan aşamalar oluşturulur; bu yüzden kapalı bir aşamanın
yapıcısı hiç çalışmaz ve bozuk seçenekleri bir isteği bozamaz.
`layout.entries` açık ya da kapalı her aşamayı açıklamasıyla (bir ad,
neye karar verdiği, bir istekte neye mal olduğu) listeler; kendi yönetim
sayfanızın göstereceği de budur. Kendi aşamanızın `PipelineEntry`
nesnesine kaynak olarak `StageSource.APP` verin.

## Sıralama denetimi {#the-order-check}

`OrderJudge().judge(layout, temporary_bans)` açık olan aşamaları sırasıyla
değerlendirir ve bulgularını döndürür; `finding.is_error()` hangilerinin
reddedilmesi gerektiğini söyler. Yalnızca ne olduklarını belirten aşamalar
([`DescribedStage`](extending.md#describing-your-stage)) değerlendirilir.

```python
from shieldon.pipeline.order_judge import OrderJudge

for finding in OrderJudge().judge(layout, temporary_bans=True):
    print(finding.severity().value, finding.problem.value, finding.stage, finding.other)
```

Bazı kurallar, ne yaptığını söylemesine göre her aşamaya uygulanır:

| Bulgu | Tür | Nedeni |
|---|---|---|
| İzin verebilen bir aşama bir filtrenin altında çalışıyor | Shieldon'un kendi aşamaları için hata, bir bileşen veya uygulama aşaması için uyarı | İçeri aldığı ziyaretçi önce sayılır ve doğrulamaya (challenge) düşebilir. Bir bileşen bunu kasten yapıyor olabilir (herkesi say, sonra bir API'yi çerez denetiminden geçir). |
| Reddeden veya doğrulama sunan (filtre olmayan ve izin veremeyen) bir aşama bir filtrenin altında çalışıyor | uyarı | İstek önce sayılır ve filtre bunun yerine ona doğrulama sunabilir veya yasaklayabilir. |
| İzin veremeyen bir DNS sorgusu, reddeden daha ucuz bir aşamadan önce çalışıyor | uyarı | Ucuz aşamanın reddedeceği istek bir DNS sorgusu maliyetine yol açar. |
| Tüm aşamalar kapalı | uyarı | Her istek içeri geçirilir. |

Diğerleri ise bir yöneticinin Shieldon'un kendi aşamalarından
beklediklerini kimliklerine (id) göre korur:

| Bulgu | Tür | Nedeni |
|---|---|---|
| Saklanan kurallar (`rule_list`), IP kuralı ve izin verebilen bir aşama (bir sonraki satır) dışında engelleyen (filtre olmayan) bir aşamanın altında çalışıyor | hata | `AllowIp` ile izin verilen bir adres yine de engellenebilir. |
| IP kuralı dışında izin verebilen bir aşama saklanan kuralların üstünde çalışıyor | güvenilir tarayıcılar için hata, bir bileşen veya uygulama aşaması için uyarı | İçeri aldığı kişi manuel ve geçici yasaklamaları atlar. |
| IP kuralı (`ip`), saklanan kurallar dışında engelleyen bir aşamanın altında çalışıyor | hata | İzin listesi artık önceliği kazanamaz. |
| Saklanan kurallar IP kuralının üstünde çalışıyor | uyarı | Bir yasaklama IP izin listesine üstün gelir. |
| İzin verebilen bir bileşen veya uygulama aşaması IP kuralının üstünde çalışıyor | uyarı | İçeri aldığı kişi IP red listesini atlar. |
| IP kuralı, saklanan kurallar ve yasaklama isteyen bir aşama dışında engelleyen (filtre olmayan) ve izin veremeyen bir aşama güvenilir tarayıcıların üstünde çalışıyor | uyarı | Eşleştiği gerçek bir arama motoru doğrulanmadan önce engellenir. |
| Yasaklama isteyen bir aşama (honeypot, tarayıcı yoklamaları), IP kuralı ve saklanan kurallar dışında izin verebilen bir aşamanın üstünde çalışıyor | uyarı | O aşamanın içeri alacağı biri (örneğin güvenilir bir tarayıcı) bunun yerine yasaklanır. |
| Çevrimiçi sınırı üstünde frekans filtresi olmadan çalışıyor | uyarı | Çerezini bırakan bir bot her istekte yeni bir yer kapar. |
| Geçici yasaklamalar açıkken saklanan kurallar kapalı | uyarı | Yasaklamalar saklanır ancak hiçbiri uygulanmaz. |

Bu nedenle [honeypot'u](honeypot.md#where-it-sits-in-the-order) ve
[tarayıcı yoklamalarını](scanner-probes.md#hits-that-do-not-ban) IP
kuralının, saklanan kuralların ve güvenilir tarayıcıların altında tutun.

Güvenlik duvarını gevşeten uyarılar (saklanan kuralların veya IP
kuralının üstünde izin verebilen bir bileşen ya da uygulama aşaması,
geçici yasaklamalar açıkken saklanan kuralların kapalı olması, tüm
aşamaların kapalı olması) bunu `finding.problem.needs_confirmation()` ile
belirtir: kendi yönetim sayfanız, PHP panelinin yaptığı gibi, bunları
kaydetmeden önce parolayı yeniden istemelidir.

## Sırayı çalışma anında değiştirme {#changing-the-order-at-run-time}

`ArrangePipeline` yeni bir sırayı ve açma/kapama durumlarını saklar: önce
değerlendirme çalışır, hata içeren bir sıra `PipelineRefused` fırlatır
(nedenini `findings` söyler) ve hiçbir şey saklanmaz; aksi halde yalnızca
yapılandırmadan farklı olanlar
[`UpdateSettings`](configuration.md#changing-a-setting) aracılığıyla
yazılır, böylece her sunucu bunu bir sonraki istekten itibaren okur:

```python
from shieldon.actions.arrange_pipeline import ArrangePipeline
from shieldon.actions.update_settings import UpdateSettings
from shieldon.pipeline.pipeline_refused import PipelineRefused

update = UpdateSettings(store, schema, {})
order = layout.ids()  # every stage id, once, in the new order
# Every stage to switch off: those off now, and the user agent rule.
disabled = [entry.id() for entry in layout.entries if not entry.enabled] + ["user_agent"]

try:
    layout, warnings = ArrangePipeline(update)(layout, order, disabled, temporary_bans=True)
except PipelineRefused as refused:
    print([finding.problem.value for finding in refused.findings])
```

`order` her aşamayı bir kez, `disabled` ise sonrasında kapalı olacak her
aşamayı adlandırır; dışarıda bıraktığı her aşama açılır.

`layout.reset()` hiçbir şey saklanmamış haliyle düzeni,
`layout.to_settings()` ise kendi düzeniniz için saklanacak değerleri ve
unutulacak anahtarları verir. Aynı anda kaydeden iki kişinin her biri
denetimi tek başına geçebilir; yönetim sayfanız buna izin veriyorsa
değişikliğin etrafında kendi kilidinizi tutun.

## Veriden oluşturulan bileşenler {#components-built-from-data}

Bileşen, koddan değil veriden oluşturulan bir aşamadır: bir ad, ne için
olduğu, 1 ile 20 arasında koşul, bir isteğin bunların tümünü mü yoksa
herhangi birini mi karşılaması gerektiği; ardından isteğe allow, deny
veya challenge uygulanır. `ComponentStage` onu denetim hattındaki kendi
yerinde `component:<id>` olarak çalıştırır. Bir koşul yolu (eşittir,
şununla başlar, bir kalıpla eşleşir), yöntemi (method), bir başlığı
(gönderilmiş mi, eşit mi, içeriyor mu), user agent'ı (içeriyor mu, eşit
mi) veya adresi (bir IPv4 veya IPv6 aralığında mı) okur ve tersine
çevrilebilir (negated).

```python
import json

from shieldon.components.component import Component
from shieldon.components.condition import Condition
from shieldon.enums.component_action import ComponentAction
from shieldon.enums.component_match import ComponentMatch
from shieldon.enums.condition_field import ConditionField
from shieldon.enums.condition_operator import ConditionOperator

admin = Component(
    1,
    "Admin area",
    "Challenges the admin area from outside the office.",
    ComponentMatch.ALL,
    ComponentAction.CHALLENGE,
    [
        Condition(ConditionField.PATH, ConditionOperator.PREFIX, "/admin"),
        Condition(ConditionField.IP, ConditionOperator.IN_RANGE, "203.0.113.0/24", negate=True),
    ],
)

# The same component, as stored: to_dict() and from_dict() are JSON-safe.
stored = json.dumps(admin.to_dict())
admin = Component.from_dict(json.loads(stored), id=1)

pipeline = InspectionPipeline(
    [IpRule(allow=config.IP_ALLOW), RuleListRule(rules, clock), ComponentStage(admin)]
)
```

`Component.from_dict()` her şeyi denetler ve uymayan veriler için (elle
düzenlenmiş bir satır gibi) `InvalidComponent` (`field` alanı neyin yanlış
olduğunu adlandıran bir `ValueError`) fırlatır. Bir düzene katılması
için her birine bir `PipelineEntry(component.describe(), StageSource.PANEL, False,
component=component)` verin; yeni bir bileşen kapalı olarak başlar.
Bileşenleri `ComponentRepository` sözleşmesinin arkasında kendi
deponuzda tutun (en fazla 100, `Component.MAX_COMPONENTS`).

### Bir yol nasıl eşleştirilir {#how-a-path-is-matched}

- Bir isteğin yolu iki şekilde okunur, her ikisi de bir kez çözülerek
  (decode): bir yönlendiricinin eşleştirdiği gibi (`Visitor.router_path`:
  sondaki `/` kırpılır, ardından çözülür, böylece baştaki `//`, `.`, `..`
  ve kodlanmış `/` kalır) ve çözümlenmiş (resolved) haliyle
  (`Visitor.normalized_path`), bunlar daraltılarak. Yani `/%61dmin` ve
  `/admin/` her iki şekilde de `/admin` olurken, `/x/../admin`, `//admin`
  ve `/admin%2F` bir yönlendirici için başka rotalardır ve çözümlenmiş
  halde `/admin` olur. Bir izin (allow) her iki okumayı da gerektirdiğinden
  bu güvenli tarafta kalır. "Starts with" hiçbir zaman boş bir segmenti
  yolun altında saymaz, bu nedenle `/webhooks//x`, `/webhooks` altında
  değildir.
- Reddeden veya doğrulama sunan bir bileşen, koşulları iki okumadan
  herhangi birinde sağlandığında eşleşir; dolayısıyla `/x/../admin`,
  `/admin` üzerindeki bir red ile yine engellenir. İzin veren bir bileşen
  yalnızca koşullar her iki okumada da sağlandığında eşleşir; bu nedenle
  `/x/../webhooks` veya `/webhooks/../admin`, `/webhooks` için yazılmış
  bir izni ödünç alamaz. Tersine çevrilmiş (negated) bir yol koşulu da
  aynı kuralı izler.
- Bir koşulun yolu çözümlenmiş olarak yazılır (çözülmüş; `//`, `.`, `..`
  veya sondaki `/` olmadan).
- "Is" tüm yolu karşılaştırır; "starts with" bir segmentte durur, yani
  `/webhooks` hem `/webhooks` hem `/webhooks/github` ile eşleşir ama
  `/webhooksevil` ile eşleşmez; bir kalıptaki `*`, `/` dahil herhangi bir
  karakter dizisinin yerine geçer.
- `GET` yöntemi, her framework'ün bir `GET` gibi yanıtladığı `HEAD`
  yöntemini de eşleştirir.

Düzenli ifadeler (regex) yoktur, bu nedenle bir koşul yavaşlatılamaz; bir
kalıp en fazla 8 `*` tutar. Bir bileşenin engellediği istek `custom_rule`
nedenini ve ayrıntı olarak bileşenin adını alır. Bileşenler sorgu dizesini
(query string) veya gövdeyi (body) okuyamaz (bir `Visitor` ikisini de
tutmaz). Bir koşulun ifade edemediği her şey için
[kendi aşamanızı](extending.md#your-own-stage) yazın.

## Bir isteği deneyin {#try-a-request}

`PipelineTrial` örnek bir isteği bir düzende çalıştırır ve hangi aşamanın
buna karar vereceğini ve nedenini söyler. Yalnızca bellekte denetlenen
aşamalar çalışır (IP, user agent ve başlık kuralları, honeypot, tarayıcı
yoklamaları, bileşenler ve bunu belirten kendi aşamalarınız): saklanan
kurallar, güvenilir tarayıcılar, ters DNS kuralı ve filtreler atlanır;
böylece bir deneme hiçbir şey saymaz, saklamaz ve sorgulamaz.

```python
from shieldon.inspection.visitor import Visitor
from shieldon.pipeline.pipeline_trial import PipelineTrial

result = PipelineTrial(build).run(layout, Visitor("198.51.100.7", "curl/8.0", path="/.env"))

print(result["stage"], result["verdict"].action.value)  # probes deny
print(result["skipped"])  # the stages a real request could have been decided at first
for step in result["steps"]:
    print(step.stage, step.outcome.value)
```

## Ayrıca bakınız {#see-also}

- [Nasıl çalışır](how-it-works.md): aşamalar ve kararları.
- [Genişletme](extending.md): düzene ve denetime katılan kendi
  aşamalarınız.
- [Yapılandırma](configuration.md#run-time-settings): düzenin okuduğu
  ayarlar.
