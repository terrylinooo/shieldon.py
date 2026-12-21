# JavaScript çerezi

[Tüm dokümantasyon](README.md)

`CookieFilter`, JavaScript çalıştırmayan istemcileri doğrulamaya tabi tutar.
Bu sayfada filtrenin etkinleştirilmesi, çerezi ayarlayan betik, hangi
isteklerin bu çerezi taşıdığı (AJAX, tek sayfalı uygulamalar, farklı ana
bilgisayarlar, API istemcileri) ve filtrenin neleri durduramadığı ele
alınmaktadır.

## Etkinleştirme {#turning-it-on}

1. `CookieFilter`'ı işlem hattına, sıklık filtresinden sonra ekleyin:

   ```python
   from shieldon.inspection.filters.cookie_filter import CookieFilter

   cookie_filter = CookieFilter(counters, clock, limit=5, window=3600)

   pipeline = InspectionPipeline(
       [
           IpRule(allow=config.IP_ALLOW),
           RuleListRule(rules, clock),
           FrequencyFilter(counters, clock, per_second=5, per_minute=60),
           cookie_filter,
       ]
   )
   ```

2. Filtrenin betiğini, güvenlik duvarının koruduğu her sayfanın `<head>`
   bölümüne, kendi betiklerinizden önce yazdırın. `cookie_filter.script(nonce)`
   bu betiği döndürür; bir Content-Security-Policy nonce değeri verirseniz
   onu da ekler:

   ```python
   head = cookie_filter.script()  # or cookie_filter.script(csp_nonce)
   ```

   Bu, çerezi 30 gün boyunca ayarlayan tek bir satır içi betiktir:

   ```html
   <script>document.cookie="ssjd=1; path=/; max-age=2592000; SameSite=Lax"+(location.protocol==="https:"?"; Secure":"");</script>
   ```

   Bir şablonda bu dizeyi kaçışlamadan (escape etmeden) yazdırın (Jinja ve
   Django'da `{{ cookie_script|safe }}`, Flask'ta `Markup(...)`).

Tarayıcı bundan sonra aynı ana bilgisayara yapılan her istekle (sayfadan
yapılan `fetch` ve XHR çağrıları dahil) bu çerezi gönderir ve istekler geçer.
Çerezi taşımayan istekler istemci başına sayılır: ilk ziyarette henüz çerez
olmayacağından `window` saniye (bir saat) içinde `limit` kadarı (5) geçer;
bir sonraki istek doğrulamaya tabi tutulur ve istemci diğer doğrulanan
ziyaretçiler gibi yasaklanır.

## AJAX ve API'ler {#ajax-and-apis}

Önemli olan isteğin AJAX olup olmaması değil, istemcinin betiği çalıştırıp
çalıştırmadığıdır:

| İstek | Çerez var mı? |
|---|---|
| Betiği yazdıran bir sayfadan yapılan `fetch` / XHR / htmx çağrıları | Evet, aynı ana bilgisayarda. |
| Aynı ana bilgisayarda, HTML'si Python uygulamanız tarafından oluşturulmayan tek sayfalı bir uygulama | Yalnızca uygulama çerezi kendisi ayarlarsa (aşağıya bakın). |
| Başka bir ana bilgisayardaki ön yüz (`app.example.com` üzerinden `api.example.com` çağrısı) | Hayır: çerez yalnızca sayfanın kendi ana bilgisayarı için ayarlanır. |
| curl, mobil uygulamalar, webhook'lar, diğer sunucular, API istemcileri | Hayır. |

Çereze sahip olmayan istemciler `limit` isteğin ardından doğrulamaya tabi
tutulur ve bir API istemcisi bunu çözemez. Bu nedenle bu tür istemcilerin
kullandığı rotaları güvenlik duvarının ara katman yazılımının dışında tutun:
yalnızca sitenizin sayfa sunan bölümünü sarmalayın ve API'yi onun yanına
bağlayın (bkz. [Bağlama noktaları](middleware.md#mount-points)). Aşamalar,
ara katman yazılımının gördüğü her isteğe uygulanır; dolayısıyla filtre
yalnızca belirli rotalar için kapatılamaz.

## Uygulamanız tarafından oluşturulmayan bir ön yüz {#a-front-end-not-rendered-by-your-app}

Python uygulamanızın oluşturmadığı bir ön yüz, ilk isteğinden önce filtreye
verdiğiniz `name` ve `value` ile aynı çerezi kendisi ayarlar:

```js
document.cookie = 'ssjd=1; path=/; max-age=2592000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
```

## Neleri durdurmaz? {#what-it-does-not-stop}

Çerez bir sır taşımaz ve JavaScript tarafından yazıldığı için `HttpOnly`
olamaz. Çerezi elle ayarlayan bir bot geçer: filtre yalnızca hiç betik
çalıştırmayan istemcileri eler ve sıklık filtresi herkesi saymaya devam
eder.

## Ayrıca bakınız {#see-also}

- [Nasıl çalışır](how-it-works.md#filters): diğer filtreler.
- [CAPTCHA sürücüleri](captcha.md): doğrulamaya tabi tutulan istemcinin
  gördüğü ekran.
