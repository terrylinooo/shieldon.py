<h1><img src="../docs/images/logo.svg" alt="Shieldon" width="314" height="75"></h1>

<p>
  <a href="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml"><img src="https://github.com/terrylinooo/shieldon.py/actions/workflows/ci.yml/badge.svg?branch=main" alt="Derleme Durumu"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=alert_status" alt="Quality Gate Status"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=terrylinooo_shieldon.py"><img src="https://sonarcloud.io/api/project_badges/measure?project=terrylinooo_shieldon.py&metric=security_rating" alt="Security Rating"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/v/shieldon.svg" alt="Son Sürüm"></a>
  <a href="https://pypi.org/project/shieldon/"><img src="https://img.shields.io/pypi/pyversions/shieldon.svg" alt="Python Sürümü"></a>
  <a href="https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/shieldon.svg" alt="MIT Lisansı"></a>
</p>

<p>
  <a href="../README.md">English</a> ·
  <a href="README.zh-tw.md">繁體中文</a> ·
  <a href="README.zh-cn.md">简体中文</a> ·
  <a href="README.ja.md">日本語</a> ·
  <a href="README.ko.md">한국어</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <a href="README.ru.md">Русский</a> ·
  <strong>Türkçe</strong> ·
  <a href="README.vi.md">Tiếng Việt</a> ·
  <a href="README.id.md">Bahasa Indonesia</a> ·
  <a href="README.ar.md">العربية</a>
</p>

Her framework için ASGI ve WSGI middleware'i sunan, Python için bir web
uygulama güvenlik duvarı: [Shieldon](https://github.com/terrylinooo/shieldon)
3.x Core'un Python sürümü.

Shieldon, her isteği uygulamanızdan önce inceler. İstemediğiniz adresleri ve
tarayıcıları reddeder, arama motorlarını DNS üzerinden doğrular, her
istemcinin ne kadar hızlı ve olağan dışı gezindiğini sayar ve betik gibi
görünenlere bir CAPTCHA gösterir. Bunu çözen bir ziyaretçi gezinmeye devam
eder; sürekli yük bindiren bir betik ise kalıcı olarak yasaklanabilir ve
kalıcı yasaklamalar Cloudflare, AWS WAF, Google Cloud Armor veya Azure WAF'a
gönderilerek istemci sunucunuza ulaşmadan düşürülebilir.

Yalnızca standart kütüphaneye ihtiyaç duyar (SQLite için `sqlite3`, HTTP için
`urllib`, görsel CAPTCHA için küçük bir yerleşik PNG kodlayıcı), tiplidir
(`py.typed`, `mypy --strict` ile denetlenir) ve Python 3.12, 3.13 ve 3.14
üzerinde %100 satır kapsamıyla test edilir. PHP paketinin tespit kurallarını,
varsayılanlarını, kayıtlı tablolarını ve veri biçimlerini korur; böylece bir
Python uygulaması ile bir PHP uygulaması tek bir veritabanını paylaşabilir.

## Nasıl savunma yapar

![Shieldon katmanları: istekler önce yasaklanmış istemcileri düşüren uç güvenlik duvarından (Cloudflare, AWS WAF, Google Cloud Armor, Azure WAF), ardından isteğe bağlı olarak fail2ban'ın çalıştırdığı sunucu güvenlik duvarından, sonra da Python uygulamanızdaki ASGI veya WSGI middleware'inden geçer; bu middleware'in denetim hattı her isteğe izin verir, reddeder, CAPTCHA ile doğrulama ister veya kuyruğa alır. Süresi dolan yasaklamalar uygulamada kalır; kalıcı ve manuel yasaklamalar uca gönderilir.](https://raw.githubusercontent.com/terrylinooo/shieldon.py/main/docs/images/layers.svg)

Her istek, uygulamanızdaki aşamalardan oluşan bir hattan geçer. Kurallar
isteğin nasıl göründüğüne göre, filtreler ise istemcinin nasıl davrandığına
göre karar verir. Bir karara varan ilk aşama belirleyicidir:

| Karar | Ziyaretçinin gördüğü |
|---|---|
| allow | Uygulamanız. |
| deny | Bir 403 sayfası. |
| challenge | CAPTCHA içeren bir 403 sayfası. Çözülmesi geçici yasaklamayı kaldırır ve ziyaretçiyi istediği sayfaya geri gönderir. |
| queue | Sitenin meşgul olduğunu bildiren bir 503 sayfası. |

Şüpheli bir istemci CAPTCHA ve geçici bir yasaklama alır; devam eden bir
istemci kalıcı olarak yasaklanabilir ve kalıcı yasaklamalar uç güvenlik
duvarınıza gönderilebilir. Önünde uç katmanı bulunmayan tek bir sunucuda,
bunun yerine [fail2ban](https://terrylinooo.github.io/shieldon.py/tr/guide/fail2ban.html) bu istemcileri sunucunun
kendi güvenlik duvarında düşürebilir. Bkz. [Nasıl çalışır](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html).

## Özellikler

- **[Kurallar](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html#rules)**: IP izin ve engelleme
  listeleri, kayıtlı yasaklamalar, kullanıcı aracıları (user agent),
  başlıklar ve ters DNS.
- **[Güvenilir tarayıcılar](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html#rules)**: Google, Bing ve
  diğerleri DNS ile doğrulanır; taklitçiler reddedilir.
- **[Davranış filtreleri](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html#filters)**: istek hızları,
  bir [JavaScript çerezi](https://terrylinooo.github.io/shieldon.py/tr/guide/javascript-cookie.html), yönlendiren (referer),
  istemci başına oturumlar ve çevrimiçi ziyaretçiler.
- **[CAPTCHA](https://terrylinooo.github.io/shieldon.py/tr/guide/captcha.html)**: üçüncü taraf gerektirmeyen bir
  görsel, iş kanıtı (proof of work) veya kaydırmalı bulmaca ya da reCAPTCHA ve
  Turnstile.
- **[Bal Küpü (Honeypot)](https://terrylinooo.github.io/shieldon.py/tr/guide/honeypot.html)**: JavaScript kodunuzun
  içine gizlenen tuzak URL'ler, bunları isteyen tarayıcıları engeller.
- **[Tarayıcı yoklamaları](https://terrylinooo.github.io/shieldon.py/tr/guide/scanner-probes.html)**: `/.env`, `/wp-login.php`
  ve tarayıcıların denediği diğer yollar reddedilir; denemeye devam eden
  tarayıcı yasaklanır.
- **[Kural bileşenleri](https://terrylinooo.github.io/shieldon.py/tr/guide/rule-components.html)**: aşamaları çalışma
  zamanında yeniden sıralayın ve açıp kapatın (bir sıra denetleyicisi tarafından
  kontrol edilir) ve kuralları veriden oluşturun.
- **[Uç güvenlik duvarları](https://terrylinooo.github.io/shieldon.py/tr/guide/edge-firewalls.html)**: kalıcı yasaklamalar
  hiçbir bulut SDK'sı olmadan Cloudflare, AWS WAF, Google Cloud Armor veya
  Azure WAF'a gönderilir.
- **[Uyarılar](https://terrylinooo.github.io/shieldon.py/tr/guide/alerts.html)**: taşma korumalı (flood protection)
  Slack, Discord ve Telegram bildirimleri.
- **[Çalışma zamanı ayarları ve eylemler](https://terrylinooo.github.io/shieldon.py/tr/guide/actions.html)**: yeni bir
  dağıtım (deploy) yapmadan yasaklayın, yasaklamayı kaldırın, izin verin, temizleyin
  ve sınırları değiştirin.
- **[Middleware](https://terrylinooo.github.io/shieldon.py/tr/guide/middleware.html)**: bir ASGI ve bir WSGI
  middleware'i; Django, Flask, FastAPI, Starlette, Litestar, Quart, Falcon,
  Pyramid, Bottle, Sanic ve aiohttp için tariflerle.
- **[Birden fazla sunucu](https://terrylinooo.github.io/shieldon.py/tr/guide/several-servers.html)**: kurduğunuz DB-API
  sürücüsü üzerinden SQLite, MySQL, MariaDB veya PostgreSQL; tüm sunucular ve
  çalışanlar (worker) tarafından paylaşılır.

## Kurulum

```bash
pip install shieldon
# or
uv add shieldon
```

Python 3.12 veya üzeri gerekir; çalışma zamanı bağımlılığı yoktur. Bkz.
[Kurulum](https://terrylinooo.github.io/shieldon.py/tr/guide/installation.html).

## Hızlı başlangıç

Uygulamanızı middleware ile sarmalayın. Bir ASGI uygulaması için (FastAPI,
Starlette, Litestar, Quart, Django'nun ASGI işleyicisi, ...):

```python
import sqlite3

from shieldon.actions.resolve_challenge import ResolveChallenge
from shieldon.captcha.image_captcha import ImageCaptcha
from shieldon.clock.system_clock import SystemClock
from shieldon.firewall import Firewall
from shieldon.inspection.filters.frequency_filter import FrequencyFilter
from shieldon.inspection.inspection_pipeline import InspectionPipeline
from shieldon.inspection.rules.ip_rule import IpRule
from shieldon.inspection.rules.rule_list_rule import RuleListRule
from shieldon.inspection.rules.user_agent_rule import UserAgentRule
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.rules.temporary_bans import TemporaryBans
from shieldon.storage.sql.database import Database
from shieldon.storage.sql.sql_counter_store import SqlCounterStore
from shieldon.storage.sql.sql_rule_repository import SqlRuleRepository
from shieldon.storage.sql.sql_schema import SqlSchema

from myapp import app, settings  # your ASGI application and its settings

# One connection shared by the worker threads; Database serializes the statements.
db = Database(sqlite3.connect("/var/lib/myapp/shieldon.sqlite", check_same_thread=False))
SqlSchema(db).create()  # creates what is missing; safe to run on every start

clock = SystemClock()
rules = SqlRuleRepository(db, clock)
counters = SqlCounterStore(db, clock)

pipeline = InspectionPipeline(
    [
        IpRule(allow=["127.0.0.1"]),
        RuleListRule(rules, clock),
        UserAgentRule(deny=["Ahrefs", "MJ12bot"]),
        FrequencyFilter(counters, clock, per_second=5, per_minute=60),
    ]
)
firewall = Firewall(pipeline, temporary_bans=TemporaryBans(rules, clock, seconds=3600))

guard = Guard(
    firewall,
    # A random secret of at least 16 bytes, kept out of your code.
    captcha=ImageCaptcha(settings.CAPTCHA_SECRET, counters, clock),
    resolve=ResolveChallenge(rules, pipeline),
)

app = AsgiMiddleware(app, guard)
```

Bu denetim hattı kodda sabittir. Yönetim panelinin aşamaları çalışma
zamanında yeniden sıralayabilmesi, açıp kapatabilmesi ve bileşen
ekleyebilmesi için güvenlik duvarını bunun yerine bir yapılandırmadan
oluşturun (aşağıdaki "Depolamayı seçme" bölümü).

Bir WSGI uygulaması için (Flask, Django'nun WSGI işleyicisi, Pyramid,
Bottle, Falcon, ...) yukarıdaki son satır yerine uygulamayı
`WsgiMiddleware` ile sarmalayın:

```python
from shieldon.middleware import WsgiMiddleware

flask_app.wsgi_app = WsgiMiddleware(flask_app.wsgi_app, guard)  # Flask
```

Bir CDN veya yük dengeleyici arkasındaysanız önce Shieldon'a bunu bildirin;
aksi halde her ziyaretçi proxy'nin adresi gibi görünür ve proxy'nin kendisi
yasaklanır:

```python
from shieldon.enums.trusted_edge import TrustedEdge
from shieldon.http.visitor_factory import VisitorFactory

app = AsgiMiddleware(app, guard, VisitorFactory(trusted_proxies=["10.0.0.0/8"]))
# or, behind Cloudflare, with its published ranges:
app = AsgiMiddleware(app, guard, VisitorFactory.for_edge(TrustedEdge.CLOUDFLARE))
```

Temizliği (süresi dolmuş kurallar, eski günlükler, süresi dolmuş sayaçlar)
tek bir sunucuda zamanlayın; örneğin cron ile günlük olarak:

```python
from shieldon.actions.prune_expired import PruneExpired
from shieldon.storage.sql.sql_log_repository import SqlLogRepository

PruneExpired(rules, SqlLogRepository(db), clock)(log_days=30)
counters.prune()
```

[Kurulum](https://terrylinooo.github.io/shieldon.py/tr/guide/installation.html) tüm kurulumu adım adım anlatır,
[Middleware ve framework'ler](https://terrylinooo.github.io/shieldon.py/tr/guide/middleware.html) ise her framework
için bir tarif içerir.

## Depolamayı seçme

Her depoyu kodda tek tek oluşturmak yerine, PHP paketinin
`config/shieldon.php` dosyasında yaptığı gibi her şeyin nerede tutulacağını
bir yapılandırmada seçebilir; depoları, güvenlik duvarının parçalarını ve
yönetim panelinin seçeneklerini bu yapılandırmadan `shieldon.config.build()`
ile oluşturabilirsiniz. Yapılandırmanın kapsamadığı her şey için depoları
kendiniz oluşturmak (hızlı başlangıçta olduğu gibi) hâlâ çalışır.

| Anahtar | Değerler | Nedir |
| --- | --- | --- |
| `database.driver` | `memory`, `sqlite`, `mysql`, `pgsql` | Kuralların, günlüklerin, ayarların, uç durumunun ve panelin hesaplarının, iki faktörlü kimlik doğrulama politikasının, hız sınırlarının ve (varsayılan olarak) oturumlarının tutulduğu yer. `memory` her şeyi süreç içinde tutar: yalnızca testler ve demolar içindir, yeniden başlatmadan sonra hiçbir şey kalmaz. Sürücü verilmezse: `path` ayarlıysa `sqlite`, aksi halde `memory`. |
| `database.path` | bir dosya | Standart kütüphanenin `sqlite3` modülüyle açılan SQLite dosyası; yoksa yalnızca sahibinin okuyabileceği şekilde oluşturulur. |
| `database.connection` | bağlantınız | Bir DB-API 2.0 bağlantısı ya da argüman almayan ve bir bağlantı açan bir fonksiyon; `mysql` ve `pgsql` için zorunludur. `build()` fonksiyonu bir kez çağırır ve `Setup` yaşadığı sürece o tek bağlantıyı tutar: hiçbir zaman yeniden bağlanmaz (örneğin bir MySQL `wait_timeout` sonrasında), bu yüzden yeniden bağlanma ve bağlantı havuzu uygulamanızın işidir. Bağlantı sizin olarak kalır: Shieldon onu asla kapatmaz ve bir fonksiyonun açtığı bağlantı `setup.database.connection` olarak erişilebilir. |
| `database.prefix` | `shieldon_` | Tabloların öneki. |
| `counters.driver` | `database`, `cache`, `memory` | Filtrelerin ve CAPTCHA'ların sayaçlarının tutulduğu yer; varsayılan olarak `database` (`memory` veritabanıyla `memory`). `database`, `database.driver` her şeyi nerede tutuyorsa orası demektir; yani `memory` ile süreç içinde. |
| `counters.cache` | önbelleğiniz | `cache` sürücüsü için bir `Cache` (`shieldon.contracts.cache`), örneğin bir Redis adaptörü. |
| `panel.sessions.driver`, `panel.sessions.cache` | `counters` ile aynı | Yönetim panelinin oturumlarının tutulduğu yer. |
| `panel.secret_key`, `panel.path`, `panel.session_minutes`, `panel.secure_cookie`, `panel.cookie_name`, `panel.app_name`, `panel.locale`, `panel.logo_url` | | Panelin seçenekleri (`PanelOptions`, bkz. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)). Gizli anahtar olmadan panel sunulmaz; `shieldon` komutu yine de çalışır. |

`ShieldonConfig.from_mapping()`, `from_json()`, `from_file()` ve
`from_env()` yapılandırmayı okur; `SHIELDON_DB_DRIVER`,
`SHIELDON_DB_PATH`, `SHIELDON_DB_PREFIX`, `SHIELDON_COUNTERS_DRIVER`,
`SHIELDON_PANEL_SESSIONS_DRIVER`, `SHIELDON_PANEL_PATH`,
`SHIELDON_PANEL_SECRET_KEY` ve `SHIELDON_PANEL_SESSION_MINUTES` ortam
değişkenleri ise yapılandırmanın boş bıraktığını doldurur: yapılandırmanın
ayarladığı bir anahtar ortama, ortam da varsayılanlara üstün gelir. Ancak
ortam hiçbir zaman başka bir veritabanının yarısını tarif etmez:
yapılandırma `database.path` verdiğinde `SHIELDON_DB_DRIVER`, `database.connection`
ya da `sqlite` dışında bir sürücü verdiğinde de `SHIELDON_DB_PATH` kullanılmaz.
`from_mapping()` ve `from_file()` varsayılan olarak sürecin ortamını okur;
yapılandırmasının tamamını kendisi oluşturan kod (testler de dahil), araya
başıboş bir `SHIELDON_*` değişkeni karışmasın diye `env={}` verir. Bir hata,
anahtarı ve değerin geldiği değişkeni adlandıran bir `ConfigError` olur;
örneğin `database.connection is required for driver mysql ... (database.driver from SHIELDON_DB_DRIVER)`.
Hiçbir şey global değildir: `build()`, uygulamanızın bağlaması için her şeyi
barındıran bir `Setup` döndürür.

Hangi sürücünün uygun olduğu, güvenlik duvarını kaç sürecin ve sunucunun
paylaştığına bağlıdır:

| Nerede | Veritabanı | Sayaçlar | Panel oturumları |
| --- | --- | --- | --- |
| Tek süreç (testler, demolar) | `memory` | `memory` | `memory` |
| Tek sunucuda birden fazla süreç (`gunicorn -w 4`) | `sqlite`, `mysql`, `pgsql` | `database` | `database` |
| Birden fazla sunucu | `mysql`, `pgsql` | `database` ya da paylaşılan bir Redis üzerinde `cache` | `database` ya da paylaşılan bir Redis üzerinde `cache` |

`memory` süreç başınadır: `gunicorn -w 4` altında her çalışanın (worker)
kendi yasaklamaları, sayaçları ve panel oturumları olur; birinin yasakladığı
bir ziyaretçiyi bir sonraki içeri alır. `sqlite` tek bir makinedeki bir
dosyadır: o makinedeki süreçler onu paylaşır, diğer sunucular paylaşamaz.
`database` sayaçları atomiktir (sayım başına tek bir SQL ifadesi). `cache`
sayaçları ise PHP paketindekiler gibi okuma ve yazmayı iki adımda yapar; bu
yüzden aynı anda gelen iki istek bir sayımı kaybedebilir ve bir filtre biraz
daha geç devreye girer. Bunları kesinlik için değil, veritabanından aldıkları
yük için seçin.

Bir SQLite dosyası:

```python
from shieldon.config import ShieldonConfig, build
from shieldon.middleware import AsgiMiddleware

from myapp import app, settings  # your ASGI application and its settings

shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "sqlite", "path": "/var/lib/myapp/shieldon.sqlite"},
            "panel": {"secret_key": settings.SHIELDON_PANEL_KEY},
        }
    )
)
shieldon.migrate()  # creates the tables that are missing; safe on every start

app = AsgiMiddleware(app, shieldon.guard(), visitors=shieldon.visitors())
panel = shieldon.asgi_panel()  # Starlette / FastAPI: app.mount("/shieldon", panel)
```

`shieldon.guard()`, `shieldon.firewall()` üzerinde çalışan middleware
`Guard`'ıdır ve panelin Ayarlar sayfasının kaydettiği değerleri her istekte
okur: doğrulama istenen bir ziyaretçinin ne kadar süre yasaklı kalacağı
(`bans.temporary_seconds`), CAPTCHA (`captcha.driver`;
`build(captchas={"image": ImageCaptcha(...), "pow": ...})` ile verdikleriniz
arasından) ve engelleme sayfasının nedeni ve bir iletişim bağlantısını
gösterip göstermeyeceği (`pages.*`). Cloudflare, CloudFront, Google'ın yük
dengeleyicisi veya Azure Front Door arkasında
`build(trusted_edge=TrustedEdge.CLOUDFLARE)` verin: bu durumda
`shieldon.visitors()` istemcinin adresini uç katmanın başlığından okur ve uç
katmanın IP aralıklarına, panelin Uç güvenlik duvarları sayfasında tutulduğu
haliyle güvenir (aralıklar veritabanında tutulduğu için bir düzenleme bir
dakika içinde tüm sunucularda geçerli olur). Geri kalanını okuyan işleri
zamanlayın:

```bash
shieldon prune --config shieldon.json        # daily: expired rules, logs past logs.retention_days
shieldon edge-sync --config shieldon.json    # every few minutes: the bans to the edge firewalls
```

(ya da kendi işinizden `shieldon.prune()` ve `shieldon.sync_edge()`).
`edge.sync_on_change` açıkken, güvenlik duvarının koyduğu kalıcı bir
yasaklama arka planda bir uç senkronizasyonu da başlatır;
`shieldon.ban_alerts(channels)` ise `notifications.events` ayarının
adlandırdığı olaylar için uyarı gönderir (`listeners()` sonucunu
`build(events=...)` ile verdiğiniz `EventDispatcher`'a kaydedin).

`shieldon.firewall()`, PHP paketinin varsayılan aşamalarını (IP kuralı,
kayıtlı kurallar, güvenilir tarayıcılar, bal küpü, tarayıcı yoklamaları,
kullanıcı aracısı ve başlık kuralları, sıklık filtresi) çalıştırır; her biri
geçerli ayarlardan, panelin Kural bileşenleri sayfasının kaydettiği sırayla
ve açık/kapalı durumlarıyla oluşturulur, orada oluşturulan bileşenler de
dahil. Panelde kaydedilen bir değişiklik, veritabanını paylaşan her süreçte
ve sunucuda, yeniden başlatma gerekmeden bir sonraki istekte geçerli olur:
güvenlik duvarı kayıtlı ayarları her istekte okur (tek sorgu, önbellek yok;
herhangi bir bileşen açıkken yalnızca o satırlar için bir sorgu daha) ve
aşamalarını yalnızca değiştiklerinde yeniden oluşturur.

Aşamaları varsayılan sıralarıyla `stages` ile seçin: Shieldon'un kendi
aşamalarından birinin kimliği (Shieldon bunu ayarlardan oluşturur:
`"ip"`, `"rule_list"`, `"trusted_bots"`, `"honeypot"`, `"probes"`,
`"user_agent"`, `"header"`, `"rdns"`, `"frequency"`, `"cookie"`,
`"referer"`, `"multi_session"`, `"session_limit"`), kendi yazdığınız bir
aşama sınıfı ya da önceden oluşturulmuş bir aşama. Dışarıda bıraktığınız
Shieldon aşamaları panelde kapalı olarak listelenmeye devam eder.
`factories`, bir aşamayı kimliğine göre ve yalnızca açık olduğunda bir
`StageContext`'ten (geçerli ayarlar, düzen, depolar) oluşturur ve
Shieldon'un kendi aşamalarından birinin nasıl oluşturulduğunu da
değiştirebilir:

```python
from shieldon.config import build
from shieldon.middleware import AsgiMiddleware, Guard
from shieldon.pipeline.stage_context import StageContext

from myapp.firewall import CountryRule  # a stage of your own (describe() gives "country")


def country(context: StageContext) -> CountryRule:
    return CountryRule(context.settings.strings("rules.ip.deny"))


shieldon = build(
    config,
    stages=["ip", "rule_list", "trusted_bots", "user_agent", CountryRule, "frequency"],
    factories={"country": country},
)
app = AsgiMiddleware(app, Guard(shieldon.firewall()))
```

Elle oluşturduğunuz bir `InspectionPipeline` ileri düzey kullanım için hâlâ
çalışır (`shieldon.firewall(pipeline)` ya da hızlı başlangıçtaki gibi
`Firewall(pipeline)`): aşamalarını verildiği gibi çalıştırır, bu yüzden
panelde kaydedilen sıra ve açık/kapalı durumları ona uygulanmaz. Panel bunu
yalnızca tek bir durumda fark edebilir: son `shieldon.firewall(pipeline)`
çağrısı paneli sunan süreçte yapıldıysa Sistem sayfası bir uyarı gösterir
(sonraki bir `shieldon.firewall()` çağrısı uyarıyı kaldırır). Kendi
oluşturduğunuz bir `Firewall(...)` ya da başka bir süreçte veya çalışanda
yapılan bir `shieldon.firewall(pipeline)` çağrısı görülemez: bu durumda
Sistem sayfası yalnızca kayıtlı aşamaların oluşturulabildiğini ve
`shieldon.firewall()`'un bunları çalıştırdığını söyler, uyarı göstermez.
`shieldon.resolve_challenge()`, son `shieldon.firewall()` çağrısının
çalıştırdığı hattın sayımlarını sıfırlar; `Firewall`'u kendiniz
oluşturduğunuzda ona kendi hattınızı verin (`resolve_challenge(pipeline)`).

Aynısı bir JSON dosyasından ya da yalnızca ortamdan:

```python
config = ShieldonConfig.from_file("/etc/myapp/shieldon.json")
config = ShieldonConfig.from_env()  # SHIELDON_DB_PATH=/var/lib/myapp/shieldon.sqlite ...
```

Uygulamanızın bağlantısı üzerinden MySQL (ya da `"pgsql"` ile PostgreSQL);
Shieldon'un hiçbir bağımlılığı olmadığından sürücüyü siz seçersiniz
(PyMySQL, mysqlclient, MySQL Connector, psycopg, psycopg2...). JSON bir
bağlantı tutamaz, bu yüzden onu bir nesne olarak verin:

```python
import pymysql

from shieldon.config import ShieldonConfig, build


def connect() -> pymysql.Connection:
    return pymysql.connect(
        host="db.internal",
        user="myapp",
        password=settings.DB_PASSWORD,
        database="myapp",
        charset="utf8mb4",
    )


config = ShieldonConfig.from_file(
    "/etc/myapp/shieldon.json",  # {"database": {"driver": "mysql"}, "panel": {...}}
    objects={"database.connection": connect},
)
shieldon = build(config)
```

Sayaçlar ve panelin oturumları Redis'te, geri kalanı veritabanında: bir
`Cache` yalnızca dört metottan oluşur, bu yüzden redis-py üzerine bir
adaptör birkaç satırdır:

```python
import json

import redis

from shieldon.config import ShieldonConfig, build


class RedisCache:
    def __init__(self, client: redis.Redis) -> None:
        self._client = client

    def get(self, key: str, default: object = None) -> object:
        value = self._client.get(key)
        return default if value is None else json.loads(value)

    def set(self, key: str, value: object, ttl: int | None = None) -> bool:
        return bool(self._client.set(key, json.dumps(value), ex=ttl))

    def delete(self, key: str) -> bool:
        self._client.delete(key)
        return True

    def has(self, key: str) -> bool:
        return bool(self._client.exists(key))


cache = RedisCache(redis.Redis(host="cache.internal"))
shieldon = build(
    ShieldonConfig.from_mapping(
        {
            "database": {"driver": "mysql", "connection": connect},
            "counters": {"driver": "cache", "cache": cache},
            "panel": {
                "secret_key": settings.SHIELDON_PANEL_KEY,
                "sessions": {"driver": "cache", "cache": cache},
            },
        }
    )
)
```

`shieldon` komutu aynı yapılandırmayı okur (`--config FILE` ya da ortam
değişkenleri): `shieldon migrate --config /etc/myapp/shieldon.json`
tabloları, `shieldon admin create ada --config /etc/myapp/shieldon.json` ise
ilk Owner'ı oluşturur. Komut MySQL veya PostgreSQL bağlantınızı açamaz; bu
yüzden bu veritabanlarında komutu, uygulamanızın oluşturduğu yapılandırmayla
kendi yazdığınız bir betikten çalıştırın:

```python
# shieldon_admin.py: python shieldon_admin.py migrate, python shieldon_admin.py admin create ada
import sys

from shieldon.cli.main import run

from myapp.shieldon import config  # the ShieldonConfig above, with its connection

raise SystemExit(run(sys.argv[1:], config))
```

## Yönetim paneli (önizleme)

Shieldon yönetim paneli (PHP paketinin React arayüzü; wheel içinde derlenmiş
ve paketlenmiş olarak gelir, bu yüzden Node gerekmez) `/shieldon` altında
kendi başına bir ASGI veya WSGI uygulaması olarak çalışır. Bu önizleme
oturum açmayı sağlar (bir parola, ardından iki faktörlü kimlik doğrulama
açıksa bir TOTP kodu veya bir kurtarma kodu), oturumu sunucu tarafında,
CSRF belirteci taşıyan opak bir çerezin arkasında tutar, hassas
değişikliklerden önce parolayı yeniden ister (sudo modu), parola ve kod
tahminlerini yavaşlatır ve Hesap sayfasını sunar: parola, iki faktörlü
kimlik doğrulama ve kurtarma kodları. Diğer sayfaları da sunar: gösterge
paneli, kurallar, güvenlik duvarı günlüğü, denetim günlüğü (kendi
`panel_audit` tablosunda tutulur), kullanıcılar, ayarlar ve sağlık
denetimleriyle Sistem sayfası; ayrıca Uç güvenlik duvarları sayfaları (her
sağlayıcının testi ve engelleme listesi, uç ağların IP aralıkları) ve Kural
bileşenleri sayfası (denetim hattı, sırasına ilişkin bulgular, bir istek
test aracı ve yoklama test aracı). `shieldon.firewall()`'un oluşturduğu
güvenlik duvarı aşamaları Kural bileşenleri sayfasının kaydettiği şekilde
çalıştırır; bu yüzden gösterge panelinin ve o sayfanın gösterdiği şey,
güvenlik duvarının çalıştırdığı şeydir. Kendisine hat verilmemiş bir panel
(`PanelOptions(pipeline=...)`; bunu `build()` ayarlar) bunu bilemez ve
Sistem sayfası bunu belirtir. Sayfaların yaptığı her değişiklik (kurallar,
ayarlar, logo, kullanıcılar ve iki faktörlü kimlik doğrulama politikası, uç
engelleme listesi, IP aralıkları ve senkronizasyon, denetim hattı ve
bileşenler) güvenlik duvarının depoları üzerinde aynı Core eylemlerinden
geçer; bu yüzden depoyu paylaşan her süreçte bir sonraki istekte geçerli
olur. REST API ve MCP sunucusu bu Python sürümünde henüz yok. Sayfalar,
kopyalandıkları PHP paketinden değil bu paketten (ayarlarından,
`ShieldonConfig`'ten, sınıflarından ve komutlarından) söz eder.
Önizlemenin geliştirme aşamaları için bkz.
[PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md).

İlk Owner'ı komut satırından, hesapları tutan SQLite dosyasında oluşturun
(panelde kayıt sayfası yoktur):

```bash
shieldon admin create ada --database /var/lib/myapp/panel.sqlite   # asks for the password twice
shieldon admin password ada --database /var/lib/myapp/panel.sqlite # a new password; its sessions end
shieldon admin list --database /var/lib/myapp/panel.sqlite         # or set SHIELDON_DB_PATH
```

Ardından paneli uygulamanızın yanına bağlayın; yapılandırmadan gelen
`shieldon.asgi_panel()` (yukarıdaki "Depolamayı seçme") panele ayrıca
göstermesi için güvenlik duvarının kurallarını, günlüğünü ve ayarlarını
verir ve denetim günlüğünü veritabanında tutar:

```python
import sqlite3

from shieldon.panel import AsgiPanel, PanelOptions
from shieldon.panel.stores import (
    PanelSchema,
    SqlAccountStore,
    SqlAuditLog,
    SqlLimitStore,
    SqlSessionStore,
    SqlTwoFactorPolicyStore,
)
from shieldon.storage.sql.database import Database

from myapp import settings  # your settings

panel_db = Database(sqlite3.connect("/var/lib/myapp/panel.sqlite", check_same_thread=False))
PanelSchema(panel_db).create()

panel = AsgiPanel(
    PanelOptions(
        secret_key=settings.SHIELDON_PANEL_KEY,  # 32 characters or more, kept secret
        accounts=SqlAccountStore(panel_db),
        sessions=SqlSessionStore(panel_db),
        limits=SqlLimitStore(panel_db),
        two_factor_policy=SqlTwoFactorPolicyStore(panel_db),
        audit=SqlAuditLog(panel_db),
        # The firewall's stores, the pages show: rules=, logs=, settings=, edge_state=,
        # and its pipeline (pipeline=setup.pipeline) so they show the stages it runs
    )
)
# Starlette / FastAPI: app.mount("/shieldon", panel)
```

`WsgiPanel`, WSGI için aynısıdır. [PANEL.md](https://github.com/terrylinooo/shieldon.py/blob/main/PANEL.md)
her seçeneği, arayüzün PHP deposundan nasıl kopyalanıp derlendiğini ve
nelerin farklı olduğunu listeler.

## Dokümantasyon

Dokümantasyonun tamamı
[terrylinooo.github.io/shieldon.py](https://terrylinooo.github.io/shieldon.py/tr/) adresindedir.

- **Başlarken:** [Kurulum](https://terrylinooo.github.io/shieldon.py/tr/guide/installation.html),
  [Nasıl çalışır](https://terrylinooo.github.io/shieldon.py/tr/guide/how-it-works.html),
  [Yapılandırma](https://terrylinooo.github.io/shieldon.py/tr/guide/configuration.html),
  [Middleware ve framework'ler](https://terrylinooo.github.io/shieldon.py/tr/guide/middleware.html).
- **Koruma:** [Kural bileşenleri](https://terrylinooo.github.io/shieldon.py/tr/guide/rule-components.html),
  [Bal Küpü (Honeypot)](https://terrylinooo.github.io/shieldon.py/tr/guide/honeypot.html),
  [Tarayıcı yoklamaları](https://terrylinooo.github.io/shieldon.py/tr/guide/scanner-probes.html),
  [Başka siteler için yapılan istekleri yasaklama](https://terrylinooo.github.io/shieldon.py/tr/guide/cross-site-bans.html),
  [JavaScript çerezi](https://terrylinooo.github.io/shieldon.py/tr/guide/javascript-cookie.html),
  [CAPTCHA sürücüleri](https://terrylinooo.github.io/shieldon.py/tr/guide/captcha.html).
- **Operasyonlar:** [Yasaklamalar, izinler ve temizlik](https://terrylinooo.github.io/shieldon.py/tr/guide/actions.html),
  [Depolama](https://terrylinooo.github.io/shieldon.py/tr/guide/storage.html),
  [Uyarılar](https://terrylinooo.github.io/shieldon.py/tr/guide/alerts.html),
  [Uç güvenlik duvarları](https://terrylinooo.github.io/shieldon.py/tr/guide/edge-firewalls.html),
  [fail2ban ile sunucuda engelleme](https://terrylinooo.github.io/shieldon.py/tr/guide/fail2ban.html),
  [Birden fazla sunucuda çalıştırma](https://terrylinooo.github.io/shieldon.py/tr/guide/several-servers.html),
  [Bilinen sınırlamalar](https://terrylinooo.github.io/shieldon.py/tr/guide/known-limitations.html).
- **Genişletme:** [Genişletme](https://terrylinooo.github.io/shieldon.py/tr/guide/extending.html).
- **Katkıda bulunanlar:** [PORTING.md](https://github.com/terrylinooo/shieldon.py/blob/main/PORTING.md), bu Python
  sürümünün PHP kaynağını nasıl izlediğini ve bilinçli her farkı açıklar;
  [CHANGELOG.md](https://github.com/terrylinooo/shieldon.py/blob/main/CHANGELOG.md) sürüm başına değişiklikleri listeler.

## Geliştirme

```bash
uv sync
scripts/check.sh                  # every gate: format, lint, types, architecture, tests at 100% coverage
UV_PYTHON=3.12 scripts/check.sh   # one entry of the CI matrix
scripts/panel-check.sh            # the admin panel frontend's gates (Node 22), and its bundled build
```

## Diğer diller için de mevcut

- **PHP**: birinci sınıf Laravel entegrasyonuna sahip [Shieldon](https://github.com/terrylinooo/shieldon) ([dokümantasyon](https://terrylinooo.github.io/shieldon/)).
- **JavaScript**: [shieldon.js](https://github.com/terrylinooo/shieldon.js).
- **Go**: [shieldon.go](https://github.com/terrylinooo/shieldon.go).

## Yazar

**Terry Lin** tarafından oluşturuldu — [terryl.in](https://terryl.in) · [Blog (Türkçe)](https://terryl.in/tr/blog) · [X (@terrylinooo)](https://x.com/terrylinooo) · [PCDIY](https://pcdiy.com)

## Lisans

MIT. Bkz. [LICENSE](https://github.com/terrylinooo/shieldon.py/blob/main/LICENSE).
