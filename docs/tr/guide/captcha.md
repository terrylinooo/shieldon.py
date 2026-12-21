# CAPTCHA sürücüleri

[Tüm dokümantasyon](README.md)

Doğrulamaya tabi tutulan bir ziyaretçi bir CAPTCHA sayfası görür. Bunu
çözmek geçici yasağını kaldırır ve filtre sayaçlarını sıfırlar; böylece bir
sonraki isteği geçer. Bu sayfa sürücüleri karşılaştırır, kendi sunucunuzda
barındırılan sürücülerin belirteçlerini nasıl tuttuğunu açıklar ve iş kanıtı
(proof of work) ile kaydırmalı bulmacayı ayrıntılı olarak ele alır: her
birinin neyi kanıtladığı, neleri durduramadığı ve maliyetinin ne olduğu.

## Sürücü seçimi {#choosing-a-driver}

`Guard`'a, doğrulamaya tabi tutulan ziyaretçinin çözeceği sürücüyü ve
yanıtları kontrol eden `ResolveChallenge` nesnesini verin:

| Sürücü | Ziyaretçi ne yapar? | Üçüncü taraf |
|---|---|---|
| `ImageCaptcha` | Bir görseldeki karakterleri yazar. | Yok. |
| `ProofOfWorkCaptcha` | Hiçbir şey: tarayıcı kısa bir süre çalışır ve formu kendisi gönderir. | Yok. |
| `SliderCaptcha` | Bir resimdeki boşluğa bir bulmaca parçasını sürükler (veya ok tuşlarını kullanır). | Yok. |
| `ReCaptcha`, `ReCaptchaV3` | Google'ın onay kutusunu işaretler veya hiçbir şey yapmaz (v3 arka planda puanlama yapar). | Google. |
| `Turnstile` | Genellikle hiçbir şey; Cloudflare karar verir. | Cloudflare. |

```python
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.captcha.proof_of_work_captcha import ProofOfWorkCaptcha
from shieldon.captcha.re_captcha import ReCaptcha
from shieldon.captcha.re_captcha_v3 import ReCaptchaV3
from shieldon.captcha.slider_captcha import SliderCaptcha
from shieldon.captcha.turnstile import Turnstile
from shieldon.captcha.urllib_form_poster import UrllibFormPoster
from shieldon.http_client.urllib_client import UrllibClient

secret = config.CAPTCHA_SECRET  # at least 16 bytes: secrets.token_urlsafe(32)

captcha = ImageCaptcha(secret, counters, clock)
captcha = ProofOfWorkCaptcha(secret, counters, clock, max_number=250_000)
captcha = SliderCaptcha(secret, counters, clock, cache_directory="/var/cache/myapp/shieldon")

# reCAPTCHA and Turnstile verify the answer with the provider, here within 5 seconds.
poster = UrllibFormPoster(UrllibClient(timeout=5))
captcha = ReCaptcha(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY)
captcha = ReCaptchaV3(poster, config.RECAPTCHA_SITE_KEY, config.RECAPTCHA_SECRET_KEY, min_score=0.5)
captcha = Turnstile(poster, config.TURNSTILE_SITE_KEY, config.TURNSTILE_SECRET_KEY)

guard = Guard(firewall, captcha=captcha, resolve=ResolveChallenge(rules, pipeline))
```

- Görsel ve kaydırmalı sürücüler resimlerini standart kütüphanedeki küçük
  bir PNG kodlayıcıyla çizer; kurulması gereken hiçbir şey yoktur.
- `ReCaptchaV3` kullanıldığında, `min_score` (0.5) altında puan alan bir
  ziyaretçinin başvurabileceği yedek bir bulmaca yoktur ve yasak süresi
  dolana kadar "doğrulama başarısız" mesajını görmeye devam eder; bu nedenle
  insanların mutlaka erişmesi gereken sayfalar için tek başına buna
  güvenmeyin.
- Sağlayıcıların betiklerine Content-Security-Policy tarafından izin
  verilmelidir; nonce değerinizi `Guard(form_options=...)` için döndürülen
  `FormOptions` içinde iletin (bkz.
  [Yapılandırma](configuration.md#the-pages-visitors-see)).
- Kendi sürücünüzü eklemek için
  [Genişletme](extending.md#your-own-captcha) sayfasına bakın.

## Doğrulama formu {#the-challenge-form}

Ara katman yazılımının formu, geri dönülecek sayfayı `return` alanında
taşıyarak `/shieldon/challenge` yoluna (uygulamanın bağlama noktasının
altında; `Guard(challenge_path=...)` ile değiştirilebilir) gönderilir ve
çözüldüğünde ziyaretçiyi oraya yönlendirir. Ara katman yazılımı, PHP
paketinin doğrulama rotasında olduğu gibi bu POST isteğini incelemeden
kendisi yanıtlar; böylece bir yanıt hiçbir zaman ziyaretçinin aleyhine
sayılmaz (ne filtreler ne de kademeli yükseltme tarafından) ve hiçbir zaman
engellenmiş bir ziyaret olarak günlüğe kaydedilmez. Oturum veya CSRF
belirteci gerektirmez: yalnızca istekte bulunan IP adresi için ve yalnızca
çözülmüş bir CAPTCHA'dan sonra işlem yapar.

Her yanıt sunucuya bir kontrol maliyeti getirir; kendi sunucunuzda
barındırılan sürücülerin belirteçleri tek denemelik geçerlidir ve
kaydırmalı bulmacanın hatalı deneme sınırı (aşağıda) birkaç yanlış yanıttan
sonra istemciyi durdurur. PHP paketi doğrulama rotasını dakikada 10 yanıtla
sınırlar; ara katman yazılımı bunu yapamaz. Bu nedenle bir istemcinin ne
sıklıkla yanıt gönderebileceğini sınırlamak için proxy'nizde doğrulama
yoluna yapılan POST isteklerine bir hız sınırı koyun (örneğin nginx'in
`limit_req` yönergesi).

## Kendi sunucunuzda barındırılan belirteçler {#self-hosted-tokens}

Kendi sunucunuzda barındırılan üç sürücü oturum tutmaz: form, ziyaretçinin
IP adresine bağlı, tek denemelik bir belirteç taşır ve bu belirteç sayaç
deposunda harcanır. Belirteç, sürücüye verdiğiniz ve sunucuda tutulan, en
az 16 baytlık `secret` ile imzalanır. Birden fazla sunucuda her sunucunun
aynı gizli anahtara ve aynı sayaç deposuna sahip olması gerekir;
[Birden fazla sunucuda çalıştırma](several-servers.md) sayfasına bakın.

## İş kanıtı {#proof-of-work}

İş kanıtı (`ProofOfWorkCaptcha`), [ALTCHA](https://altcha.org/)
yaklaşımına benzer şekilde çalışır: sayfa rastgele bir tuz (salt) ile gizli
bir sayının SHA-256 özetini yayınlar; tarayıcıdaki bir betik gizli sayıyı
bulana kadar sayıları dener ve ardından formu gönderir; sunucu yanıtı tek
bir özet hesabıyla doğrular. Betik sayfa içine satır içi olarak
yerleştirilir ve HTTP sayfalarında da çalışır; harici dosya, çerez veya
izleme yoktur.

- Kanıtladığı şey istemcinin JavaScript çalıştırdığıdır; amaç CPU yakmak
  değildir. Betikli bir çözücü (aynı aramayı yerel kodda çalıştırarak)
  belirteç başına yalnızca birkaç milisaniye harcar ve çözme işlemi
  doğrulamayı kaldırıp filtre sayaçlarını sıfırlar; bu nedenle böyle bir
  istemci yalnızca yanıtlara uygulanan bir hız sınırıyla
  yavaşlatılabilir; kademeli yükseltme de onu yakalamaz. Veri kazıyıcıları
  (scraper) durdurmak için `ImageCaptcha`, `Turnstile` veya `ReCaptcha`
  kullanın.
- `max_number` zorluk derecesini, yani tarayıcının deneyeceği en fazla sayı
  adedini belirler (1.000 ile 10.000.000 arasında). Varsayılan 250.000
  değerinde en kötü durum: masaüstü Chrome'da yaklaşık 0,3 saniye, orta
  segment bir telefonda 1 ila 1,5 saniye ve eski, düşük donanımlı bir
  telefonda yaklaşık 3 saniye; ortalama süre bunun yarısıdır. `max_number`
  değerini iki katına çıkarmak her süreyi iki katına çıkarır.
- Bir Content-Security-Policy kullanılıyorsa nonce değerini `FormOptions`
  içinde iletin, aksi takdirde betik engellenir. Görsel CAPTCHA betik
  gerektirmez.
- Başarısız bir denemeden sonra formu kendiliğinden göndermek yerine
  ziyaretçinin düğmeye basmasını bekler.

## Kaydırmalı bulmaca {#slider-puzzle}

Kaydırmalı bulmaca (`SliderCaptcha`),
[rc-slider-captcha](https://github.com/caijf/rc-slider-captcha) etkileşimini
izler: bir resimden yapboz parçası biçiminde bir boşluk kesilir ve ziyaretçi
parçayı fare, parmak veya kalemle bu boşluğa sürükler ya da ok tuşlarıyla
hareket ettirip Enter'a veya düğmeye basar. Bırakıldığında tutamaç kilitlenir
ve bir an sonra form gönderilir; sunucu kontrol etmeden önce hiçbir şey
başarılıymış gibi görünmez.

### Neleri durdurmaz? {#what-it-does-not-stop}

Görsel CAPTCHA'ya göre tek avantajı dokunmatik ekranlardaki kullanım
kolaylığıdır, fazlası değildir:

- **Kör tahmin.** Resme hiç bakmadan erişim aralığındaki herhangi bir x
  konumunu gönderen bir betik, denemelerinin (2 x tolerance + 1) / konumlar
  kadarında başarılı olur: varsayılanlarda yaklaşık %5. Sürücü %6'nın
  üzerindeki ayarları reddeder (`MAX_BLIND_RATE`). Her başarılı geçiş
  doğrulamayı kaldırır ve sayaçları sıfırlar.
- **Boşluğu bulma.** Boşluk resimde açıkça görülebilir. Boşluğun
  gölgelendirmesi her oluşturmada değişir, bu da sabit katsayılı bir
  karşılaştırmayı boşa çıkarır; ancak şablon eşleme, kenar algılama veya
  bir görsel yapay zeka modeli boşluğu yine de bulur. Sağında başka bir
  biçimde, daha soluk bir şaşırtmaca boşluk kesilebilir: bu insanları şekle
  bakmaya yöneltir, ancak makinelere karşı hiçbir şey eklemez.
- **Sahte sürüklemeler.** Sürükleme kontrolleri (en az `min_duration` ms,
  varsayılan olarak 300; sabit hızda cetvel gibi düz bir çizgi olmayan bir
  işaretçi izi) ziyaretçinin tarayıcısı tarafından yapılır ve klavye
  yanıtında hiçbir iz yoktur; dolayısıyla bir bot geçen herhangi bir veriyi
  gönderebilir. Bunlar yalnızca betik yazma maliyetini artırır, fazlasını
  değil.

### Hatalı deneme sınırı {#the-miss-limit}

Bir betiği yavaşlatan şey **hatalı deneme sınırıdır**: filtrelerin saydığı
şekilde sayılan bir istemci (bir IPv4 adresi veya `ipv6_prefix` bitlik bir
IPv6 ağı) `max_misses` kadar (3) yanlış yanıt verdikten sonra
`miss_window` saniyeye (600) kadar bekler ve formunda kaç dakika
bekleyeceği yazar. Her yanıt ulaştığı anda, kontrol edilmeden önce deneme
hakkından düşülür; dolayısıyla aynı anda gönderilen yanıtlar da sayılır.
Yalnızca gerçek bir belirteç taşıyan yanıtlar sayılır; bu nedenle kimse
başka bir adresi kilitleyemez. Veri kazıyıcılar için `Turnstile` veya
`ReCaptcha` kullanın.

Hatalı deneme sınırının maliyeti: **aynı adresin arkasındaki herkes tek
istemci sayılır.** Bir operatörün NAT'ı arkasındaki, bir ofisteki veya bir
okulun /64 ağındaki ziyaretçiler bu sınırı paylaşır; biri üç kez hata
yaptığında orada doğrulamaya tabi tutulan her ziyaretçi on dakikaya kadar
bekler. `max_misses` değerini artırın, `miss_window` süresini kısaltın (60
ile 86.400 arası), sınırı kapatmak için `max_misses=0` ayarlayın veya
paylaşılan adreslerin arkasında çok sayıda ziyaretçisi olan bir site için
başka bir sürücü seçin.

### Yanıt kontrolü {#checking-an-answer}

Yalnızca x gizlidir ve sunucudan asla çıkmaz: belirteç x değerinin bir
HMAC'ını taşır ve sunucu gönderilen x değerini ve onun `tolerance` (4, 1
ile 10 arasında) piksel yakınındaki değerleri kontrol eder. Doğru veya
yanlış, belirteç başına tek yanıt hakkı vardır.

### Boyut, görseller ve maliyet {#size-pictures-and-cost}

Resim `width` × `height` piksel (320 × 160; 200–640 × 100–400 piksel) ve
parça `piece_size` piksel (50; 30–80) boyutundadır. Her `form()` çağrısı
saf Python ile iki PNG görsel çizer ve bunları `data:` URI'leri olarak
satır içi ekler: resim (256 renk) ve parça.

`backgrounds` kendi PNG resimlerinizi alır (en fazla 12 megapiksel;
bulmaca boyutunun yaklaşık iki katı fazlasıyla yeterlidir); resimler
sığacak şekilde kırpılır. Büyük bir resmin ilk kullanımı onu çözer;
bulmacanın iki katına ölçeklenmiş bir kopyası işlem içinde ve
`cache_directory` verilmişse diskte, yalnızca sahibi tarafından okunabilir
şekilde saklanır; böylece yeni bir işçi süreç onu yeniden çözmez. Dizin
yoksa oluşturulur ve sitenin kullanıcısı tarafından yazılabilir olmalıdır.

### Stiller ve erişilebilirlik {#styles-and-accessibility}

- Resim sayfayla birlikte küçülür. Stilleri `styles()` yönteminden gelir
  (sürücü `HasStyles` arayüzünü uygular); ara katman yazılımı bunları
  doğrulama sayfasının `<head>` bölümüne koyar, kendi sayfanızda ise
  `<style>` içine eklemeniz gerekir. İş kanıtında olduğu gibi CSP bir nonce
  gerektirir.
- Tutamaç, değerini taşıyan bir `role="slider"` öğesidir; odaklandığında
  klavye yönergeleri okunur ve her klavye hareketi formun düğmesini
  etkinleştirir. Resmi göremeyen bir ziyaretçi bulmacayı çözemez: doğrulama
  sayfanızda size ulaşmanın bir yolunu sunun veya başka bir sürücü seçin.

## Ayrıca bakınız {#see-also}

- [Nasıl çalışır](how-it-works.md#bans): bir CAPTCHA'nın kaldırdığı geçici
  yasak.
- [Ara katman yazılımı ve framework'ler](middleware.md#what-the-middleware-answers):
  doğrulama sayfası.
- [Genişletme](extending.md#your-own-captcha): kendi sürücünüz.
