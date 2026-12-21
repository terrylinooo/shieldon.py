# Uç güvenlik duvarları

[Tüm dokümantasyon](README.md)

Kimin yasaklanacağına Shieldon karar verir; bir uç güvenlik duvarı
(Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF) ise bu istemcileri
daha sunucuya ulaşmadan düşürebilir. Bu sayfada nelerin gönderildiği ve
nelerin hiçbir zaman gönderilmediği, senkronizasyonun nasıl kurulacağı,
her sağlayıcının kurulumu ile sınırları ve bir uç arkasında istemcinin
gerçek adresinin nasıl okunacağı ele alınmaktadır.

- [Gönderilenler](#what-is-pushed)
- [Hiçbir zaman gönderilmeyenler](#what-is-never-pushed)
- [Senkronizasyon nasıl çalışır](#how-the-sync-works)
- [Kurulum](#setting-it-up)
- [Sağlayıcılar](#providers)
- [Bir uç arkasındaki gerçek istemci IP adresi](#the-real-client-ip-behind-an-edge)

## Gönderilenler {#what-is-pushed}

- **Kalıcı yasaklamalar ve manuel yasaklamalar**: her manuel yasaklama
  (süreli veya süresiz), kalıcı hâle yükseltilmiş geçici yasaklamalar ve
  bir aşamanın süresiz olarak istediği yasaklamalar ([honeypot](honeypot.md)
  ve [tarayıcı yoklamaları](scanner-probes.md) aşamalarının
  `ban_seconds=None` ile istedikleri gibi). Bir aşamanın son kullanma
  süresiyle istediği bir yasaklama gönderilmez: uç listede sürekli
  değişikliğe yol açar ve manuel yasaklamaları üst sınırın dışına itebilir.
- **Geçici yasaklamalar uygulamada kalır.** Güvenlik duvarı bu
  ziyaretçileri doğrulamaya tabi tutar ve CAPTCHA'yı çözmek yasağı kaldırır;
  uçta düşürülen bir istemci bunu hiçbir zaman yapamaz.
- **Önce manuel yasaklamalar, ardından en yeniler, üst sınıra kadar**
  (`max_entries`, varsayılan olarak 1.000); böylece otomatik yasaklamalar
  hiçbir zaman manuel bir yasaklamanın yerini almaz. Üst sınırın dışında
  kalan daha eski yasaklamalar güvenlik duvarında tutulur ve güvenlik
  duvarı onları reddetmeye devam eder. Üst sınırı sağlayıcının limiti
  içinde tutun (her bir [sağlayıcıya](#providers) bakın).

`DesiredBlocklist.pushes(rule)` bunun testidir: saklanan bir kuralın
senkronizasyonun gönderdiği türden olup olmadığını söyler.

## Hiçbir zaman gönderilmeyenler {#what-is-never-pushed}

Bir kayıt, aşağıdakilerden herhangi biriyle ortak bir adrese sahipse hiçbir
zaman gönderilmez:

- özel amaçlı bir aralık: özel (private), geri döngü (loopback),
  bağlantı-yerel (link-local), CGNAT, dokümantasyon, kıyaslama
  (benchmarking), çoklu yayın (multicast) ve ayrılmış alan;
- `never_block`: sunucunun kendi adresleri, yük dengeleyicileri ve ofis
  gibi sizin listelediğiniz adresler ve aralıklar;
- `allowed`: `IpRule` kuralınızın kullandığı IP izin listesi;
- `TrustedBotRule` tarafından doğrulanan bir tarayıcı (`is_verified`
  işlevini `is_trusted_bot` olarak verdiğinizde).

## Senkronizasyon nasıl çalışır {#how-the-sync-works}

Her çalıştırmada sağlayıcının listesi okunur, orada olması gereken
yasaklamalarla karşılaştırılır ve aradaki fark, önce silmeler olmak
üzere uygulanır; böylece kaldırılan ve süresi dolan yasaklamalar listeden
çıkar ve başarısız bir çalıştırma, sağlayıcıdaki bir kesinti veya elle
yapılan bir değişiklik bir sonraki çalıştırmada düzeltilir. Shieldon kendi
koymadığı her kaydı siler, bu nedenle **Shieldon'a kendi başına ait bir
liste verin** ve bunu tek bir WAF kuralıyla engelleyin. Hiçbir bulut
SDK'sına gerek yoktur: her sağlayıcıyla standart kütüphanenin HTTP
istemcisi üzerinden konuşulur; AWS istekleri Signature Version 4 ile
imzalanır, Google'ın hizmet hesabı anahtarı ise yerleşik bir RSA
imzalayıcıyla kullanılır. Buradaki hiçbir işlem istek yolu üzerinde
çalışmaz, dolayısıyla uçtaki bir kesinti sitenizi hiçbir zaman
yavaşlatmaz.

## Kurulum {#setting-it-up}

Senkronizasyonu cron'dan, örneğin beş dakikada bir, tek bir sunucuda ve
uygulamanızla aynı kural deposuyla çalıştırın:

```python
import os
import sys

from shieldon.edge.desired_blocklist import DesiredBlocklist
from shieldon.edge.edge_providers import EdgeProviders
from shieldon.edge.edge_safety import EdgeSafety
from shieldon.edge.edge_sync import EdgeSync
from shieldon.edge.urllib_edge_http import UrllibEdgeHttp
from shieldon.http_client.urllib_client import UrllibClient

http = UrllibEdgeHttp(UrllibClient(timeout=10))

sync = EdgeSync(
    DesiredBlocklist(
        rules,
        # Never pushed: your own servers and load balancers, and the list IpRule allows.
        EdgeSafety(never_block=["198.51.100.10", "2001:db8::10"], allowed=config.IP_ALLOW),
        max_entries=5000,  # the most recent bans first; keep it within your plan's list limit
    ),
    EdgeProviders.from_settings(
        http,
        {
            "cloudflare_api_token": os.environ.get("SHIELDON_CLOUDFLARE_API_TOKEN"),
            "cloudflare_account_id": os.environ.get("SHIELDON_CLOUDFLARE_ACCOUNT_ID"),
            "cloudflare_list_id": os.environ.get("SHIELDON_CLOUDFLARE_LIST_ID"),
        },
    ),
)

# python shieldon_edge.py --dry-run shows the difference and changes nothing.
for result in sync.run(dry_run="--dry-run" in sys.argv).values():
    print(result.summary())
```

- `EdgeProviders.from_settings()`, ayarları eksiksiz olan her ayar kümesi
  için bir sağlayıcı oluşturur; ayarları boş olan veya eksik olanları
  dışarıda bırakır. Ayarlanmış ama hatalı biçimlendirilmiş olan bir
  sağlayıcı dışarıda bırakılır ve raporlanır (sorunlu anahtarı adlandıran
  bir `InvalidEdgeSetting`, `report` çağrılabilirine veya `shieldon.edge`
  günlükleyicisine iletilir); diğerleri yine de senkronize edilir. Her
  sağlayıcının anahtarları [Sağlayıcılar](#providers) başlığı altında
  listelenmiştir.
- `run()` bir sağlayıcı yüzünden hiçbir zaman istisna fırlatmaz: her sonuç
  neyin değiştiğini (`added`, `removed`, `held`, `excluded`, `over_cap`)
  ve başarısızlık durumunda nedenini (`error`), kimlik bilgileri
  gizlenmiş olarak söyler; `summary()` tek satırlık bir özettir.
- Her liste için aynı anda tek bir senkronizasyon çalıştırın: iki sunucu
  bunu aynı anda çalıştırabiliyorsa kendinize ait bir kilit tutun.
- Bir yasaklamanın bir sonraki çalıştırmadan önce uca ulaşması için
  senkronizasyonu bir yasaklamadan sonra da çalıştırın; bunu bir iş
  parçacığından veya görev kuyruğunuzdan yapın, asla istek içinde değil.

### Her çalıştırmayı saklamak {#keeping-each-run}

`SyncEdge` aynı `EdgeSync` işlemini çalıştırır ve her çalıştırmayı,
kendi sağlık denetiminiz veya yönetim sayfanız için bir
`EdgeStateRepository` (`SqlEdgeStateRepository`) içinde saklar;
`EdgeSynced` olayını yayımlar:

```python
from shieldon.actions.sync_edge import SyncEdge
from shieldon.storage.sql.sql_edge_state_repository import SqlEdgeStateRepository

state = SqlEdgeStateRepository(db)
results = SyncEdge(sync, state, clock)(dry_run=False)

for record in state.syncs():
    print(record.name, record.synced_at, record.held)
```

Deneme çalıştırması (dry run) hiçbir şeyi değiştirmez ve hiçbir şey
kaydetmez. Çalışma zamanı ayarları `edge.drivers`, `edge.max_entries`,
`edge.never_block`, `edge.dry_run`, `edge.skip_trusted_bots` ve
`edge.providers.<provider>.<field>` (aşağıdaki alanlar, kimlik bilgileri
mühürlü olarak; bkz. [Yapılandırma](configuration.md#credentials)), bir
yöneticinin bunları değiştirmesine izin vermek isterseniz aynı seçimleri
tutar.

## Sağlayıcılar {#providers}

Sağlayıcı adları `cloudflare`, `aws`, `google` ve `azure`'dur. Her bölüm,
en az yetkiyle yapılan kurulumu, `EdgeProviders.from_settings()`
yönteminin okuduğu ayarları ve `max_entries` değerinin içinde tutulması
gereken sınırları verir.

### Cloudflare {#cloudflare}

İstemcileri düşürmesi gereken her bölgede (zone) tek bir **WAF özel
kuralı** tarafından kullanılan, hesap düzeyinde tek bir **IP listesi**.

1. Hesapta IP türünde özel bir liste oluşturun (Manage Account >
   Configurations > Lists), örneğin `shieldon_bans`. Bunu başka hiçbir şey
   için kullanmayın: senkronizasyon kendi koymadığı her şeyi siler.
2. Bölgeye `ip.src in $shieldon_bans` ifadesiyle ve Block eylemiyle bir
   WAF özel kuralı ekleyin
   ([ifadelerde listeleri kullanma](https://developers.cloudflare.com/waf/tools/lists/use-in-expressions/)).
3. O hesap için yalnızca **Account Filter Lists Edit** iznine sahip bir
   API belirteci (token) oluşturun.
4. `cloudflare_api_token`, `cloudflare_account_id` ve `cloudflare_list_id`
   değerlerini ayarlayın (kimliklerin her biri 32 onaltılık karakterdir;
   liste kimliği, panodaki listenin URL'sinde yer alır).

Sınırlar ([özel listeler](https://developers.cloudflare.com/waf/tools/lists/custom-lists/)):

- Bir IP listesi, /8 ile /32 arasındaki IPv4 adreslerini ve aralıklarını
  ve /12 ile /128 arasındaki IPv6 adreslerini ve aralıklarını kabul eder;
  daha geniş olanlar reddedilir.
- Tüm özel listelerdeki toplam liste öğesi: Free, Pro ve Business
  planlarında 10.000, Enterprise'da 500.000; Free planında tek bir özel
  liste. `max_entries` değerini, planınızın limitinden diğer listelerin
  tuttuğu öğeler çıkarıldıktan sonra kalanın altında ayarlayın.
- 12 saatte en fazla 1.000.000 öğe değişikliği ve öğeleri değiştiren en
  fazla 30.000 API isteği. Her toplu işlem tek bir istektir; varsayılan
  1.000'lik toplu işlemle ve beş dakikada bir çalıştırmayla bu
  limitlerin hiçbirine yaklaşılmaz.

### AWS WAF {#aws-waf}

Biri `IPV4`, biri `IPV6` olmak üzere iki **IP kümesi** (bir IP kümesi tek
bir adres sürümü tutar); her biri, web ACL'sindeki bir Block kuralında
bir IP kümesi başvuru ifadesiyle (IP set reference statement)
kullanılır. Tek bir sağlayıcı ikisini de yönetir; ona yalnızca bir küme
verirseniz diğer sürümün yasaklamaları desteklenmediği için dışarıda
bırakılır.

1. IP kümelerini web ACL'sinin bölgesinde (Region) boş olarak oluşturun
   (CloudFront için `us-east-1` içinde `CLOUDFRONT` kapsamıyla), örneğin
   `shieldon-v4` (IPv4) ve `shieldon-v6` (IPv6). Bunları başka hiçbir şey
   için kullanmayın.
2. Web ACL'sine bir kural ekleyin: her küme üzerinde "IP set" eşleşmesi,
   Block eylemi (veya ikisini birden kapsayan bir OR ifadesiyle tek bir
   kural).
3. Senkronizasyon için yalnızca şu ilkeye sahip bir IAM kimliği oluşturun
   (iki ARN, her IP kümesinin sayfasında yer alır):

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [{
       "Effect": "Allow",
       "Action": ["wafv2:GetIPSet", "wafv2:UpdateIPSet"],
       "Resource": [
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v4/a1b2c3d4-...",
         "arn:aws:wafv2:us-east-1:123456789012:regional/ipset/shieldon-v6/a1b2c3d4-..."
       ]
     }]
   }
   ```

   `aws_scope` değeri `CLOUDFRONT` olduğunda kümeler globaldir, dolayısıyla
   ARN'leri `arn:aws:wafv2:us-east-1:123456789012:global/ipset/shieldon-v4/...`
   biçimindedir.
4. `aws_access_key_id`, `aws_secret_access_key`, `aws_region`,
   `aws_ipv4_set_id` ile birlikte `aws_ipv4_set_name`, `aws_ipv6_set_id`
   ile birlikte `aws_ipv6_set_name` ve `aws_scope` (`REGIONAL`, varsayılan,
   veya `CLOUDFRONT`) değerlerini ayarlayın. Geçici kimlik bilgileriyle
   ayrıca `aws_session_token` da gerekir; bunların süresi dolar, bu yüzden
   senkronizasyonu çalıştıran şey onları yenilemelidir.

Ticari ve GovCloud (`us-gov-*`) bölgeleri desteklenir; Çin (`cn-*`) ve
yalıtılmış (`*-iso*-*`) bölgeler bir `aws_region` ayar hatası olarak
reddedilir. Adresler CIDR gösterimiyle gönderilir (`192.0.2.44/32`).

Sınırlar ([AWS WAF kotaları](https://docs.aws.amazon.com/waf/latest/developerguide/limits.html)):
IP kümesi başına CIDR gösteriminde 10.000 adres (sabittir; sağlayıcı daha
fazlasını yazmayı reddeder, bu yüzden `max_entries` değerini sürüm başına
10.000 içinde tutun); varsayılan olarak hesap ve bölge başına 100 IP
kümesi; hesap ve bölge başına bir Update eylemine saniyede bir çağrı ve
bir Get eylemine saniyede beş çağrı. 10.000'lik toplu işlem, bir
çalıştırmayı bu sınırların rahatça içinde tutar.

### Google Cloud Armor {#google-cloud-armor}

Bir Cloud Armor güvenlik ilkesi kuralı yalnızca on aralık tutar; bu
nedenle yasaklamalar, tek bir reddetme (deny) kuralının başvurduğu Network
Security **adres gruplarına** gider. Bir grup IPv4 veya IPv6'dır ve bu,
kapasitesi gibi oluşturulurken sabitlenir; bu yüzden sağlayıcı sürüm
başına bir tane olmak üzere iki grup yönetir (herhangi biri dışarıda
bırakılabilir). Adres grupları **Cloud Armor Enterprise** gerektirir ve
yalnızca global arka uç (backend) güvenlik ilkeleriyle çalışır.

1. Network Security API'sini (`networksecurity.googleapis.com`) etkinleştirin.
2. Grupları oluşturun, örneğin:

   ```sh
   gcloud network-security address-groups create shieldon-v4 \
       --location global --type IPv4 --capacity 10000 --purpose CLOUD_ARMOR
   gcloud network-security address-groups create shieldon-v6 \
       --location global --type IPv6 --capacity 10000 --purpose CLOUD_ARMOR
   ```

3. Arka uç güvenlik ilkesine şu ifadeyle bir reddetme kuralı ekleyin:
   `evaluateAddressGroup('shieldon-v4', origin.ip) || evaluateAddressGroup('shieldon-v6', origin.ip)`.
4. Bir hizmet hesabı ve onun için bir JSON anahtarı oluşturun ve bu hesaba
   proje üzerinde yalnızca `networksecurity.addressGroups.get`,
   `networksecurity.addressGroups.update` ve
   `networksecurity.operations.get` izinlerini içeren özel bir rol verin.
   Önceden tanımlı Compute Network Admin rolü de çalışır, ancak çok daha
   fazla yetki verir.
5. `google_credentials` (JSON anahtarının kendisi veya onu tutan, yalnızca
   senkronizasyonun okuyabildiği dosyanın yolu), `google_ipv4_group`
   ve/veya `google_ipv6_group` değerlerini ve isteğe bağlı olarak
   `google_project_id` (varsayılan olarak anahtarın `project_id` değeri)
   ile `google_location` (`global`) değerlerini ayarlayın.

Sınırlar ([kotalar](https://docs.cloud.google.com/armor/quotas)): bir grup,
oluşturulurken belirlenen kapasiteye kadar, en fazla 150.000 IPv4 veya
50.000 IPv6 aralığı tutar; tek bir çağrı en fazla 50.000 IPv4 veya 20.000
IPv6 aralığını değiştirir. `max_entries` değerini grupların kapasitesi
içinde tutun; bu aşıldığında Google değişikliği reddeder ve sonuç bunu
belirtir.

### Azure WAF {#azure-waf}

Bir **Front Door** veya bir **Application Gateway** WAF ilkesinde
`IPMatch` koşulu içeren özel kurallar. Sağlayıcı, `{prefix}1`,
`{prefix}2`, ... adlı (varsayılan olarak `ShieldonBans1`, ...) ve
`azure_first_priority` değerinden yukarı doğru önceliklere sahip
(varsayılan olarak 90 ile 99 arası) kuralların sahibidir; ilkenin diğer
tüm kurallarını ve ayarlarını okuduğu gibi bırakır. Bir kural en fazla
600 aralık tutar; bu nedenle yasaklamalar, `azure_max_rules` (varsayılan
olarak 10) değerine kadar gerektiği kadar kurala bölünür.

1. Front Door uç noktası veya Application Gateway ile ilişkili WAF
   ilkesini oluşturun (ya da seçin). `azure_first_priority` ile
   `azure_first_priority + azure_max_rules - 1` arasındaki öncelikleri boş
   bırakın: başka bir kural bunlardan birini tutarken senkronizasyon
   çalışmayı reddeder.
2. Entra ID'de bir uygulama kaydedin, onun için bir istemci sırrı (client
   secret) oluşturun ve hizmet sorumlusuna (service principal) yalnızca
   ilke üzerinde şu izinleri içeren özel bir rol verin:
   - Front Door: `Microsoft.Network/frontDoorWebApplicationFirewallPolicies/read`
     ve `/write`;
   - Application Gateway: `Microsoft.Network/ApplicationGatewayWebApplicationFirewallPolicies/read`
     ve `/write`.
3. `azure_tenant_id`, `azure_client_id`, `azure_client_secret`,
   `azure_subscription_id`, `azure_resource_group`, `azure_policy_name`,
   `azure_policy_type` (`front_door`, varsayılan, veya
   `application_gateway`) değerlerini ve isteğe bağlı olarak
   `azure_rule_prefix`, `azure_first_priority`, `azure_max_rules`,
   `azure_values_per_rule`, `azure_match_variable` ve `azure_ipv6`
   (aşağıda) değerlerini ayarlayın.

Bir kuralın karşılaştırdığı adres:

- Front Door'da `SocketAddr`, yani Front Door'a bağlanan adres, ve
  `RemoteAddr`, yani genellikle istemcinin yazabildiği `X-Forwarded-For`
  üst bilgisinden gelen özgün istemci adresi bulunur. Sağlayıcı
  varsayılan olarak, yasaklanmış bir istemcinin değiştiremeyeceği
  `SocketAddr` değerini kullanır. `azure_match_variable`, Shieldon'ın
  istemci IP'sini okuduğu üst bilgiyle uyumlu olmalıdır: `SocketAddr` ile
  `X-Azure-SocketIP` okuyun (`VisitorFactory.for_edge(TrustedEdge.AZURE)`
  bunu okur), asla `X-Azure-ClientIP` değil; aksi halde Shieldon
  istemcinin yazdığı bir adresi yasaklar, uç kuralı ise başka bir adresi
  karşılaştırır. `RemoteAddr` değerini yalnızca Front Door'un önünde
  güvenilir bir proxy bulunduğunda ve Shieldon onun ilettiği adresi
  okuduğunda ayarlayın.
- Application Gateway kuralları, bağlantının adresi olan `RemoteAddr`
  değerini karşılaştırır ve `IPMatch` yalnızca IPv4 kabul eder; IPv6
  yasaklamaları desteklenmediği için dışarıda bırakılır.
- Front Door başvuru belgeleri `IPMatch` koşulunun IPv6 kabul edip
  etmediğini belirtmez; bu nedenle `azure_ipv6` ayarlanmadıkça IPv6
  yasaklamaları orada da dışarıda bırakılır. Bunu ayarlamadan önce kendi
  ilkeniz üzerinde deneyin, çünkü reddedilen bir yazma işlemi IPv4
  yasaklamalarını da durdurur.

Sınırlar: her ikisinde de, kendi kurallarınızla paylaşılan, ilke başına
100 özel kural; özel kural başına 600 IP aralığı (Front Door) ve
Application Gateway'de eşleşme koşulu başına 540 (CRS 3.2 veya DRS ile
600). `azure_values_per_rule` varsayılan olarak Front Door'da 600,
Application Gateway'de 540'tır (en fazla 600) ve Application Gateway
öncelikleri 1 ile 100 arasındadır. Sağlayıcı `azure_max_rules` x
`azure_values_per_rule` kayıttan (varsayılan olarak 6.000 veya 5.400)
fazlasını yazmayı reddeder; `max_entries` değerini bu sınırın içinde
tutun.

## Bir uç arkasındaki gerçek istemci IP adresi {#the-real-client-ip-behind-an-edge}

Bir uç arkasında bağlantı uçtan gelir: her yasaklama uçun adresine
düşer. Ziyaretçileri `VisitorFactory.for_edge()` ile oluşturun ve ara
yazılıma verin. Shieldon bu durumda istemciyi uçun üst bilgisinden okur;
bunu yalnızca bağlantı uçun yayımlanmış aralıklarından (veya uç ile
sunucu arasındaki kendi yük dengeleyiciniz gibi listelediğiniz
`proxies` içinden) geldiğinde yapar ve `X-Forwarded-For` üst bilgisini
sağdan sola doğru izler. Aynı anda tek bir uç: uçlar farklı üst bilgiler
gönderir.

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.edge_ranges import EdgeRanges
from shieldon.http.visitor_factory import VisitorFactory
from shieldon.middleware import AsgiMiddleware

visitors = VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE, proxies=["10.0.0.0/8"])
app = AsgiMiddleware(app, guard, visitors)

# With ranges refreshed into a directory of your own (below):
visitors = VisitorFactory.for_edge(
    TrustedEdge.CLOUDFLARE, EdgeRanges.load(TrustedEdge.CLOUDFLARE, "/var/lib/myapp/edge-ranges")
)
```

| Uç | Üst bilgi | Güvenilen aralıklar |
|---|---|---|
| `TrustedEdge.CLOUDFLARE` | `CF-Connecting-IP` | Cloudflare'in IP aralıkları |
| `TrustedEdge.AWS` | `X-Forwarded-For` | CloudFront'un kaynağa (origin) bakan sunucuları (`CLOUDFRONT_ORIGIN_FACING`) |
| `TrustedEdge.GOOGLE` | `X-Forwarded-For`, yük dengeleyicinin kendi adresi hariç | `130.211.0.0/22`, `35.191.0.0/16`, `2600:2d00:1:1::/64` |
| `TrustedEdge.AZURE` | `X-Azure-SocketIP` | `AzureFrontDoor.Backend` hizmet etiketi |

- Google'ın yük dengeleyicisi `X-Forwarded-For` üst bilgisine
  `client, load-balancer` ekler; bu nedenle fabrika, Google'ın
  aralıklarından gelen her atlamadan sonra, ve yalnızca o zaman, bir
  kaydı atlar.
- `X-Azure-SocketIP`, Front Door'un `SocketAddr` kurallarının
  karşılaştırdığı adrestir; istemcinin yazabildiği `X-Azure-ClientIP`
  hiçbir zaman okunmaz.
- Bir AWS Application Load Balancer'ın yayımlanmış aralıkları yoktur:
  alt ağlarını `proxies` listesine ekleyin. CloudFront ve bir ALB
  arkasında fabrika ikisine de güvenir.
- Aralıklar, yayımlanma tarihleriyle birlikte Shieldon ile gelir ve hiçbir
  zaman bir istek sırasında indirilmez. Daha güncel aralıklar kullanmak
  için Cloudflare'in veya AWS'nin listesini (`EdgeRanges.SOURCES`)
  haftalık bir işle indirin, `EdgeRanges.parse(edge, body)` ile ayrıştırın
  ve `EdgeRanges.write(edge, ranges, updated, source, directory)` ile
  kaydedin; Azure'un hizmet etiketleri dosyası her hafta yer değiştirir ve
  elle indirilir (`EdgeRanges.AZURE_DOWNLOAD`). `EdgeRanges.load(edge, directory)`
  bu dosyayı Shieldon ile gelen verilere tercih eder. Google aralıklarını
  yalnızca düz metin olarak belgeler, bu yüzden bunlar bir Shieldon
  sürümüyle değişir.

```python
from datetime import UTC, datetime

from shieldon.http_client.message import HttpRequest

edge = TrustedEdge.CLOUDFLARE
response = UrllibClient(timeout=10).send(HttpRequest("GET", EdgeRanges.SOURCES[edge.value]))
ranges = EdgeRanges.parse(edge, response.body.decode())
EdgeRanges.write(
    edge, ranges, datetime.now(UTC).date().isoformat(), EdgeRanges.SOURCES[edge.value], "/var/lib/myapp/edge-ranges"
)
```

Uçun üst bilgisi yalnızca Shieldon'ın kendi `Visitor` nesnesini kapsar:
uygulamanın geri kalanı için framework'ünüzün proxy işleyişini de
yapılandırın (Werkzeug'un `ProxyFix`, Django'nun
`SECURE_PROXY_SSL_HEADER`, Uvicorn'un `--forwarded-allow-ips` ayarı). Uç
ile uygulamanız arasında bir yük dengeleyici varsa
[Birden fazla sunucuda çalıştırma](several-servers.md#trusted-proxies-behind-a-load-balancer-and-an-edge)
sayfasına bakın.

## Ayrıca bakınız {#see-also}

- [fail2ban](fail2ban.md): uç olmadan doğrudan erişilen tek bir sunucuda
  engelleme.
- [Yasaklamalar, izinler ve temizlik](actions.md): gönderilen
  yasaklamalar.
