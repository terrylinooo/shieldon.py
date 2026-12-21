# Nasıl çalışır

[Tüm dokümantasyon](README.md)

Bu sayfa Shieldon'un bir istekle ne yaptığını açıklar: kullandığı terimler,
savunma yaptığı katmanlar, her isteğin geçtiği denetim hattı, verebileceği
kararlar, bunlara ulaşan kurallar ve filtreler ile ardından gelen
yasaklamalar. Buradan bağlantı verilen sayfalar her parçayı ayrıntılı olarak
ele alır.

## Terimler {#terms}

| Terim | Anlamı |
|---|---|
| Aşama | Denetim hattının bir adımı: bir kural veya bir filtre. |
| Kural | İsteğin nasıl göründüğüne (adresi, user agent'ı, başlıkları, yolu) göre karar veren bir aşama. |
| Filtre | İstemcinin zaman içindeki davranışına (sayaçlarına) göre karar veren bir aşama. |
| Bileşen | Kod yerine veriden (koşullar ve bir eylem) oluşturulan bir aşama; bkz. [Kural bileşenleri](rule-components.md). |
| Karar | Bir aşamanın verdiği hüküm: allow, deny, challenge veya queue. |
| Engellenen | allow dışında herhangi bir karar alan istek. |
| Güvenilir tarayıcı | DNS ile doğrulanan bir arama motoru tarayıcısı (Google, Bing ve diğerleri). |
| Geçici yasaklama | Bir aşama (genellikle bir filtre) ziyaretçiye doğrulama (challenge) sunduğunda başlayan yasaklama; bir süre sonra veya ziyaretçi CAPTCHA'yı çözdüğünde sona erer. |
| Kalıcı yasaklama | Kendi kendine asla bitmeyen ve CAPTCHA ile kaldırılamayan yasaklama: kademeli olarak yükseltilmiş bir yasaklama, süresi olmayan manuel bir yasaklama veya aşama tarafından istenen süresi olmayan bir yasaklama. Bunlar ve süresi olan manuel yasaklamalar [uç güvenlik duvarlarına](edge-firewalls.md) gönderilebilir. |
| Manuel yasaklama | Kodunuzun `BanIp` ile süreli veya süresiz olarak yaptığı yasaklama. CAPTCHA bunu kaldıramaz. |
| Aşama tarafından istenen yasaklama | Honeypot gibi bir aşamanın isteği reddettiğinde talep ettiği yasaklama: varsayılan olarak bir gün veya süresiz. |

## Katmanlar {#layers}

![Shieldon'un katmanları: istekler önce yasaklanan istemcileri düşüren uç engelleme listesinden (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), ardından isteğe bağlı olarak fail2ban çalıştıran sunucu katmanından, sonra da allow, deny 403, challenge CAPTCHA veya queue 503 döndüren Python uygulamanızın ASGI veya WSGI middleware'i ve denetim hattından geçer; süresi dolan yasaklamalar uygulamada kalırken kalıcı yasaklamalar (varsayılan olarak kapalı olan yükseltme yoluyla) ve manuel yasaklamalar uca gönderilir ve fail2ban için bir günlüğe yazılabilir.](../../images/layers.svg)

Shieldon katmanlar halinde savunma yapar. Dıştan içe doğru bir istek şunlarla
karşılaşır:

- **Uç (Edge).** Sunucunun önünde Cloudflare, AWS WAF, Google Cloud Armor
  veya Azure WAF. Kalıcı yasaklamalar buraya gönderilebilir, böylece yasaklı
  bir istemci sunucuya hiçbir maliyet çıkarmadan düşürülür. Bir ucun arkasında
  Shieldon, istemcinin gerçek adresini ucun başlığından okur. Bkz.
  [Uç güvenlik duvarları](edge-firewalls.md).
- **Sunucu** (isteğe bağlı). Uç ile uygulama arasında fail2ban. Shieldon
  sunucunun kendi güvenlik duvarını asla değiştirmez, ancak kendi yazacağınız
  birkaç satır kod her kalıcı yasaklamayı fail2ban'ın okuduğu bir günlüğe
  yazabilir; böylece sunucunun güvenlik duvarı istemciyi Python çalışmadan
  önce düşürür. Bu, ziyaretçilerin doğrudan ulaştığı tek bir sunucu için
  uygundur; bir ucun arkasında sunucu yalnızca ucun adresini görür. Bkz.
  [fail2ban](fail2ban.md).
- **Uygulama.** Middleware kodunuzun önünde çalışır. Kuralları isteğin nasıl
  göründüğüne, filtreleri ise istemcinin nasıl davrandığına göre karar verir;
  şüpheli bir istemciye CAPTCHA ve geçici yasaklama verilir, devam edenler ise
  kalıcı olarak yasaklanabilir.

## Denetim hattı {#the-inspection-pipeline}

![Bir isteğin denetim hattı boyunca nasıl ilerlediği: aşamalar sırayla çalışır; önce IP kuralı ve kayıtlı kurallar, ardından güvenilir tarayıcılar, honeypot, tarayıcı yoklamaları ve diğer kurallar, sonra da filtreler; karar döndüren ilk aşama sonucu belirler; allow isteği uygulamaya geçirir, deny 403 yanıtı verir, challenge bir CAPTCHA gösterir ve geçici yasaklama başlatır, queue 503 yanıtı verir; hiçbir aşamanın karar vermediği isteğe izin verilir.](../../images/pipeline.svg)

Her istek, `VisitorFactory` tarafından WSGI environ'dan veya ASGI scope'tan
oluşturulan bir `Visitor` (IP, user agent, başlıklar, oturum, yöntem, yol)
nesnesine dönüşür. `Firewall` bunu `InspectionPipeline` üzerinden geçirir:
listelediğiniz aşamalar sırayla çalışır. Karar döndüren ilk aşama sonucu
belirler; tüm aşamaları geçen ziyaretçiye izin verilir.

Shieldon'un kendi aşamalarının anlamlı olduğu sıra (`BuiltinStages.CLASSES`)
ve PHP paketinin varsayılan sırası:

| Aşama | PHP paketinin varsayılanlarında açık mı | Neye göre karar verir |
|---|---|---|
| `IpRule` | Evet | IP izin ve red listeleri. |
| `RuleListRule` | Evet | Veritabanında saklanan izinler ve yasaklamalar. |
| `TrustedBotRule` | Evet | Güvenilir tarayıcılar: DNS ile doğrulanan arama motorları. |
| `HoneypotRule` | Evet (tuzak dosyası var olana kadar hiçbir şey yapmaz) | Bir [tuzak URL](honeypot.md) isteği. |
| `ProbeRule` | Evet | [Zafiyet tarayıcılarının](scanner-probes.md) denediği bir yol. |
| `UserAgentRule` | Evet | User agent. |
| `HeaderRule` | Evet (listeleri boş başlar) | İsteğin başlıkları. |
| `RdnsRule` | Hayır | İstemcinin ters DNS adı. |
| `FrequencyFilter` | Evet | İstemcinin kaç istek gönderdiği. |
| `CookieFilter` | Hayır | İstemcinin [JavaScript çerezi](javascript-cookie.md) betiğini çalıştırıp çalıştırmadığı. |
| `RefererFilter` | Hayır | `Referer` olmadan gelen istekler. |
| `MultiSessionFilter` | Hayır | İstemci başına oturum sayısı. |
| `SessionLimitFilter` | Hayır | Aynı anda çevrimiçi olan ziyaretçiler. |

Python'da denetim hattı tam olarak listelediğiniz aşamaları içerir. Kuralları
filtrelerin önünde tutun: izin verilen bir IP veya güvenilir bir tarayıcı,
kendi kuralından sonraki tüm aşamaları atlar. `OrderJudge` bir sıralamayı
denetler ve bulduğu hataları adlandırır; bkz.
[Kural bileşenleri](rule-components.md#the-order-check). Hiçbir aşamanın karar
vermediği bir istek `Verdict.undecided_allow()`, yani bir izin (allow) alır:
bir kararı `verdict.is_allowed()` ile test edin, asla `Verdict.allow()` ile
karşılaştırarak değil.

## Kararlar {#verdicts}

| Karar | Ziyaretçinin middleware'den aldığı yanıt |
|---|---|
| allow | Uygulamanız. |
| deny | 403 sayfası. |
| challenge | Bir [CAPTCHA](captcha.md) içeren 403 sayfası. Bunu çözmek ziyaretçinin geçici yasaklamasını kaldırır, sayaçlarını sıfırlar ve onu istediği sayfaya geri gönderir. |
| queue | Sitenin yoğun olduğunu söyleyen 503 sayfası (çevrimiçi sınırı). |

Engelleme sona erdiğinde `Retry-After` 403 sayfalarıyla da bilerek gönderilir:
geçici bir yasaklama sona erer ve bu, istemcilerin "daha sonra tekrar gel"
anlamı için halihazırda okuduğu başlıktır. Bir filtreyi yeni tetiklemiş bir
ziyaretçi için bu süre, filtre penceresinin değil geçici yasaklamanın
uzunluğudur.

`DefaultPages(show_reason=True)` geçmedikçe dahili neden kodları
(`minutely_limit` gibi) asla gösterilmez: destek için kullanışlıdır, ancak bir
kazıyıcıya (scraper) hangi sınırı aştığını söyler. Bkz.
[Yapılandırma](configuration.md#the-pages-visitors-see).

## Kurallar {#rules}

**Kurallar** isteğin nasıl göründüğüne göre karar verir:

- `IpRule`: IPv4 ve IPv6 adresleri ile CIDR aralıkları. İzin listesi kazanır;
  `deny_all=True` izin verilmeyen herkesi reddeder.
- `RuleListRule`: veritabanında saklanan izinler ve yasaklamalar (manuel
  izinler ve yasaklamalar, geçici yasaklamalar, aşamaların istediği
  yasaklamalar). Geçici yasaklamaları kalıcı yasaklamalara dönüştürmek için
  ona bir `Escalation` verin (aşağıya bakın).
- `TrustedBotRule`: Google, Bing, Yahoo, Yandex, Facebook ve Twitter ile
  eklediğiniz herhangi bir tarayıcı; ters ve ileri DNS ile doğrulanır.
  Güvenilir bir tarayıcıya izin verilir; onların user agent'ını kullanan
  taklitçiler reddedilir. Her sonuç adres başına hatırlanır ve yeni adresler
  istemci başına ve toplamda bir arama bütçesi içinde doğrulanır; böylece sahte
  tarayıcı seli tüm çalışanları DNS sorgularında tutamaz.
- `HoneypotRule`: tuzak URL isteyen bir istemciyi yasaklar; bkz.
  [Honeypot](honeypot.md).
- `ProbeRule`: `/.env` veya `/wp-login.php` gibi zafiyet tarayıcılarının
  denediği yolları reddeder ve denemeye devam eden istemciyi yasaklar; bkz.
  [Tarayıcı yoklamaları](scanner-probes.md).
- `UserAgentRule`: reddedilecek user agent parçaları ve isteğe bağlı olarak
  boş bir user agent.
- `HeaderRule`: reddedilecek başlık değerleri ve bir isteğin sahip olması
  gereken, her tarayıcının gönderdiği başlıklar.
- `RdnsRule`: listelediğiniz alan adları altındaki ana bilgisayar adlarını ve
  isteğe bağlı olarak ana bilgisayar adı olmayan veya ana bilgisayar adı geri
  çözümlenmeyen istemcileri reddeder. Arama bütçesi olmadan her istekte DNS
  sorgusu yapar (ona bir `CachedResolver` verdiğinizde adres başına önbelleğe
  alınır), bu nedenle yalnızca bunu sınırlayan bir şeyin (CDN veya vekil
  sunucu hız sınırı gibi) arkasında kullanın.

[Yapılandırma](configuration.md#the-stages) her kuralın seçeneklerini listeler.

## Filtreler {#filters}

**Filtreler** her istemcinin ne yaptığını sayar ve sınırı aşan bir istemciye
doğrulama (challenge) sunar:

- `FrequencyFilter`: saniye, dakika, saat ve gün başına istek sayısı
  (varsayılan olan `None` bir sınırı kapatır).
- `CookieFilter`: JavaScript tarafından ayarlanan bir çerez; bkz.
  [JavaScript çerezi](javascript-cookie.md).
- `RefererFilter`: `Referer` başlığı olmayan istekler.
- `MultiSessionFilter`: istemci başına farklı oturum sayısı. Middleware'e bir
  `session_id` fonksiyonu verin; bkz.
  [Middleware ve framework'ler](middleware.md#sessions).
- `SessionLimitFilter`: aynı anda çevrimiçi olan ziyaretçi sayısı. Sınırı
  aşan bir ziyaretçiye doğrulama yerine kuyruk verilir (503). Ziyaretçiler
  oturuma göre sayılır, bu nedenle oturum çerezini bırakan bir bot her istekte
  yeni bir yer kapar: frekans filtresini önünde tutun.

Bir istemci, bir IPv4 adresi veya bir IPv6 ağıdır (varsayılan olarak `/64`,
`ipv6_prefix`). Sayaçlar, her çalışanın paylaşması gereken sayaç deposunda
tutulur: `SqlCounterStore` veya kendi önbelleğiniz üzerinde
`CacheCounterStore`. Bkz. [Depolama](storage.md#counter-stores).

## Yasaklamalar {#bans}

- **Geçici yasaklamalar.** `Firewall`'a bir `TemporaryBans` verin; bir
  aşamanın (genellikle bir filtrenin) doğrulama sunduğu ziyaretçi onun
  `seconds` değeri (bir saat) boyunca yasaklanır ve çözene veya yasaklama
  bitene kadar her istekte CAPTCHA görür. Bu olmadan doğrulama yalnızca
  tetiklenen pencere süresi boyunca sürer.
- **Yükseltme** (`RuleListRule`'a bir `Escalation` vermedikçe kapalıdır).
  Hızlı aralıklarla istek göndermeye devam eden yasaklı bir ziyaretçi kalıcı
  olarak yasaklanır: `attempts` (10) istek, her biri bir öncekinden en fazla
  `within` (5) saniye sonra; `reset_after` (1.800) saniyeden uzun bir duraklama
  sayacı sıfırlar. Yasaklı bir ziyaretçinin her isteği için bir veritabanı
  yazma işlemine mal olur. Bunu dikkatle kullanın: kalıcı bir yasaklama asla
  sona ermez ve insanlar da bunu tetikleyebilir (doğrulama sayfasını yenileyen
  biri, görünüm başına birkaç istek atan tek sayfa bir uygulama, tek bir
  paylaşılan IP arkasındaki birçok kullanıcı, bir bağlantıyı birkaç kez çeken
  sosyal medya tarayıcıları). CAPTCHA'ya verilen yanıtlar sayılmaz:
  middleware doğrulama formunu denetlemeden alır.
- **Manuel yasaklamalar** `BanIp` ile yapılır ve `UnbanIp` ile kaldırılır;
  bkz. [Yasaklamalar, izinler ve temizlik](actions.md). CAPTCHA bunları
  kaldıramaz.
- **Bir aşamanın istediği yasaklamalar.** [Honeypot](honeypot.md) ve
  [tarayıcı yoklamaları](scanner-probes.md), `Firewall`'a verdiğiniz
  `RequestedBans` aracılığıyla istemciyi varsayılan olarak bir günlüğüne
  kendileri yasaklar; [kendi aşamanız](extending.md#asking-for-a-ban) da bunu
  yapabilir.

```python
from shieldon.rules.escalation import Escalation
from shieldon.rules.requested_bans import RequestedBans

pipeline = InspectionPipeline(
    [
        IpRule(allow=config.IP_ALLOW),
        RuleListRule(rules, clock, Escalation(attempts=10, within=5, reset_after=1800)),
        # ...
    ]
)
firewall = Firewall(
    pipeline,
    temporary_bans=TemporaryBans(rules, clock, seconds=3600),
    requested_bans=RequestedBans(rules, clock, counters),
)
```

Yasaklamalar `RuleListRule` tarafından okunur. Denetim hattında o olmadan
geçici yasaklamalar yine kaydedilir ancak hiçbiri uygulanmaz, bu yüzden
`TemporaryBans` nesnesini de dışarıda bırakın. Kalıcı yasaklamalar
[uç güvenlik duvarlarına](edge-firewalls.md) ve [fail2ban](fail2ban.md)
uygulamasına gönderilebilir.

## Ayrıca bakınız {#see-also}

- [Kural bileşenleri](rule-components.md): aşamaları sıralama, açıp kapatma ve
  veriden kendi bileşenlerinizi oluşturma.
- [Yapılandırma](configuration.md): kuralların, filtrelerin ve yasaklamaların
  her seçeneği.
- [Bilinen sınırlamalar](known-limitations.md).
