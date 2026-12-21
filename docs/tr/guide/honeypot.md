# Honeypot

[Tüm dokümantasyon](README.md)

Tarayıcılar bir sitenin betiklerinden API uç noktalarını çekip dener.
Honeypot onlara bulabilecekleri bazı uç noktalar verir: derlenmiş
JavaScript'inizde gizlenmiş, ödeme, sipariş ve hesap uç noktaları gibi
görünen ve hiçbir insanın asla istemeyeceği tuzak URL'ler. Bu sayfa
bunlardan biri istendiğinde ne olduğunu, yasaklama olmadan reddedilen
istekleri, tuzakların nasıl kurulacağını ve çalışır durumda nasıl
tutulacaklarını kapsar.

![Honeypot: TrapGenerator tuzak yollarını shieldon-honeypot.json dosyasına yazar; ön yüz derlemeniz bunları derlenmiş JavaScript'e yazar; bir tuzağı isteyen tarayıcı middleware'e ulaşır, reddedilir ve yasaklanır; siteler arası bir web tarayıcısı isteği ise varsayılan olarak reddedilir ancak yasaklanmaz.](../../images/honeypot.svg)

## Bir tuzak ne yapar {#what-a-trap-does}

Bir tuzağa herhangi bir yöntemle yapılan istek reddedilir ve adres
`ban_seconds` süresince yasaklanır (bir gün; kalıcı için `None`, ki bu
onu [uç güvenlik duvarlarına](edge-firewalls.md) da gönderir; süresi
dolan bir yasaklama uygulamada kalır). `honeypot` nedenini alır ve
`honeypot_ban` olarak [uyarı](alerts.md) gönderilir. Aşama yalnızca
yasaklamayı ister: saklanması için `Firewall`'a bir `RequestedBans`
verin.

## Yasaklamayan istekler {#hits-that-do-not-ban}

Bazı istekler yasaklama olmadan reddedilir, böylece kimse honeypot'u
kendi ziyaretçilerinize karşı kullanamaz:

- Sitenin kendi betiğinin yaptığı bir fetch olmayan web tarayıcısı
  isteği: yalnızca `Sec-Fetch-Site` `same-origin` (veya `none`),
  `Sec-Fetch-Dest` `empty`, `Sec-Fetch-Mode` `cors` (veya `same-origin`)
  olan ve `Sec-Purpose` içermeyen istekler yasaklanır. Başka bir sitede
  bir tuzağı işaret eden bir `<img>`, bir tuzağa verilen bağlantı ve
  kullanıcılarınızın gönderdiği HTML'deki bir `<a ping>` veya
  `<link rel=prefetch>` kimseyi yasaklatmaz. Bu başlıkların hiçbirine
  sahip olmayan bir istek (tarayıcılar, betikler, komut satırı
  istemcileri), `Sec-Purpose` (bir prefetch veya prerender) göndermediği
  sürece yasaklanır.

  Başlıklar istemcinin kendi beyanıdır: her istekle
  `Sec-Fetch-Site: cross-site` gönderen bir tarayıcı yasaklamadan
  kurtulur. Bir tuzağa yaptığı her istek yine reddedilir, ancak adresi
  sitenin geri kalanı için yasaklanmaz. Yine de yasaklamak için
  `ban_cross_site=True` verin: o zaman `Sec-Fetch-Site: cross-site` veya
  `same-site` diyen bir istek, diğer başlıkları ne derse desin yasaklatır.
  Bedeli, varsayılanın önlediği saldırıdır: ziyaretçilerinizin açtığı
  herhangi bir sayfa bir `<img>` içine bir tuzak koyup onları
  yasaklatabilir. Bir tuzak betiklerinizde gizlidir, bu yüzden bir
  sayfanın onu bulmak için paketinizi okuması gerekir; bkz.
  [Başka siteler için yapılan istekleri yasaklama](cross-site-bans.md).
- Dahili bir adres (loopback, private, CGNAT). `VisitorFactory`'nin
  güvenmediği bir vekil sunucunun (proxy) arkasında her istemci vekil
  sunucu gibi görünür; onu yasaklamak herkesi yasaklamak olur. Önce vekil
  sunucularınıza güvenin; bkz.
  [Kurulum](installation.md#behind-a-cdn-or-a-load-balancer).

## Kurulum {#setting-it-up}

1. Tuzak dosyasını bir kez oluşturun ve uygulamayla birlikte commit'leyin:

   ```python
   from shieldon.honeypot.trap_file import TrapFile
   from shieldon.honeypot.trap_generator import TrapGenerator

   traps = TrapFile("/srv/myapp/shieldon-honeypot.json")
   # 12 traps around the default keywords (payment, order, paypal, invoice, ...),
   # leaving out any path your app already serves.
   traps.write(TrapGenerator().generate(12, allowed=lambda path: not path.startswith("/api/")))
   # Or your own keywords:
   traps.write(TrapGenerator().generate(20, ["paypal", "invoice"]))
   ```

   Bu işlem `/api/v2/payments/paypal/capture/8f3a1c` veya
   `/billing/invoices/2210984/pdf` gibi yolları, her biri için bir adla
   (`paymentsPaypalCapture`) birlikte yazar. `allowed` bir yolun
   kullanılıp kullanılamayacağını söyler: uygulamanızın sunduğu yolları
   reddedin, üreteç bir başkasını oluşturur.

2. Yolları derlenmiş JavaScript'inize, tarayıcıların baktığı ve hiçbir
   sayfanın çağırmadığı bir yere koyun. Dosya düz JSON'dır; derleme
   sırasında okuyun ve paketinizin içe aktardığı bir modül yazın, örneğin
   bir uç nokta haritası:

   ```python
   import json
   from pathlib import Path

   trap_set = traps.load()  # None when the file is missing or unusable
   endpoints = {trap.name: trap.path for trap in trap_set.traps}
   Path("/srv/myapp/assets/endpoints.js").write_text(
       "export const endpoints = " + json.dumps(endpoints, indent=2) + ";\n"
   )
   ```

   Bunu sayfalarınızın yüklediği bir betikten içe aktarın (ve paketleyicinin
   onu tutması için ona başvurun); böylece betiği okuyan her tarayıcının
   uç nokta sanacağı dizeler olarak yer alır. Bu kod asla çağrılmaz:
   hiçbir istek yapmaz.

3. `HoneypotRule` aşamasını denetim hattına IP kuralının ve saklanan
   kuralların altına koyun ve `Firewall`'a bir `RequestedBans` verin:

   ```python
   from shieldon.inspection.rules.honeypot_rule import HoneypotRule
   from shieldon.rules.requested_bans import RequestedBans

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           # None bans for good. No crawler is spared: pass crawlers
           # (TrustedBot.defaults()) only with a TrustedBotRule above that denies impostors.
           HoneypotRule(traps, ban_seconds=86400),
           # ...
       ]
   )

   firewall = Firewall(
       pipeline,
       temporary_bans=TemporaryBans(rules, clock, seconds=3600),
       requested_bans=RequestedBans(rules, clock),
   )
   ```

4. Tuzak dosyasıyla birlikte dağıtım yapın. Middleware her isteği görür,
   bu yüzden rotalarınız ne olursa olsun bir tuzak aşamaya ulaşır; hiçbir
   rota gerekmez. [Birden fazla sunucuda](several-servers.md), dosya kod
   gibi her dağıtımla birlikte gönderilir.

## Tuzakları yönetme {#managing-the-traps}

Süreç için tek bir `TrapFile` tutun: dosyayı bir kez okur ve dosya aynı
kaldığı sürece okuduğunu saklar, böylece her istek yalnızca bir `stat()`
çağrısına mal olur. `traps.problem()` bir dosyanın neden kullanılamadığını
söyler (eksik, okunamıyor, geçerli bir tuzak kümesi değil);
`traps.load()` asla istisna fırlatmaz ve tuzak olmadan aşama herkesi
içeri alır.

Tuzakları döndürmek (rotate) için yeni bir dosya yazın, ön yüzü yeniden
derleyin ve ikisini birlikte dağıtın. Aşama yeni bir dosyayı bir sonraki
istekte okur. Bir istek, harf büyüklüğü ve yöntemi ne olursa olsun, sorgu
dizesi ve sondaki `/` atılarak bir tuzakla eşleşir.

## Sırada nerede yer alır {#where-it-sits-in-the-order}

`HoneypotRule` aşamasını IP kuralının, saklanan kuralların ve güvenilir
tarayıcıların altında tutun (aksi halde
[sıralama denetimi](rule-components.md#the-order-check) uyarır): izin
verilen bir adres ve betikleri işleyip bulduğu bir URL'yi izleyebilen
güvenilir bir tarayıcı bu aşamayı atlar.

Güvenilir tarayıcılar aşamasının doğrulayamadığı (sorgu bütçesi tükendiği
veya DNS başarısız olduğu için) bir tarayıcının user agent'ını (verdiğiniz
`crawlers` listesinden birini) iddia eden bir istemci en fazla 10 dakika
yasaklanır; o aşama üstte olmadan iddiayı hiçbir şey denetlemez, bu
yüzden `crawlers` listesini boş bırakın; istemci de herkes gibi
yasaklanır. Halihazırda geçici yasaklama altında olan bir ziyaretçi bir
tuzakta da herhangi bir sayfada olduğu gibi doğrulama sayfası alır:
yasaklama geçici yasaklamadan sonra gelir. Kendi izleme araçlarınıza ve
güvenlik tarayıcılarınıza siteye yönlendirmeden önce izin verin.

## Ayrıca bakınız {#see-also}

- [Tarayıcı yoklamaları](scanner-probes.md): hiçbir ziyaretçinin
  istemediği bir URL için yasaklama yapan diğer aşama.
- [Başka siteler için yapılan istekleri yasaklama](cross-site-bans.md).
