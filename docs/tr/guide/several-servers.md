# Birden fazla sunucuda çalıştırma

[Tüm dokümantasyon](README.md)

Shieldon, aşağıdaki durumu paylaştıkları sürece tek bir sunucuda da, bir
yük dengeleyicinin arkasındaki birden fazla uygulama sunucusunda, sanal
makinede veya konteynerde de aynı şekilde çalışır; her birinde de
sunucunuzun çalıştırdığı kadar çalışan (worker) süreç ve iş parçacığında
çalışır. Bu sayfa hangi durumun nerede tutulduğunu, neyin paylaşılması
gerektiğini, paylaşılmadığında neyin bozulduğunu ve zamanlanmış işlerin
ile güvenilir proxy'lerin sunucular arasında nasıl çalıştırılacağını
listeler.

## Kısaca {#in-short}

Bir yük dengeleyicinin arkasında her sunucu (ve bir sunucudaki her
çalışan süreç) kurallar, günlükler ve ayarlar için tek bir veritabanını,
tek bir sayaç deposunu ve aynı CAPTCHA sırrını paylaşmalıdır. Aksi halde
her biri kendi başına sayar ve isteklerini bunlara dağıtan bir istemci
sınırların altından sıyrılır. Zamanlanmış işleri (temizlik, uç
senkronizasyonu) tek bir sunucuda çalıştırın.

## Hangi durum nerede tutulur {#what-state-lives-where}

| Durum | Nerede | Paylaşımı sağlayan |
|---|---|---|
| Kurallar (yasaklamalar, izinler, geçici yasaklamalar ve bunların yükseltme denemeleri) | veritabanı, `shieldon_rules` (`SqlRuleRepository`) | veritabanı |
| Günlükler, yazıyorsanız | veritabanı, `shieldon_logs` (`SqlLogRepository`) | veritabanı |
| Çalışma zamanı ayarları, hat sırası ve anahtarlar | veritabanı, `shieldon_settings` (`SqlSettingsRepository`) | veritabanı; her süreç bunları aşamalarını oluştururken okur |
| Uç senkronizasyonu durumu (son çalıştırma, tutulan kayıtlar) | veritabanı, `shieldon_edge_syncs`, `shieldon_edge_entries` | veritabanı |
| Filtre sayaçları (frequency, cookie, referer, multi-session), yasaklamadan önce sayılan yoklamalar, oturum sınırı havuzları, kullanılmış CAPTCHA belirteçleri, kaydırıcının ıskalama sınırı, güvenilir tarayıcıların sorgu bütçeleri ve hatırlanan sonuçları, uyarı kısıtlaması | sayaç deposu (`SqlCounterStore` veya `CacheCounterStore`) | sayaç deposu |
| rDNS kuralı için DNS yanıtları | `CachedResolver`'a verdiğiniz önbellek | gerek yok: sunucu başına bir önbellek yalnızca yeniden sorgular |
| Oturum kimliği (multi-session ve session-limit filtreleri buna göre sayar) | ziyaretçinin oturum çerezi, `session_id` işlevinizle okunur | framework'ünüzün her sunucuda aynı olan oturum imzalama anahtarı |
| CAPTCHA belirteçleri | ziyaretçinin formu, sürücünün `secret` değeriyle imzalanır | her sunucuda aynı sır |
| Kaydırıcı arka planlarının ölçeklenmiş kopyaları | `cache_directory`, her sunucunun kendi diskinde | gerek yok: her sunucu bir resmi bir kez çözer |
| Honeypot tuzak dosyası | `TrapFile`'a verdiğiniz, uygulamayla birlikte commit edilen dosya | dağıtım: her sunucu aynı dosyayı alır |
| Uç aralıkları, yenileniyorsa | `EdgeRanges.load()`'a verdiğiniz dizin | bunları her sunucuda yenileyin veya dizini ortak bir depolamada tutun |

Görsel, iş kanıtı (proof of work) ve kaydırıcı CAPTCHA'ları oturumda hiçbir
şey tutmaz: belirteçleri ziyaretçinin IP'si için imzalanır ve sayaç
deposunda kullanılmış olarak işaretlenir; bu yüzden bir sunucunun verdiği
bir belirteç, başka bir sunucu tarafından yalnızca her sunucu aynı
`secret` değerine ve aynı sayaç deposuna sahipse kabul edilir. reCAPTCHA
ve Turnstile sağlayıcı üzerinden doğrulanır.

Bir CAPTCHA çizmek her doğrulama sayfasında CPU harcar: görsel CAPTCHA ve
kaydırıcı, PNG'lerini saf Python ile, her biri birkaç milisaniyede çizer;
iş kanıtının sunucuya hiçbir maliyeti yoktur, maliyeti tarayıcıdadır.

## Neler paylaşılmalı {#what-must-be-shared}

- Her sunucu için **tek bir veritabanı**. Her dağıtımda bir kez
  `SqlSchema(db).create()` çalıştırın.
- **Tek bir sayaç deposu**: aynı veritabanında `SqlCounterStore` (atomik)
  veya her sunucunun erişebildiği Redis gibi bir önbellekte
  `CacheCounterStore` (önce okuyup sonra yazar, bu yüzden yarışan
  istekler bir sayımı kaybedebilir). Süreç içi bir depo
  (`InMemoryCounterStore`) yalnızca tek bir çalışan süreçte sayar: dört
  çalışanla bir istemci sınırların dört katını elde eder.
- Her sunucuda **aynı CAPTCHA sırrı** ve oturum filtreleri için aynı
  oturum imzalama anahtarı. Oturum filtreleri, oturumun içindekilere göre
  değil, ziyaretçinin çerezindeki oturum kimliğine göre sayar; bu yüzden
  paylaşılan bir oturum arka ucuna veya yapışkan oturumlara (sticky
  sessions) değil, paylaşılan sayaç deposuna ve tek bir imzalama
  anahtarına ihtiyaç duyar.

## Paylaşılmadığında neler bozulur {#what-breaks-when-it-is-not}

- **Süreç veya sunucu başına bir sayaç deposu.** Her biri kendi başına
  sayar. İsteklerini N çalışana dağıtan bir saldırgan, bir filtre
  tetiklenmeden önce sınırın N katı istek gönderir; birinde zaten
  kullanılmış bir CAPTCHA belirteci başka birinde yeniden kabul edilir ve
  her biri kendi güvenilir tarayıcı sorgu bütçesini harcar.
- **Başlangıçta bir kez okunan ayarlar.** `UpdateSettings` ile saklanan
  bir değişiklik, onu yapan sürece hemen (`SettingsUpdated` aracılığıyla),
  diğerlerine ise aşamalarını bir sonraki oluşturuşlarında ulaşır; bkz.
  [Değişiklikleri yeniden başlatmadan uygulama](configuration.md#applying-changes-without-a-restart).
- **Aynı anda iki uç senkronizasyonu.** Senkronizasyon yine de tutarlı
  bir sonuca ulaşır, ancak bazı sağlayıcılar eşzamanlı değişiklikleri
  reddeder (Cloudflare aynı anda tek bir toplu işleme izin verir; AWS WAF
  ve Azure bir kilit belirtecini denetler). Bunu tek bir sunucuda
  çalıştırın veya çevresinde kendinize ait bir kilit tutun.
- **Her sunucuda farklı bir CAPTCHA sırrı.** Bir sunucuda imzalanan
  belirteç başka bir sunucuda reddedilir ve ziyaretçi "doğrulama başarısız
  oldu" mesajını görür.

## Zamanlama {#scheduling}

Zamanlanmış işleri cron'dan, bir systemd zamanlayıcısından veya görev
kuyruğunuzun zamanlayıcısından, tek bir sunucuda çalıştırın:

| İş | Ne sıklıkla |
|---|---|
| `PruneExpired(...)(log_days=30)` ve `counters.prune()` | Günlük. Bkz. [Temizlik](actions.md#the-clean-up). |
| Uç senkronizasyonu (`EdgeSync.run()` veya `SyncEdge`) | Birkaç dakikada bir. Bkz. [Uç güvenlik duvarları](edge-firewalls.md#setting-it-up). |
| Bir kısıtlamayla birlikte `alerts.flush()` | Her kısıtlama penceresinde en az bir kez. Bkz. [Uyarılar](alerts.md#how-alerts-are-sent). |
| Uç aralıklarını yenileme (`EdgeRanges.write()`) | Haftalık, her sunucuda veya ortak depolamaya. |

## Bir yük dengeleyici ve bir uç arkasındaki güvenilir proxy'ler {#trusted-proxies-behind-a-load-balancer-and-an-edge}

İstemcinin adresi her atlamada korunmalıdır:

- **Yalnızca bir yük dengeleyici.** Adreslerini veya alt ağını
  `VisitorFactory(trusted_proxies=[...])` içinde listeleyin.
- **Bir yük dengeleyicinin önünde bir uç (Cloudflare, CloudFront, Google,
  Azure Front Door).** Yük dengeleyicinin alt ağını `proxies` içine
  koyarak `VisitorFactory.for_edge(edge, proxies=[...])` kullanın:
  Shieldon bu durumda uçun aralıklarına ve yük dengeleyicinize güvenir ve
  `X-Forwarded-For` üst bilgisini sağdan başlayarak ikisinin de ötesine
  kadar izler. Bkz.
  [Uç güvenlik duvarları](edge-firewalls.md#the-real-client-ip-behind-an-edge).
- Uygulamanın geri kalanı için framework'ünüzün proxy işleyişini de
  yapılandırın ve sunuculara yalnızca yük dengeleyici üzerinden
  erişilebilmesini sağlayın; aksi halde bir istemci doğrudan bağlanıp üst
  bilgilerde istediği adresi belirtebilir.
- Sunucuların, yük dengeleyicinin ve NAT ağ geçidinin adreslerini IP izin
  listesinde ve uç senkronizasyonunun `never_block` listesinde belirtin;
  böylece bunlar hiçbir zaman yasaklanmaz veya uca gönderilmez.

## Ayrıca bakınız {#see-also}

- [Kurulum](installation.md).
- [Depolama](storage.md).
